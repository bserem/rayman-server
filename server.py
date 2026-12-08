#!/usr/bin/env python3
"""Local Rayman Legends online server. Stage 1: answer the configuration request
and record what the game sends next.

    sudo python3 -I server.py on     # point the Ubisoft names at this PC
    sudo python3 -I server.py run    # run the server (Ctrl+C to stop)
    sudo python3 -I server.py off    # undo "on"
"""
import datetime
import http.server
import json
import os
import re
import secrets
import socket
import ssl
import struct
import subprocess
import sys
import threading
import zlib

HOSTS = "/etc/hosts"
MARK = "# rayman-server"
NAMES = "onlineconfigservice.ubi.com cert-onlineconfigservice.ubi.com signupservice.ubi.com"
HERE = os.path.dirname(os.path.abspath(__file__))
DATA = os.path.join(HERE, "data")
HTTP_PORT = int(os.environ.get("RS_HTTP", 80))
HTTPS_PORT = int(os.environ.get("RS_HTTPS", 443))
GAME_PORT = int(os.environ.get("RS_GAME", 21126))

CONFIG = [{"Name": "SandboxUrl", "Values": [f"prudp:/address=127.0.0.1;port={GAME_PORT}"]}]
SECRET = re.compile(r'(?i)((?:pass(?:word)?|ticket|token|email|username)[\w-]*["\']?\s*(?:[:=]|>)\s*["\']?)'
                    r'[^"\'&<,}\s]+')
lock = threading.Lock()


def log(text):
    line = f"{datetime.datetime.now():%H:%M:%S} {text}"
    with lock:
        print(line, flush=True)
        with open(os.path.join(DATA, "server.log"), "a") as f:
            f.write(line + "\n")


def redact(text):
    return SECRET.sub(r"\1[hidden]", text)


class Handler(http.server.BaseHTTPRequestHandler):
    timeout = 15

    def handle_any(self):
        scheme = "https" if isinstance(self.connection, ssl.SSLSocket) else "http"
        log(f"{scheme} {self.command} {self.headers.get('Host')}{redact(self.path)}")
        for key, value in self.headers.items():
            hidden = key.lower() in ("authorization", "cookie")
            log(f"    {key}: {'[hidden]' if hidden else redact(value)}")
        length = min(int(self.headers.get("Content-Length") or 0), 65536)
        if length:
            log("    body: " + redact(self.rfile.read(length).decode("utf-8", "replace")))
        if "/OnlineConfigService.svc/GetOnlineConfig" in self.path:
            status, body = 200, json.dumps(CONFIG).encode()
        elif self.path.endswith("/PublicSignupService.svc/REST/LogInAndGet"):
            # The game only Base64-encodes these bytes and passes them on.
            token = list(b"local-rayman-server-token")
            status, body = 200, json.dumps({"LogInAndGetResult": {"Token": token}}).encode()
        else:
            status, body = 404, b""
        log(f"    -> {status}")
        self.send_response(status)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    do_GET = do_POST = do_PUT = handle_any

    def log_message(self, *args):
        pass


def describe(hello):
    names = [n for n in NAMES.split() if n.encode() in hello]
    return (f"hello {hello[:3].hex()}/{hello[9:11].hex()}, "
            f"name {names[0] if names else 'not sent'}")


class Server(http.server.ThreadingHTTPServer):
    tls = None

    def finish_request(self, request, address):
        if self.tls:
            request.settimeout(15)
            offer = ""
            try:
                # Record what the client offers: version and server name.
                hello = request.recv(4096, socket.MSG_PEEK)
                offer = describe(hello)
                request = self.tls.wrap_socket(request, server_side=True)
            except (ssl.SSLError, OSError) as error:
                log(f"https handshake failed: {error} ({offer})")
                return
        super().finish_request(request, address)


