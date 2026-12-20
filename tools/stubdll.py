#!/usr/bin/env python3
"""Replace Ubisoft Connect with a stub, so the game starts without launching it.

    python3 -I tools/stubdll.py on [NAME]   keep the real uplay_r1_loader.dll as .real, install the stub
    python3 -I tools/stubdll.py off         put the real one back
    python3 -I tools/stubdll.py status
    python3 -I tools/stubdll.py build FILE [NAME]   only write the stub DLL

The game imports 14 functions from uplay_r1_loader.dll (all cdecl). What the game does
with each result, read from its code (call sites 406b4b, 406cf5, 8cd405, ...):
  UPLAY_Startup(418, 1, lang) -> 0 is the success path (then it asks for name and password)
  UPLAY_USER_GetUsername(buf), UPLAY_USER_GetPassword(buf): copy a string into buf
  UPLAY_USER_IsConnected -> 1 (the real one says yes while Ubisoft Connect is online)
  everything else -> 0 (no events, no friends, no achievements)
The name and password are only sent to our server, which accepts any. NAME defaults to
the Steam name. The DLL is a hand-made PE (no compiler needed), position independent.
"""
import os
import re
import struct
import sys

GAME = os.path.expanduser("~/.local/share/Steam/steamapps/common/Rayman Legends")
DLL = os.path.join(GAME, "uplay_r1_loader.dll")
REAL = DLL + ".real"
RET0 = bytes.fromhex("31c0c3")          # xor eax,eax; ret
RET1 = bytes.fromhex("b801000000c3")    # mov eax,1; ret
FUNCS = {
    "UPLAY_ACH_EarnAchievement": RET0, "UPLAY_ACH_GetAchievements": RET0,
    "UPLAY_FRIENDS_GetFriendList": RET0, "UPLAY_FRIENDS_Init": RET0,
    "UPLAY_FRIENDS_RequestFriendship": RET0, "UPLAY_GetNextEvent": RET0,
    "UPLAY_GetOverlappedOperationResult": RET0,
    "UPLAY_HasOverlappedOperationCompleted": RET0, "UPLAY_Release": RET0,
    "UPLAY_Startup": RET0, "UPLAY_Update": RET0, "UPLAY_USER_GetPassword": "pass",
    "UPLAY_USER_GetUsername": "name", "UPLAY_USER_IsConnected": RET1,
}


def steam_name():
    try:
        text = open(os.path.expanduser("~/.local/share/Steam/config/loginusers.vdf")).read()
        return re.search(r'"PersonaName"\s+"([^"]+)"', text).group(1)
    except (OSError, AttributeError):
        return "Rayman"


def copy_string(string_at):
    """cdecl f(char *buf): copy the string located `string_at` bytes after this code's
    start (position independent: call/pop finds where we are)."""
    head = bytes.fromhex("5657e8000000005e")          # push esi,edi; call +0; pop esi
    pos = len(head) - 1                               # address of the pop
    code = head + b"\x81\xc6" + struct.pack("<I", string_at - pos)
    return code + bytes.fromhex("8b7c240cacaa84c075fab8010000005f5ec3")


