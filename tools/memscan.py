#!/usr/bin/env python3
"""Look for text in the running game's memory (read only). Needs sudo.

    sudo python3 -I tools/memscan.py challenge_ 'competitions'

Finds each ASCII (and UTF-16) match in the Rayman Legends process and writes the
bytes around it to data/memscan.txt (at most 40 matches per word, 400 bytes each).
It never writes to the game. The output is the game's data: do not commit it.
"""
import os
import re
import sys

OUT = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "data", "memscan.txt")
BEFORE, AFTER, LIMIT = 80, 320, 40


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


def main(words):
    pid = find_pid()
    if pid is None:
        sys.exit("game not running")
    patterns = []
    for w in words:
        b = w.encode()
        patterns.append((w, "ascii", re.compile(re.escape(b))))
        patterns.append((w, "utf16", re.compile(re.escape(b.decode().encode("utf-16-le")))))
    counts = {}
    out = open(OUT, "w")
    mem = open(f"/proc/{pid}/mem", "rb", 0)
    with open(f"/proc/{pid}/maps") as maps:
        for line in maps:
            parts = line.split()
            if "r" not in parts[1] or (len(parts) > 5 and parts[5] in ("[vvar]", "[vsyscall]")):
                continue
            lo, hi = (int(x, 16) for x in parts[0].split("-"))
            if hi - lo > 1 << 30:
                continue
            try:
                mem.seek(lo)
                data = mem.read(hi - lo)
            except (OSError, ValueError, OverflowError):
                continue
            for word, kind, rx in patterns:
                for m in rx.finditer(data):
                    key = (word, kind)
                    counts[key] = counts.get(key, 0) + 1
                    if counts[key] > LIMIT:
                        break
                    a = max(0, m.start() - BEFORE)
                    chunk = data[a:m.start() + AFTER]
                    out.write(f"== {word} {kind} at {lo + m.start():x}\n{chunk.hex()}\n")
                    out.write(re.sub(rb"[^\x20-\x7e]", b".", chunk).decode() + "\n")
    out.close()
    print("matches:", {f"{k[0]}/{k[1]}": v for k, v in counts.items()})
    print("written", OUT)


main(sys.argv[1:] or ["challenge_", "competitions"])
