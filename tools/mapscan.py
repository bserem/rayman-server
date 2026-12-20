#!/usr/bin/env python3
"""Find the challenge world -> scene map in the running game's memory (read only, no sudo).

    python3 -I tools/mapscan.py            look for the run world key 7c857d5d and show the entries
    python3 -I tools/mapscan.py KEYHEX     another key (hex, like 66d13e77)

gameconfig.isg lists, per challenge world, a key, a folder ("world/challenge/run/challengerun/")
and a scene file ("challenge_run_main.isc"). This prints every place the key appears in the
process, the 160 bytes around it and the text that pointers in that area lead to, to learn how
the entry is stored. It writes data/mapscan.txt; the output is the game's data: do not commit it.
"""
import os
import re
import struct
import sys

OUT = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "data", "mapscan.txt")


def find_pid():
    best = None
    for name in os.listdir("/proc"):
        if name.isdigit():
            try:
                with open(f"/proc/{name}/cmdline", "rb") as f:
                    cmd = f.read()
            except OSError:
                continue
            if b"Rayman Legends.exe" in cmd and b"S:\\" in cmd:
                best = int(name)
    return best


def main():
    key = int(sys.argv[1], 16) if len(sys.argv) > 1 else 0x7C857D5D
    pid = find_pid()
    if pid is None:
        sys.exit("game not running")
    needle = struct.pack("<I", key)
    mem = open(f"/proc/{pid}/mem", "rb", 0)

    def read(addr, size):
        try:
            mem.seek(addr)
            return mem.read(size)
        except (OSError, ValueError, OverflowError):
            return b""

    def text(ptr):
        s = read(ptr, 80).split(b"\0")[0]
        return s.decode() if len(s) >= 4 and all(32 <= c < 127 for c in s) else None

    out = open(OUT, "w")
    hits = 0
    with open(f"/proc/{pid}/maps") as maps:
        for line in maps:
            span, perms = line.split()[:2]
            start, end = (int(x, 16) for x in span.split("-"))
            if "rw" not in perms or end > 0x80000000 or end - start > 0x10000000:
                continue
            data = read(start, end - start)
            pos = data.find(needle)
            while pos != -1 and hits < 60:
                hits += 1
                addr = start + pos
                out.write(f"\n== key at {addr:x} ({span} {perms})\n")
                words = struct.unpack("<48I", read(addr - 80, 192).ljust(192, b"\0"))
                for i in range(0, 48, 6):
                    out.write("  %x: %s\n" % (addr - 80 + i * 4, " ".join(f"{w:08x}" for w in words[i:i + 6])))
                for w in words:
                    if 0x10000 < w < 0x7FFF0000:
                        t = text(w)
                        if t:
                            out.write(f"    -> {w:x}: {t}\n")
                pos = data.find(needle, pos + 4)
    out.close()
    print(hits, "hits, written", OUT)


main()
