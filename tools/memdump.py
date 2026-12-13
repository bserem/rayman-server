#!/usr/bin/env python3
"""Dump the game's challenge config tables from memory (read only). Needs sudo.

    sudo python3 -I tools/memdump.py

Follows the pointer at 0xee7868 (+0x1c) to the config object, then writes the
`competitionsModes` records (0x248 bytes each, count at +0x1cc, data at +0x1d0)
and `competitionsLevels` records (0xa4 bytes each, count +0x1e0, data +0x1e4)
to data/memdump.txt, each as a key, words and text, then the challenge list
entries the game holds (root +0x3e0 count, +0x3e4 data). The output is the game's
data: do not commit it.
"""
import os
import re
import struct
import sys

OUT = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "data", "memdump.txt")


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
    pid = find_pid()
    if pid is None:
        sys.exit("game not running")
    mem = open(f"/proc/{pid}/mem", "rb", 0)

    def read(addr, size):
        mem.seek(addr)
        return mem.read(size)

    def u32(addr):
        return struct.unpack("<I", read(addr, 4))[0]

    root = u32(0xEE7868)
    config = u32(root + 0x1C)
    out = open(OUT, "w")
    out.write(f"root {root:x} config {config:x}\n")
    for name, count_at, data_at, size in (("modes", 0x1CC, 0x1D0, 0x248), ("levels", 0x1E0, 0x1E4, 0xA4)):
        count, data = u32(config + count_at), u32(config + data_at)
        out.write(f"\n## {name}: {count} records of {size:#x} at {data:x}\n")
        print(name, count, hex(data))
        for i in range(min(count, 200)):
            rec = read(data + i * size, size)
            words = struct.unpack(f"<{size // 4}I", rec)
            text = re.sub(rb"[^\x20-\x7e]", b".", rec).decode()
            out.write(f"\n[{i}] key {words[0]:#010x}\n")
            for j in range(0, len(words), 8):
                out.write("  %03x: %s\n" % (j * 4, " ".join(f"{w:08x}" for w in words[j:j + 8])))
            out.write("  text: " + text + "\n")
            # strings reached through pointers inside the record
            for w in words[1:]:
                if 0x400000 < w < 0x7FFF0000:
                    try:
                        s = read(w, 64).split(b"\0")[0]
                    except (OSError, ValueError):
                        continue
                    if len(s) >= 3 and all(32 <= c < 127 for c in s):
                        out.write(f"  -> {w:x}: {s.decode()}\n")
    # the challenge list as the game stored it (0x64 bytes per entry, see AGENTS.md)
    count, data = u32(root + 0x3E0), u32(root + 0x3E4)
    out.write(f"\n## entries: {count} of 0x64 at {data:x}\n")
    for i in range(min(count, 16)):
        words = struct.unpack("<25I", read(data + i * 0x64, 0x64))
        out.write(f"[{i}] " + " ".join(f"{w:08x}" for w in words) + "\n")
    out.write("\n## root +0x538..0x548: " + " ".join(f"{u32(root + o):08x}" for o in range(0x538, 0x548, 4)) + "\n")
    out.close()
    print("entries", count, hex(data))
    print("written", OUT)


main()
