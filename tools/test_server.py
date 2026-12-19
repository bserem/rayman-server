#!/usr/bin/env python3
"""End-to-end test on spare ports. Usage: python3 -I tools/test_server.py . /tmp"""
import importlib.util, sys, struct, socket, subprocess, time, os, shutil, tempfile
sys.dont_write_bytecode = True
src, tmp = sys.argv[1], sys.argv[2]
spec = importlib.util.spec_from_file_location("s", os.path.join(src, "server.py")); s = importlib.util.module_from_spec(spec); spec.loader.exec_module(s)
d = tempfile.mkdtemp(dir=tmp)
for f in ("server.py", "replies.py"): shutil.copy(os.path.join(src, f), d)
env = dict(os.environ, RS_HTTP="18080", RS_HTTPS="18443", RS_GAME="31126")
def start():
    p = subprocess.Popen([sys.executable, "-W", "ignore", "-I", os.path.join(d, "server.py"), "run"], env=env, stdout=subprocess.PIPE, text=True)
    while "listening" not in p.stdout.readline(): pass
    return p
srv = start()
u = socket.socket(2, 2); u.settimeout(3); addr = ("127.0.0.1", 31126)
u.sendto(bytes.fromhex("3f31200000000000000000000000b8312000"), addr)
sig = s.parse(u.recv(999))["conn"]
def send(**kw):
    p = dict(source=0x3f, dest=0x31, session=7, signature=sig, flags=14, payload=b""); p.update(kw)
    u.sendto(s.build(p), addr); return s.parse(u.recv(2000))
def request(seq, protocol, method):
    head = bytes([0x80 | protocol]) if protocol < 0x7f else b"\xff" + struct.pack("<H", protocol)
    body = head + struct.pack("<II", seq, method)
    assert send(type=s.STREAM, sequence=seq, fragment=0, payload=struct.pack("<I", len(body)) + body)["flags"] & 1
    return s.parse(u.recv(2000))["payload"]
# layouts of the painting replies (read from the game's code; a wrong size shifts every field)
sys.path.insert(0, src); import replies
row = replies.call(200, 16, struct.pack("<I", 0))
# the row's u32 after the string is the level seed (verified with RLCM)
assert struct.unpack_from("<I", row, 48)[0] == replies.challenge_seed(replies.challenge_id(0)), "method 16 seed"
# 92 bytes of row and seconds, then the score board: count 4 + row (u32, "Player" 9, 5 x u32 = 33)
assert len(row) == 92 + 4 + 33 and struct.unpack_from("<I", row, 0)[0] == replies.challenge_id(0), "method 16 row"
assert row[4:6] == b"\x07\x00" and row[6:13] == b"Player\0", "method 16 name"
assert struct.unpack_from("<II", row, 29) == replies.challenge_for(0)[:2], "method 16 world"
assert len(replies.call(200, 14, b"")) == 4 + 4 * 36, "method 14 entries"
# rotation: a full week left at Monday 00:00 UTC, one second before it a single second
monday = 1797206400
assert time.gmtime(monday).tm_wday == 0 and replies.seconds_left(1, monday) == 604800 and replies.seconds_left(1, monday - 1) == 1
assert replies.seconds_left(0, monday) == 86400 and replies.period(1, monday - 1) != replies.period(1, monday)
assert all(replies.challenge_id(p) % 4 == (p + 1000) % 4 for p in range(4)), "ids carry their position"
send(type=s.CONNECT, sequence=1, conn=5)
r = request(2, 16, 2); assert r[4] == 16 and r[5] == 1 and struct.unpack_from("<IIII", r, 6) == (2, 0x8002, 0x10001, 1000)
assert request(3, 200, 1)[4:8] == b"\x7f\xc8\x00\x01"
assert request(4, 99, 1)[5] == 0                      # unknown -> error
# live edit
f = os.path.join(d, "replies.py"); t = open(f).read()
open(f, "w").write(t.replace("def call(protocol, method, arguments):\n", "def call(protocol, method, arguments):\n    if protocol == 99:\n        return b'new'\n", 1))
assert request(5, 99, 1).endswith(b"new")
open(f, "w").write("this is not python (")
assert request(6, 99, 1).endswith(b"new")             # bad edit keeps old
open(f, "w").write(t)
# server restart keeps the connection
srv.terminate(); srv.wait(); srv = start()
assert request(7, 16, 2)[5] == 1
srv.terminate(); print("ALL CHECKS PASSED")

