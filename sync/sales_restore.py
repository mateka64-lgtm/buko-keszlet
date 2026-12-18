"""Önjavítás a forgalomhoz (csak olvas a Z:-ről és a kulcsfájlból).

Ha a szinkron munkaterülete elveszett (nincs admin_secret.json vagy sales_days.json), ez a szkript
visszaállítja őket:
  - admin_secret.json: Máté gépén lévő kulcsfájlból (a kódot soha nem írja ki), és ellenőrzi
    a GitHubon lévő sales.enc.json próbamezőjén. Ha nem egyezik, nem ír semmit.
  - sales_days.json, inv_days.json, sales_ledger.json, sales_offsets.json: a GitHubon lévő utolsó
    titkosított forgalomból. A friss IFOsoft-fájlokból újraszámolt napokat eltolással igazítja:
    egyik korábban mutatott érték sem csökken (a pohybyból később törölt sorok), de az utólag
    hozzáadott sorok számítanak (komponensenként a nagyobb érték marad).

Használat: sales_restore.py <sync_mappa> <repo_sales.enc.json> <kulcsfájl> <dbf fájlok...>
"""
import sys, os, json, base64

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
from sales_enc import key_for, dec  # noqa: E402

r2 = lambda x: round(x + 0.0, 2)


def read_code(path):
    raw = open(path, 'rb').read()
    for e in ('utf-8-sig', 'utf-16', 'cp1250'):
        try:
            c = raw.decode(e).strip()
            if c:
                return c
        except Exception:
            pass
    return ''


def main(sync_dir, enc_path, key_path, *files):
    enc = json.load(open(enc_path))
    salt_b64, it = enc['salt'], int(enc['iter'])
    code = read_code(key_path)
    key = key_for(code, base64.b64decode(salt_b64), it)
    try:
        ok = dec(key, enc['check']) == 'BUKO-OK'
    except Exception:
        ok = False
    if not ok:
        print('kulcs: a kulcsfájlban lévő kód nem nyitja a forgalmi fájlt – nem állítok vissza semmit')
        return
    sec_path = os.path.join(sync_dir, 'admin_secret.json')
    sec = {'code': code, 'salt': salt_b64, 'iter': it}
    try:
        regi = json.load(open(sec_path))
    except Exception:
        regi = None
    if regi != sec:
        json.dump(sec, open(sec_path, 'w'))
        print('kulcs: visszaállítva')

    state = os.path.join(sync_dir, 'sales_days.json')
    if os.path.exists(state):
        return
    old = json.loads(dec(key, enc['data']))
    print('forgalom: a munkaterület üres, visszaállítás a GitHubon lévő fájlból (' + old.get('updated', '?') + ')')
    for f in ('sales_ledger.json', 'sales_offsets.json'):
        p = os.path.join(sync_dir, f)
        if os.path.exists(p):
            os.remove(p)

    def reset():
        json.dump(old, open(state, 'w'), ensure_ascii=False, separators=(',', ':'))
        json.dump({k: v['inv'] for k, v in old['days'].items() if v.get('inv')},
                  open(os.path.join(sync_dir, 'inv_days.json'), 'w'))

    import sales_build
    tmp = os.path.join(sync_dir, '_friss.json')
    reset()
    sales_build.main(tmp, state, old['from'], *files)
    new = json.load(open(tmp))['days']
    off = {}
    for d, o in old['days'].items():
        n = new.get(d)
        if n is None or n == o:
            continue
        x = {}
        for f in ('out', 'ret', 'in'):
            v = r2(max(0.0, (o.get(f) or 0.0) - (n.get(f) or 0.0)))
            if v:
                x[f] = v
        v = max(0, (o.get('n') or 0) - (n.get('n') or 0))
        if v:
            x['n'] = v
        own = {c: r2(max(0.0, ov - (n.get('own') or {}).get(c, 0.0))) for c, ov in (o.get('own') or {}).items()}
        own = {c: v for c, v in own.items() if v}
        if own:
            x['own'] = own
        if x:
            off[d] = x
    json.dump(off, open(os.path.join(sync_dir, 'sales_offsets.json'), 'w'))
    reset()
    sales_build.main(tmp, state, old['from'], *files)
    os.remove(tmp)
    print(f'forgalom: visszaállítva, {len(off)} napon eltolás a később törölt sorok miatt')


if __name__ == '__main__':
    main(*sys.argv[1:])