# --- Game protocol (Quazal PRUDP, as used by Rayman Legends) -------------------
# Layout checked against 5th-echelon (github.com/unixoide/5th-echelon); the
# 4-byte checksum and the access key come from the game's own packets.
ACCESS_KEY = b"LhQ6EFaR"
CIPHER_KEY = b"CD&ML"
SYN, CONNECT, STREAM, DISCONNECT, PING = range(5)
ACK, RELIABLE, NEED_ACK, HAS_SIZE = 1, 2, 4, 8
TYPES = ("SYN", "CONNECT", "DATA", "DISCONNECT", "PING", "USER", "ROUTE", "RAW")


def checksum(data):
    padded = data + bytes(-len(data) % 4)
    total = sum(struct.unpack(f"<{len(padded) // 4}I", padded))
    return (total + (sum(ACCESS_KEY) & 0xFF)) & 0xFFFFFFFF


def rc4(data):
    state, j = list(range(256)), 0
    for i in range(256):
        j = (j + state[i] + CIPHER_KEY[i % len(CIPHER_KEY)]) & 0xFF
        state[i], state[j] = state[j], state[i]
    i = j = 0
    out = bytearray()
    for byte in data:
        i = (i + 1) & 0xFF
        j = (j + state[i]) & 0xFF
        state[i], state[j] = state[j], state[i]
        out.append(byte ^ state[(state[i] + state[j]) & 0xFF])
    return bytes(out)


def parse(data):
    source, dest, type_flags, session, signature, sequence = struct.unpack_from("<BBBBIH", data)
    packet = {"source": source, "dest": dest, "type": type_flags & 7, "flags": type_flags >> 3,
              "session": session, "signature": signature, "sequence": sequence}
    offset = 10
    if packet["type"] in (SYN, CONNECT):
        packet["conn"], = struct.unpack_from("<I", data, offset)
        offset += 4
    if packet["type"] == STREAM:
        packet["fragment"] = data[offset]
        offset += 1
    if packet["flags"] & HAS_SIZE:
        size, = struct.unpack_from("<H", data, offset)
        offset += 2
    else:
        size = len(data) - offset - 4
    if size < 0 or offset + size + 4 > len(data):
        raise ValueError("bad packet length")
    payload = data[offset:offset + size]
    packet["valid"] = struct.unpack_from("<I", data, offset + size)[0] == checksum(data[:offset + size])
    if payload and packet["type"] != SYN:
        payload = rc4(payload)
        compressed, payload = payload[0], payload[1:]
        if compressed:
            payload = zlib.decompressobj().decompress(payload, 65536)
    packet["payload"] = payload
    return packet


def build(packet):
    data = struct.pack("<BBBBIH", packet["source"], packet["dest"],
                       packet["type"] | packet["flags"] << 3, packet["session"],
                       packet["signature"], packet["sequence"])
    if packet["type"] in (SYN, CONNECT):
        data += struct.pack("<I", packet["conn"])
    if packet["type"] == STREAM:
        data += bytes([packet["fragment"]])
    payload = packet["payload"]
    if payload and packet["type"] != SYN:
        payload = rc4(b"\0" + payload)
    data += struct.pack("<H", len(payload)) + payload
    return data + struct.pack("<I", checksum(data))


# --- Remote method calls --------------------------------------------------------
SIMPLE_AUTH, SECURE_CONNECTION, ACCOUNT, TRACKING = 16, 11, 29, 36
PLAYER_NAME = "Player"
SUCCESS = 0x10001
NOT_IMPLEMENTED = 0x80010002
SERVER_PID, PLAYER_PID, TRACKING_PID = 2, 1000, 1001


def string(text):
    data = text.encode() + b"\0"
    return struct.pack("<H", len(data)) + data


