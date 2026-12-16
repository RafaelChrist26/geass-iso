#!/bin/sh
# Bangun satu berkas eksekusi untuk OS tempat skrip ini dijalankan. PyInstaller tidak lintas OS.
set -e
cd "$(dirname "$0")/.."
case "$(uname -s)" in
  Darwin) ICON=geassiso/assets/Geass-ISO.icns; SEP=: ;;
  MINGW*|MSYS*|CYGWIN*) ICON=geassiso/assets/Geass-ISO.ico; SEP=';'; WIN=--windowed ;;
  *) ICON=geassiso/assets/Geass-ISO.png; SEP=: ;;
esac
EXTRA="${WIN:-}"
[ -d tools ] && EXTRA="$EXTRA --add-data tools${SEP}tools"
python -m PyInstaller --noconfirm --clean --onefile --name Geass-ISO \
  --icon "$ICON" --add-data "geassiso/assets${SEP}geassiso/assets" $EXTRA \
  packaging/launcher.py
