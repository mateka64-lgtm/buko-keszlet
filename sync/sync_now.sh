#!/bin/bash
# BUKÓ készlet + forgalom óránkénti feltöltés (csak olvassa a Z: fájlokat)
set -e
U="/mnt/user-data/uploads/Z:--IFOW2601/SK"
R=/home/claude/buko-keszlet
S=/home/claude/sync
cd "$R"; git pull -q --rebase 2>/dev/null || true
python3 "$S/ifo2json.py" "$U/SKL.DBF" "$R/stock.json"
FILES="stock.json"
PREV="$U/MP$(TZ=Europe/Bratislava date -d "$(date +%Y-%m-15) -1 month" +%Y%m).DBF"
# Önjavítás: a kulcsot Máté gépéről olvassa (BUKO-kulcs mappa), és ha a munkaterület elveszett,
# a GitHubon lévő utolsó titkosított forgalomból visszaállítja az állapotot.
KEY=$(find /mnt/user-data/uploads -iname 'admin_kod*.txt*' -type f -print -quit 2>/dev/null || true)
if [ -n "$KEY" ] && [ -f "$S/sales_restore.py" ] && [ -f "$R/sales.enc.json" ]; then
  python3 "$S/sales_restore.py" "$S" "$R/sales.enc.json" "$KEY" "$U/MPOHYB.DBF" "$U/NFDL.DBF" "$PREV" || echo "forgalom: visszaállítási hiba"
fi
if [ -f "$S/admin_secret.json" ] && [ -f "$S/sales_build.py" ]; then
  if [ -f "$U/MPOHYB.DBF" ] && [ -f "$U/NFDL.DBF" ]; then
    python3 "$S/sales_build.py" "$S/sales.json" "$S/sales_days.json" 2026-11-01 "$U/MPOHYB.DBF" "$U/NFDL.DBF" "$PREV"
    python3 "$S/sales_enc.py" "$S/sales.json" "$R/sales.enc.json"
    FILES="$FILES sales.enc.json"
  else
    echo "forgalom: hiányzik az MPOHYB vagy az NFDL"
  fi
else
  echo "forgalom: nincs titkosító kulcs, csak a készlet megy fel"
fi
TS=$(python3 -c "import json;print(json.load(open('$R/stock.json'))['updated'])")
git add $FILES
git -c user.name="mateka64-lgtm" -c user.email="mateka64-lgtm@users.noreply.github.com" commit -q -m "Készlet frissítése $TS

Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>
Claude-Session: https://claude.ai/code/session_01Wfefnm86qQ9pFjBiF5tweE" || echo "nincs változás"
git push -q 2>&1 | tail -1
git log --oneline -1