def call(protocol, method, arguments):
    """Return the result bytes of a method, or None if it is not supported."""
    if protocol == SIMPLE_AUTH and method in (2, 4):  # LoginWithToken, Login
        # Login is used by the game's own "Tracking" analytics account.
        pid = PLAYER_PID if method == 2 else TRACKING_PID
        # The game treats a non-empty address here as "reconnect there and log in
        # again", and fails if it is redirected twice. Empty means "stay".
        connection = string("") + struct.pack("<I", 0) + string("")
        return struct.pack("<II", SUCCESS, pid) + connection + string("")
    registers = ((SIMPLE_AUTH, 6), (SECURE_CONNECTION, 1), (SECURE_CONNECTION, 4))
    if (protocol, method) in registers:  # Register, RegisterEx
        # The address the server "sees" the game at: its usual local port.
        url = "prudp:/address=127.0.0.1;port=3074;sid=15;type=3"
        return struct.pack("<II", SUCCESS, 1) + string(url)
    if (protocol, method) == (ACCOUNT, 3):  # GetAccount
        status = struct.pack("<I???", 0, False, False, False)
        account = (string("local-player") + string(PLAYER_NAME) + string("") + status
                   + string("") + struct.pack("<QI", 0, 0) + string("US")
                   + struct.pack("<??", False, False) + string("") + string("") + string("en")
                   + struct.pack("<I", 0))  # no external accounts
        return account + struct.pack("<?", True)  # the account exists
    if (protocol, method) == (200, 1):  # Rayman's own storage service
        # A probe, not a known layout: zeros usually read as empty lists.
        return bytes(64)
    if protocol == 49 and method in (1, 5, 7):  # Uplay actions, rewards, news: none
        return struct.pack("<I", 0)
    if (protocol, method) == (TRACKING, 4):  # GetConfiguration: track nothing
        return struct.pack("<I", 0)
    return None


def respond(data):
    """Answer one request message, or return None if it is not a request."""
    if len(data) < 13 or not data[4] & 0x80:
        return None
    protocol, offset = data[4] & 0x7F, 5
    if protocol == 0x7F:
        protocol, = struct.unpack_from("<H", data, offset)
        offset += 2
    call_id, method = struct.unpack_from("<II", data, offset)
    result = call(protocol, method, data[offset + 8:])
    head = bytes([protocol]) if protocol < 0x7F else b"\x7f" + struct.pack("<H", protocol)
    if result is None:
        log(f"    NOT SUPPORTED: protocol {protocol} method {method}")
        body = head + b"\0" + struct.pack("<II", NOT_IMPLEMENTED, call_id)
    else:
        log(f"    answered: protocol {protocol} method {method}")
        body = head + b"\1" + struct.pack("<II", call_id, method | 0x8000) + result
    return struct.pack("<I", len(body)) + body


class Game:
    def __init__(self, port):
        self.port = port
        self.clients = {}

    def answer(self, data, address):
        """Return the replies to one datagram."""
        packet = parse(data)
        kind = TYPES[packet["type"]]
        who = (address, packet["source"])
        log(f"udp {self.port} {kind} from {packet['source']:02x} to {packet['dest']:02x} seq {packet['sequence']}"
            f" flags {packet['flags']} payload {len(packet['payload'])}"
            f"{'' if packet['valid'] else '  CHECKSUM MISMATCH: ' + data.hex()}")
        if packet["flags"] & ACK:
            return []
        reply = dict(packet, source=packet["dest"], dest=packet["source"],
                     flags=ACK | HAS_SIZE, payload=b"")
        if packet["type"] == SYN:
            client = self.clients.get(who)
            if client is None or client["connected"]:
                client = self.clients[who] = {
                    "server": secrets.randbits(32), "client": 0, "session": secrets.randbits(8),
                    "connected": False, "sequence": 1, "seen": set()}
            reply.update(session=0, signature=0, conn=client["server"])
            return [build(reply)]
        client = self.clients.get(who)
        if client is None:
            log("    unknown connection, ignored")
            return []
        if packet["type"] == CONNECT:
            client["client"] = packet["conn"]
            client["connected"] = True
            reply.update(conn=0)
        if packet["payload"]:
            describe_message(packet)
        reply.update(signature=client["client"], session=client["session"])
        replies = [build(reply)] if packet["flags"] & NEED_ACK else []
        # A resent packet is acknowledged again but answered only once.
        if packet["type"] == STREAM and packet["sequence"] not in client["seen"]:
            client["seen"].add(packet["sequence"])
            answer = respond(packet["payload"])
            if answer:
                replies.append(build({
                    "source": packet["dest"], "dest": packet["source"], "type": STREAM,
                    "flags": RELIABLE | NEED_ACK | HAS_SIZE, "session": client["session"],
                    "signature": client["client"], "sequence": client["sequence"],
                    "fragment": 0, "payload": answer}))
                client["sequence"] += 1
        return replies


