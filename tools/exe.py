#!/usr/bin/env python3
"""Read the game's program for protocol work. Needs binutils (objdump, strings).

    python3 -I tools/exe.py dis                 disassemble once into data/ (~1 min)
    python3 -I tools/exe.py show 58d330 58d920  code in a range, with strings noted
    python3 -I tools/exe.py func bb0410         one function: calls and field offsets
    python3 -I tools/exe.py callers 90b600      who calls an address
    python3 -I tools/exe.py str LoadVersion     find a string and the code using it

Output stays in data/, which git ignores: do not commit the game's code.
"""
import os
import re
import struct
import subprocess
import sys

EXE = os.path.expanduser("~/.local/share/Steam/steamapps/common/Rayman Legends/Rayman Legends.exe")
ASM = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "data", "code.asm")
NOISE = re.compile(r"cmp +(ebp|esi|edi),esp|call +0xd185ec|0xcccccccc|rep stos|int3")
# (virtual address, file offset, size) of .text, .rdata and .data
SECTIONS = ((0x401000, 0x400, 0x932400), (0xD34000, 0x932800, 0x111800), (0xE46000, 0xA44000, 0x9B800))


def to_offset(va):
    for start, offset, size in SECTIONS:
        if start <= va < start + size:
            return va - start + offset


def to_va(offset):
    for start, first, size in SECTIONS:
        if first <= offset < first + size:
            return offset - first + start


def rows():
    with open(ASM) as f:
        for line in f:
            m = re.match(r"\s+([0-9a-f]+):\s+(.*)", line)
            if m:
                yield int(m[1], 16), m[2]


def main(args):
    command, rest = args[0], args[1:]
    if command == "dis":
        os.makedirs(os.path.dirname(ASM), exist_ok=True)
        with open(ASM, "w") as f:
            subprocess.run(["objdump", "-d", "-M", "intel", "--no-show-raw-insn", EXE], stdout=f, check=True)
        return
    with open(EXE, "rb") as f:
        data = f.read()

    def note(instruction):
        m = re.search(r"0x([0-9a-f]{6})\b", instruction)
        offset = to_offset(int(m[1], 16)) if m and int(m[1], 16) >= 0xD34000 else None
        if offset is not None:
            text = data[offset:offset + 90].split(b"\0")[0]
            if len(text) > 3 and all(31 < c < 127 for c in text):
                return f'{instruction}    ; "{text.decode()}"'
        return instruction

    if command == "show":
        low, high = int(rest[0], 16), int(rest[1], 16)
        for address, instruction in rows():
            if low <= address < high and not NOISE.search(instruction):
                print(f"{address:x}: {note(instruction)}")
    elif command == "func":
        start, inside = int(rest[0], 16), False
        for address, instruction in rows():
            inside = inside or address == start
            if inside:
                if re.search(r"call|jmp|add +e[a-d]x,0x|push +0x|ret", instruction) and not NOISE.search(instruction):
                    print(f"{address:x}: {note(instruction)}")
                if instruction.startswith(("ret", "int3")):
                    break
    elif command == "callers":
        target = f"0x{int(rest[0], 16):x}"
        for address, instruction in rows():
            if instruction.split()[:2] == ["call", target]:
                print(f"{address:x}")
    elif command == "str":
        found = data.find(rest[0].encode())
        while found >= 0:
            start = data.rfind(b"\0", 0, found) + 1
            va = to_va(start)
            if va:
                uses, i = [], data.find(struct.pack("<I", va))
                while i >= 0:
                    if to_va(i):
                        uses.append(f"{to_va(i):x}")
                    i = data.find(struct.pack("<I", va), i + 1)
                print(f"{va:x} {data[start:start + 100].split(bytes(1))[0]!r} used at {uses[:12]}")
            found = data.find(rest[0].encode(), found + 1)


if __name__ == "__main__":
    if len(sys.argv) < 2:
        sys.exit(__doc__)
    main(sys.argv[1:])
