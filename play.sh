#!/bin/bash
# One command: redirect on, server in the foreground, redirect off again on exit.
#   sudo ./play.sh
# Start the game after "listening on ..." appears; Ctrl+C here when done.
set -u
cd "$(dirname "$(readlink -f "$0")")"
[ "$(id -u)" = 0 ] || { echo "Run with sudo: sudo ./play.sh"; exit 1; }

GAME="$(getent passwd "${SUDO_USER:-root}" | cut -d: -f6)/.local/share/Steam/steamapps/common/Rayman Legends"
if [ -e "$GAME/patch_PC.ipk" ] && ! head -c 4096 "$GAME/patch_PC.ipk" | grep -aq _x_; then
    echo "Training room mod found, moving it aside (it hides the online room)."
    mv "$GAME/patch_PC.ipk" "$GAME/patch_PC.ipk.off"
fi

python3 -I server.py on || exit 1
trap 'python3 -I server.py off' EXIT
python3 -I server.py run