def build(name):
    name = name.encode("ascii", "replace")[:30] + b"\0"
    password = b"rayman\0"
    text_rva, align, falign = 0x1000, 0x1000, 0x200
    # code: each function in turn, sorted (the loader binary-searches names), then the two strings
    order = sorted(FUNCS)
    offsets, pos = {}, 0
    sizes = {n: (len(FUNCS[n]) if isinstance(FUNCS[n], bytes) else 0x28) for n in order}
    for n in order:
        offsets[n] = pos
        pos += (sizes[n] + 15) // 16 * 16
    name_at, pass_at = pos, pos + len(name)
    pos += len(name) + len(password)
    pos = (pos + 15) // 16 * 16
    code = bytearray(pos)
    for n in order:
        f = FUNCS[n]
        if f == "name":
            f = copy_string(name_at - offsets[n])
        elif f == "pass":
            f = copy_string(pass_at - offsets[n])
        assert len(f) <= sizes[n], n
        code[offsets[n]:offsets[n] + len(f)] = f
    code[name_at:name_at + len(name)] = name
    code[pass_at:pass_at + len(password)] = password
    # export table, after the code
    exp_off = len(code)
    count = len(order)
    names_blob = b"uplay_r1_loader.dll\0"
    name_rvas = []
    base = text_rva + exp_off
    dir_size = 40
    funcs_at = dir_size
    names_at = funcs_at + 4 * count
    ords_at = names_at + 4 * count
    strings_at = ords_at + 2 * count
    blob = names_blob
    dll_name_rva = base + strings_at
    for n in order:
        name_rvas.append(base + strings_at + len(blob))
        blob += n.encode() + b"\0"
    exp = struct.pack("<IIHHIIIIIII", 0, 0, 0, 0, dll_name_rva, 1, count, count,
                      base + funcs_at, base + names_at, base + ords_at)
    exp += b"".join(struct.pack("<I", text_rva + offsets[n]) for n in order)
    exp += b"".join(struct.pack("<I", r) for r in name_rvas)
    exp += b"".join(struct.pack("<H", i) for i in range(count))
    exp += blob
    section = bytes(code) + exp
    section += bytes(-len(section) % falign)
    text_vsize = len(code) + len(exp)
    reloc_rva = text_rva + (text_vsize + align - 1) // align * align
    reloc = struct.pack("<IIHH", text_rva, 12, 0, 0) + bytes(falign - 12)
    size_image = reloc_rva + align
    opt = struct.pack(
        "<HBBIIIIIIIIIHHHHHHIIIIHHIIIIII",
        0x10b, 14, 0,
        len(section), falign, 0,            # size of code, initialised data, uninitialised
        0, text_rva, text_rva,              # entry point (none), base of code, base of data
        0x10000000, align, falign,          # image base, section and file alignment
        4, 0, 0, 0, 4, 0,                   # OS, image and subsystem versions
        0, size_image, 0x200, 0,            # win32 version, image size, header size, checksum
        2, 0,                               # subsystem GUI, DLL characteristics
        0x100000, 0x1000, 0x100000, 0x1000, 0, 16)
    dirs = bytearray(16 * 8)
    struct.pack_into("<II", dirs, 0, base, len(exp))
    struct.pack_into("<II", dirs, 5 * 8, reloc_rva, 12)
    coff = struct.pack("<HHIIIHH", 0x14c, 2, 0, 0, 0, len(opt) + len(dirs), 0x2102)
    sec_text = struct.pack("<8sIIIIIIHHI", b".text", text_vsize, text_rva, len(section), 0x200,
                           0, 0, 0, 0, 0x60000020 | 0x40000000)
    sec_reloc = struct.pack("<8sIIIIIIHHI", b".reloc", 12, reloc_rva, falign,
                            0x200 + len(section), 0, 0, 0, 0, 0x42000040)
    dos = b"MZ" + bytes(0x3a) + struct.pack("<I", 0x40)
    head = dos + b"PE\0\0" + coff + opt + bytes(dirs) + sec_text + sec_reloc
    head += bytes(0x200 - len(head))
    return head + section + reloc


def main():
    cmd = sys.argv[1] if len(sys.argv) > 1 else ""
    if cmd == "build" and len(sys.argv) > 2:
        open(sys.argv[2], "wb").write(build(sys.argv[3] if len(sys.argv) > 3 else steam_name()))
    elif cmd == "on":
        if os.path.exists(REAL):
            sys.exit("already on (%s exists)" % REAL)
        os.rename(DLL, REAL)
        open(DLL, "wb").write(build(sys.argv[2] if len(sys.argv) > 2 else steam_name()))
        print("stub installed; original kept as", REAL)
    elif cmd == "off":
        if not os.path.exists(REAL):
            sys.exit("not on (no %s)" % REAL)
        os.replace(REAL, DLL)
        print("original restored")
    elif cmd == "status":
        print("stub ON" if os.path.exists(REAL) else "stub off (original in place)")
    else:
        sys.exit(__doc__)


if __name__ == "__main__":
    main()
