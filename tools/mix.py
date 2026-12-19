#!/usr/bin/env python3
"""Build and install the patch bundle with the mixed generators (needs no sudo).

    python3 -I tools/mix.py build      write data/patch_mix.ipk from the game's Bundle_PC.ipk
    python3 -I tools/mix.py install    copy it to the game folder as patch_PC.ipk
    python3 -I tools/mix.py remove     delete that file again (only if it is ours)
    python3 -I tools/mix.py status

Each mix is a copy of one world's generator stored under another world's folder, so that
world's scene (background, camera) is used with the first world's bricks (replies.MIXES
decides when, and points the game's table row at the new name). Quit the game before
install or remove: it reads patch_PC.ipk when it starts. The training room mod
(patch_PC.ipk.off) is never touched.
"""
import importlib.util
import os
import sys

HERE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
GAME = os.path.expanduser("~/.local/share/Steam/steamapps/common/Rayman Legends")
BUNDLE, PATCH = os.path.join(GAME, "Bundle_PC.ipk"), os.path.join(GAME, "patch_PC.ipk")
OUT = os.path.join(HERE, "data", "patch_mix.ipk")
ROOT = "cache/itf_cooked/pc/world/challenge/"
RUN, CASTLE = ROOT + "run/challengerun/brick/", ROOT + "drc/drc_run/brick/"
# (new file, donor file): the name before .ckd must match replies.MIXES
MIXES = [
    (RUN + "challenge_run_x_castle.isg.ckd", CASTLE + "challenge_drc_castle_default_normal.isg.ckd"),
    (CASTLE + "challenge_drc_x_run.isg.ckd", RUN + "challenge_run_default_normal.isg.ckd"),
]


def load_ipk():
    spec = importlib.util.spec_from_file_location("ipk", os.path.join(HERE, "tools", "ipk.py"))
    source = open(spec.origin).read().replace("\nmain()\n", "\n")  # use it as a library
    module = type(sys)("ipk")
    exec(compile(source, spec.origin, "exec"), module.__dict__)
    return module


def ours():
    return os.path.exists(PATCH) and b"_x_" in open(PATCH, "rb").read(4096)


def main():
    action = sys.argv[1] if len(sys.argv) == 2 else ""
    if action == "build":
        ipk = load_ipk()
        with open(BUNDLE, "rb") as f:
            index = {entry[0]: entry for entry in ipk.entries(f)}
            files = {}
            for new, donor in MIXES:
                files[new] = ipk.read_file(f, index[donor])
        ipk.build(OUT, files)
        print("written", OUT, sum(len(v) for v in files.values()), "bytes of data")
    elif action == "install":
        if os.path.exists(PATCH) and not ours():
            sys.exit("patch_PC.ipk exists and is not ours (the training room mod?): move it aside first")
        with open(OUT, "rb") as f, open(PATCH, "wb") as g:
            g.write(f.read())
        print("installed", PATCH)
    elif action == "remove":
        if ours():
            os.remove(PATCH)
            print("removed")
        else:
            print("nothing of ours to remove")
    elif action == "status":
        print("installed" if ours() else "not installed")
    else:
        sys.exit(__doc__)


main()
