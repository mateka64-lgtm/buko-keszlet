"""Napi forgalom az IFOsoft mozgásaiból (MPOHYB + NFDL + előző havi MPyyyymm). Csak olvas.

Eladás  = DP sorok (SK 001), a kiadás napja szerint (DATUMDL, ha nincs: DATUM), PCSSUM (s DPH).
          A mínuszos sor visszáru. A pohybyból később kitörölt sorok nem csökkentik a már
          megszámolt összeget (napló: sales_ledger.json, soronként a valaha látott maximum).
Bevétel = PR sorok (príjemka), DATUM szerint, PCNSUM (nákupná cena bez DPH).
Külön   = saját kártyák (04 FIRMA, 05 FIRMA-vozík, 356 Ostatné 1) – nem számít eladásnak.
Inventúra (52) = ahogy az IFOsoft mutatja: a doklad dátumának hónapjában (DATUM), azon belül a kiadás
          napján (DATUMDL), bez DPH (PCBSUM), mindig a fájlok aktuális állapotából (nincs napló).
          Egy hónapot csak akkor számolunk újra, ha a forrása megvan (aktuális hónap: MPOHYB+NFDL,
          korábbi hónap: MPyyyymm.DBF); különben a korábban eltárolt érték marad (inv_days.json).
Eltolás (sales_offsets.json): ha a napló elveszett és újra kellett építeni, a régi napi értékek és az
          újraépített napló különbsége, hogy a korábban megszámolt összegek ne változzanak.
"""
import sys, os, json, datetime as dt
from zoneinfo import ZoneInfo
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from rd import load

OWN = {'04', '05', '356'}
INV = {'52'}
FREEZE_DAYS = 45
TZ = ZoneInfo('Europe/Bratislava')
OWN_NAMES = {'04': 'FIRMA', '05': 'FIRMA – vozík', '356': 'Ostatné 1'}
r2 = lambda x: round(x + 0.0, 2)


def main(out_path, state_path, start_s, *files):
    here = os.path.dirname(os.path.abspath(state_path))
    led_path = os.path.join(here, 'sales_ledger.json')
    inv_path = os.path.join(here, 'inv_days.json')
    off_path = os.path.join(here, 'sales_offsets.json')
    start = dt.date.fromisoformat(start_s)
    today = dt.datetime.now(TZ).date()

    cur, inv_cur = {}, {}
    auth = {today.strftime('%Y-%m')}
    missing = False
    for f in files:
        if not os.path.exists(f):
            missing = True
            continue
        b = os.path.basename(f).upper()
        if b.startswith('MP') and b[2:8].isdigit():
            auth.add(f"{b[2:6]}-{b[6:8]}")
        for r in load(f):
            if (r.get('SK') or '').strip() != '001':
                continue
            drpo = r.get('DRPO')
            c = (r.get('CISLO') or '').strip()
            m = str(r.get('CMAT') or '').strip()
            if drpo == 'DP':
                if c in INV:
                    dd, dl = r.get('DATUM'), r.get('DATUMDL')
                    if dd and dl and (dl.year, dl.month) == (dd.year, dd.month):
                        dd = dl
                    if dd and dd >= start:
                        k = dd.isoformat()
                        inv_cur[k] = inv_cur.get(k, 0.0) + (r.get('PCBSUM') or 0.0)
                    continue
                d = r.get('DATUMDL') or r.get('DATUM')
                v = r.get('PCSSUM') or 0.0
                q = r.get('MNV') or 0
            elif drpo == 'PR':
                d = r.get('DATUM')
                v = r.get('PCNSUM') or 0.0
                q = r.get('MNP') or 0
            else:
                continue
            if not d or d < start:
                continue
            key = f"{drpo}|{c}|{m}|{round(q, 3)}"
            cur.setdefault(d.isoformat(), {}).setdefault(key, []).append(round(v, 2))

    # napló: soronként a valaha látott maximum
    try:
        led = json.load(open(led_path))
    except Exception:
        led = {}
    for day, keys in cur.items():
        L = led.setdefault(day, {})
        for k, vals in keys.items():
            if len(vals) >= len(L.get(k, [])):
                L[k] = sorted(vals)
    json.dump(led, open(led_path, 'w'), separators=(',', ':'))

    def totals(keys):
        x = {'out': 0.0, 'ret': 0.0, 'in': 0.0, 'own': {}, 'n': 0}
        for k, vals in keys.items():
            drpo, c = k.split('|')[:2]
            for v in vals:
                if drpo == 'PR':
                    x['in'] += v
                elif c in OWN:
                    x['own'][c] = x['own'].get(c, 0.0) + v
                elif c in INV:
                    pass
                else:
                    x['n'] += 1
                    if v >= 0:
                        x['out'] += v
                    else:
                        x['ret'] -= v
        return x

    try:
        old = json.load(open(state_path)).get('days', {})
    except Exception:
        old = {}
    try:
        off = json.load(open(off_path))
    except Exception:
        off = {}

    limit = today - dt.timedelta(days=FREEZE_DAYS)
    if missing:
        limit = max(limit, today.replace(day=1))
    res = {}
    for day in sorted(set(led) | set(old)):
        if day < start.isoformat():
            continue
        if day < limit.isoformat() and day in old:
            res[day] = old[day]
            continue
        x = totals(led.get(day, {}))
        o = off.get(day, {})
        x['out'] += o.get('out', 0.0)
        x['ret'] += o.get('ret', 0.0)
        x['in'] += o.get('in', 0.0)
        x['n'] += o.get('n', 0)
        for c, v in (o.get('own') or {}).items():
            x['own'][c] = x['own'].get(c, 0.0) + v
        res[day] = {'out': r2(x['out']), 'ret': r2(x['ret']), 'net': r2(x['out'] - x['ret']),
                    'in': r2(x['in']), 'own': {c: r2(v) for c, v in x['own'].items() if abs(v) > 0.004},
                    'inv': 0.0, 'n': x['n']}

    # inventúra (52)
    try:
        inv = json.load(open(inv_path))
    except Exception:
        inv = {}
    for mth in auth:
        for k in [k for k in inv if k.startswith(mth)]:
            del inv[k]
        for k, v in inv_cur.items():
            if k.startswith(mth) and abs(v) > 0.004:
                inv[k] = r2(v)
    json.dump(dict(sorted(inv.items())), open(inv_path, 'w'))
    for k in list(res):
        res[k]['inv'] = inv.get(k, 0.0)
    for k, v in inv.items():
        if k >= start.isoformat() and k not in res:
            res[k] = {'out': 0.0, 'ret': 0.0, 'net': 0.0, 'in': 0.0, 'own': {}, 'inv': v, 'n': 0}
    res = dict(sorted(res.items()))

    now = dt.datetime.now(TZ).isoformat(timespec='minutes')
    doc = {'v': 2, 'updated': now, 'from': start.isoformat(), 'ownNames': OWN_NAMES, 'days': res}
    json.dump(doc, open(out_path, 'w'), ensure_ascii=False, separators=(',', ':'))
    json.dump(doc, open(state_path, 'w'), ensure_ascii=False, separators=(',', ':'))
    t = res.get(today.isoformat(), {})
    print(f"forgalom ma: eladás {t.get('net', 0.0)} €, bevét {t.get('in', 0.0)} €")


if __name__ == '__main__':
    main(*sys.argv[1:])
