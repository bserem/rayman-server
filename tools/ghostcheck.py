#!/usr/bin/env python3
"""Show what the game checks before it accepts a downloaded ghost (read only). Needs sudo.

    sudo python3 -I tools/ghostcheck.py

The code at 4cc5f0 loads a downloaded ghost only if the parsed header has version >= 12,
root+0x268 and root+0x290 are non-zero and the header's u32 at struct+0x498 equals
root+0x294 (root = the pointer at 0xee7868). This prints those fields, the header
fields of the ghost we serve, and the download queue (root+0x438 count, +0x43c data).
Run it in the challenge room and again during the level.
"""
import os
import struct
import sys

HERE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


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
print(f"root {root:x}")
for off in (0x268, 0x290, 0x294, 0x298, 0x2A0, 0x2A4):
    print(f"  root+{off:#x} = {u32(root + off):#010x}")
count, data = u32(root + 0x438), u32(root + 0x43C)
print(f"download queue: {count} items of 0x30 at {data:x}")
for i in range(min(count, 8)):
    words = struct.unpack("<12I", read(data + i * 0x30, 0x30))
    print(f"  [{i}] " + " ".join(f"{w:08x}" for w in words))
