#!/usr/bin/env python3
"""List and extract files of the game's .ipk bundles (read only).

    python3 -I tools/ipk.py list  BUNDLE [text]       list files, optionally those containing text
    python3 -I tools/ipk.py get   BUNDLE text OUTDIR  extract files whose path contains text
    python3 -I tools/ipk.py build OUT.ipk PATH=FILE ...  write a patch bundle (files stored as they are)

The format (big-endian, version 5) was worked out from patch_PC.ipk and Bundle_PC.ipk:
header: magic 50ec12ba, version, platform, base offset (where file data starts), count, ...,
count again at 0x2c, then at 0x30 one entry per file:
  u32 offsets-count (1), u32 size, u32 compressed size (0 = stored), u64 FILETIME,
  u64 offset (from the base offset), u32 length + folder, u32 length + name, u32, u32.
Files are zlib streams when the compressed size is not 0. Extracted files are the game's
data: put them in data/ and do not commit them.
"""
import os
import struct
import sys
import zlib


def entries(f):
    head = f.read(0x30)
    magic, version, platform, base, count = struct.unpack_from(">5I", head, 0)
    assert magic == 0x50EC12BA and version == 5, "not a version 5 ipk"
    out = []
    pos = 0x30
    for _ in range(count):
        f.seek(pos)
        raw = f.read(8192)
        n, size, csize, stamp = struct.unpack_from(">IIIQ", raw, 0)
        o = 20
        offsets = struct.unpack_from(">%dQ" % n, raw, o)
        o += 8 * n
        folder_len = struct.unpack_from(">I", raw, o)[0]
        folder = raw[o + 4:o + 4 + folder_len].decode()
        o += 4 + folder_len
        name_len = struct.unpack_from(">I", raw, o)[0]
        name = raw[o + 4:o + 4 + name_len].decode()
        o += 4 + name_len + 8
        out.append((folder + name, size, csize, base + offsets[0]))
        pos += o
    return out


def read_file(f, entry):
    path, size, csize, offset = entry
    f.seek(offset)
    data = f.read(csize or size)
    return zlib.decompress(data) if csize else data


def build(out, files):
    """Write a patch bundle like the game's patch_PC.ipk: the 0x30 byte header copied from the
    training room mod (platform 0, engine version 4bfc7c03), one entry per file, then the data.
    The two values after each name are zero in that mod. `files` maps a path inside the bundle
    (cache/itf_cooked/pc/...) to bytes."""
    entries, data, offset = b"", b"", 0
    stamp = 0x01D9F8AACFF63E3C  # a FILETIME from the mod; the game does not look at it
    for path, content in files.items():
        folder, name = path.rsplit("/", 1)
        folder += "/"
        entries += struct.pack(">IIIQQ", 1, len(content), 0, stamp, offset)
        entries += struct.pack(">I", len(folder)) + folder.encode() + struct.pack(">I", len(name)) + name.encode()
        entries += struct.pack(">II", 0, 0)
        data += content
        offset += len(content)
    base = 0x30 + len(entries)
    count = len(files)
    head = struct.pack(">12I", 0x50EC12BA, 5, 0, base, count, 0, 1, 1, 0, 0x4BFC7C03, 0, count)
    with open(out, "wb") as f:
        f.write(head + entries + data)


def main():
    if len(sys.argv) >= 3 and sys.argv[1] == "build":
        files = {}
        for pair in sys.argv[3:]:
            path, source = pair.split("=", 1)
            with open(source, "rb") as f:
                files[path] = f.read()
        build(sys.argv[2], files)
        return
    if len(sys.argv) < 3:
        sys.exit(__doc__)
    with open(sys.argv[2], "rb") as f:
        files = entries(f)
        if sys.argv[1] == "list":
            needle = sys.argv[3] if len(sys.argv) > 3 else ""
            for path, size, csize, offset in files:
                if needle in path:
                    print(f"{size:9d} {csize:9d} {offset:11d} {path}")
        elif sys.argv[1] == "get":
            needle, out = sys.argv[3], sys.argv[4]
            for entry in files:
                if needle in entry[0]:
                    target = os.path.join(out, entry[0].replace("/", "__"))
                    os.makedirs(out, exist_ok=True)
                    with open(target, "wb") as g:
                        g.write(read_file(f, entry))
                    print(target)
        else:
            sys.exit(__doc__)


main()