def describe_message(packet):
    data = packet["payload"]
    if packet["type"] == STREAM and packet["fragment"] == 0 and len(data) >= 13 and data[4] & 0x80:
        protocol, offset = data[4] & 0x7F, 5
        if protocol == 0x7F and len(data) >= 15:
            protocol, = struct.unpack_from("<H", data, offset)
            offset += 2
        call_id, method = struct.unpack_from("<II", data, offset)
        log(f"    request: protocol {protocol} method {method} call {call_id}")
    log(f"    data: {data.hex()}")


def udp(sock):
    game = Game(sock.getsockname()[1])
    while True:
        data, address = sock.recvfrom(65535)
        try:
            for reply in game.answer(data, address):
                sock.sendto(reply, address)
        except (ValueError, IndexError, struct.error, zlib.error) as error:
            log(f"udp could not read ({error}): {data.hex()}")


def certificate():
    cert, key = os.path.join(DATA, "cert.pem"), os.path.join(DATA, "key.pem")
    if not (os.path.exists(cert) and os.path.exists(key)):
        subprocess.run(["openssl", "req", "-x509", "-newkey", "rsa:2048", "-nodes", "-days", "3650",
                        "-subj", "/CN=onlineconfigservice.ubi.com",
                        "-addext", "subjectAltName=" + ",".join("DNS:" + n for n in NAMES.split()),
                        "-keyout", key, "-out", cert], check=True, capture_output=True)
    return cert, key


def run():
    web = Server(("127.0.0.1", HTTP_PORT), Handler)
    secure = Server(("127.0.0.1", HTTPS_PORT), Handler)
    game = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    game.bind(("127.0.0.1", GAME_PORT))
    # The low ports are open now, so give up root before handling any data.
    if os.geteuid() == 0:
        uid, gid = int(os.environ.get("SUDO_UID", 65534)), int(os.environ.get("SUDO_GID", 65534))
        os.setgroups([])
        os.setgid(gid)
        os.setuid(uid)
    os.umask(0o077)
    os.makedirs(DATA, exist_ok=True)
    secure.tls = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
    # The game is from 2013 and speaks old TLS. This only listens on 127.0.0.1.
    secure.tls.set_ciphers("ALL:@SECLEVEL=0")
    secure.tls.minimum_version = ssl.TLSVersion.TLSv1
    secure.tls.load_cert_chain(*certificate())
    for target in (web.serve_forever, secure.serve_forever, lambda: udp(game)):
        threading.Thread(target=target, daemon=True).start()
    log(f"listening on http {HTTP_PORT}, https {HTTPS_PORT}, udp {GAME_PORT}")
    try:
        threading.Event().wait()
    except KeyboardInterrupt:
        log("stopped")


def edit_hosts(enable):
    with open(HOSTS) as f:
        lines = [line for line in f.read().splitlines() if not line.endswith(MARK)]
    if enable:
        clash = [l for l in lines if not l.lstrip().startswith("#") and "ubi.com" in l]
        if clash:
            sys.exit("Remove these lines from /etc/hosts first:\n" + "\n".join(clash))
        lines.append(f"127.0.0.1 {NAMES} {MARK}")
    with open(HOSTS, "w") as f:
        f.write("\n".join(lines) + "\n")
    print("Redirect", "added." if enable else "removed.", "Restart the game.")


if __name__ == "__main__":
    action = sys.argv[1] if len(sys.argv) == 2 else ""
    if action == "run":
        run()
    elif action in ("on", "off"):
        try:
            edit_hosts(action == "on")
        except PermissionError:
            sys.exit("Run this with sudo.")
    else:
        sys.exit(__doc__)
