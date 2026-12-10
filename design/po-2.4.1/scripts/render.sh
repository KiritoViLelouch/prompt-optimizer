#!/bin/bash
# Renders artboards to PNG with headless Microsoft Edge. Usage: scripts/render.sh [scale]   (default 2 = 200 %)
set -u
ROOT="$(cd "$(dirname "$0")/.." && pwd)"
WIN_ROOT="$(cygpath -m "$ROOT" 2>/dev/null || echo "$ROOT")"
URL_ROOT="file:///$(echo "$WIN_ROOT" | sed 's/ /%20/g')"
EDGE="/c/Program Files (x86)/Microsoft/Edge/Application/msedge.exe"
SCALE="${1:-2}"; OUT="$WIN_ROOT/renders/batch1"; mkdir -p "$ROOT/renders/batch1"
shot() { # page query out w h
  local prof="${TEMP:-/tmp}/po_edge_$RANDOM$RANDOM"; rm -f "$OUT/$3"
  "$EDGE" --headless=new --user-data-dir="$prof" --no-first-run --hide-scrollbars --force-device-scale-factor=$SCALE --window-size=$4,$5 --screenshot="$OUT/$3" "$URL_ROOT/$1?$2" >/dev/null 2>&1
  for i in $(seq 1 60); do [ -s "$OUT/$3" ] && break; python -c "import time;time.sleep(.5)"; done
  [ -s "$OUT/$3" ] && echo "ok   $3" || echo "FAIL $3"
}
for th in dark light glass; do shot src/boards/board.html "theme=$th" "B1-board-$th.png" 1920 1200; done
for th in dark light glass; do shot src/screens/screen.html "page=general&theme=$th" "B1-general-$th.png" 1200 1260; done
for th in dark light glass; do shot src/screens/screen.html "page=appearance&theme=$th" "B1-appearance-$th.png" 1200 940; done
for th in dark light glass; do shot src/screens/floating.html "theme=$th" "B1-floating-$th.png" 1600 1240; done
shot src/screens/screen.html "page=general&theme=glass&lang=zh" "B1-general-glass-zh.png" 1200 1260
