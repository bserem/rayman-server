#!/usr/bin/env python3
"""Switch the training room mod on or off (renames patch_PC.ipk in the game folder).

    python3 -I tools/mod.py status
    python3 -I tools/mod.py online      training room off: the server's challenges appear
    python3 -I tools/mod.py training    training room on: the online challenge room is replaced

The mod replaces the game's challenge selection scene, so the two cannot be on
together. The game reads the file at start: quit the game first. No sudo needed.
"""
import os
import sys

GAME = os.path.expanduser("~/.local/share/Steam/steamapps/common/Rayman Legends")
ON, OFF = os.path.join(GAME, "patch_PC.ipk"), os.path.join(GAME, "patch_PC.ipk.off")


def running():
    for name in os.listdir("/proc"):
        if name.isdigit():
            try:
                with open(f"/proc/{name}/cmdline", "rb") as f:
                    if b"Rayman Legends.exe" in f.read():
                        return True
            except OSError:
                pass
    return False


def state():
    return "training" if os.path.exists(ON) else "online" if os.path.exists(OFF) else "no mod file found"


def main(args):
    wanted = args[0] if args else "status"
    if wanted == "status":
        print("mode:", state())
    elif wanted in ("online", "training"):
        if running():
            sys.exit("Rayman Legends is running: quit it first.")
        if state() == wanted:
            print("already", wanted)
        elif wanted == "online":
            os.rename(ON, OFF)
            print("online challenges (training room moved to patch_PC.ipk.off)")
        else:
            os.rename(OFF, ON)
            print("training room (online challenge room replaced)")
    else:
        sys.exit(__doc__)


main(sys.argv[1:])
