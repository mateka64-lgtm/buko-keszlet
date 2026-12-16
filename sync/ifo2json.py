"""SKL.DBF (IFOsoft készletkártyák) -> stock.json az apphoz. Csak olvas."""
import sys, json, re, datetime as dt
from zoneinfo import ZoneInfo
sys.path.insert(0, '/home/claude/sync')
from rd import load
TZ = ZoneInfo('Europe/Bratislava')
UNIT = {'par': 'pár', 'm2': 'm²'}
ws = lambda s: re.sub(r'\s+', ' ', (s or '').strip())

def build(src, out):
    items = []
    for r in load(src):
        if (r.get('SK') or '').strip() != '001':
            continue
        u = ws(r['MJ']).lower()
        it = {'code': str(r['CMAT']).strip(), 'name': ws(r['NAZOV']),
              'qty': round(float(r['OKAMN'] or 0), 3), 'unit': UNIT.get(u, u),
              'price': round(float(r['MCDAN'] or 0), 2)}
        n2 = ws(r['NAZOV2'])
        if n2 and not re.fullmatch(r'[\d\s\-]+', n2):
            it['n2'] = n2
        items.append(it)
    now = dt.datetime.now(TZ).replace(second=0, microsecond=0)
    now = now.replace(minute=now.minute - now.minute % 5)
    doc = {'updated': now.isoformat(), 'count': len(items), 'items': items}
    txt = json.dumps(doc, ensure_ascii=False, separators=(',', ':'))
    open(out, 'w', encoding='utf-8').write(txt)
    print(f"{len(items)} tétel -> stock.json {len(txt.encode('utf-8'))} byte")
    print(f"{sum(1 for i in items if i['qty'] > 0)} raktáron")

if __name__ == '__main__':
    build(sys.argv[1], sys.argv[2])
