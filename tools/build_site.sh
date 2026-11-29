#!/usr/bin/env bash
# Sestaví statický web do _site: web/ + konfigurace + data (z větve `data`).
#   tools/build_site.sh <adresar_s_daty> [vystup]
set -euo pipefail
DATA="${1:?adresář s daty}"
OUT="${2:-_site}"
ROOT="$(cd "$(dirname "$0")/.." && pwd)"
rm -rf "$OUT"; mkdir -p "$OUT/data"
cp -r "$ROOT"/web/* "$OUT/"
if [ -f "$DATA/drinov.json" ]; then
  cp "$DATA"/meta.json "$DATA"/drinov.json "$OUT/data/"
else
  echo "Upozornění: zatím žádná data, web se sestaví prázdný." >&2
fi
touch "$OUT/.nojekyll"
echo "Web sestaven do $OUT"
