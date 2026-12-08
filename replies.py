"""What the server answers. The running server reloads this file when it changes,
so edits apply without restarting the server or the game."""
import struct

GAME_PORT = 21126
SIMPLE_AUTH, SECURE_CONNECTION, ACCOUNT, TRACKING = 16, 11, 29, 36
PLAYER_NAME = "Player"
SUCCESS = 0x10001
NOT_IMPLEMENTED = 0x80010002
SERVER_PID, PLAYER_PID, TRACKING_PID = 2, 1000, 1001


def string(text):
    data = text.encode() + b"\0"
    return struct.pack("<H", len(data)) + data


def competition(number, kind, a, b, c, seconds_left):
    """One entry of the challenge list (method 14).

    Seen in game: the 4th number is the time left in seconds. The meaning of the
    other numbers and of the two lists is not known yet."""
    empty_list = struct.pack("<I", 0)
    return (struct.pack("<II", number, kind) + empty_list
            + struct.pack("<IIII", a, b, c, seconds_left) + empty_list + struct.pack("<I", 0))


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
    # Protocol 200 is Rayman's own "OLSStorage" service (17 methods). Layouts
    # here were read from the game's code.
    if (protocol, method) == (200, 1):  # LoadVersion
        # version, sandbox name, unknown. The game accepts only versions 91-92.
        return struct.pack("<I", 91) + string("local") + struct.pack("<I", 0)
    if protocol == 200 and method in (2, 17):  # no return values, only success
        return b""
    if (protocol, method) == (200, 3):  # player card upload (cups etc.)
        return struct.pack("<4H?", 0, 0, 0, 0, False)  # four numbers and a flag
    if (protocol, method) == (200, 14):  # the challenge list
        # Experiment: different values in each field, to see which one the
        # paintings show (600 seconds would read as 10 minutes, and so on).
        entries = [competition(n + 1, n, 600, 1200, 1800, 2400) for n in range(4)]
        return struct.pack("<I", len(entries)) + b"".join(entries)
    if (protocol, method) == (200, 16):  # a list, a number, another list
        return struct.pack("<III", 0, 0, 0)
    # Not requested yet. Shapes are from the game's code, contents are empty.
    if protocol == 200:
        empty = {
            4: struct.pack("<I", 0),                      # list
            5: struct.pack("<I", 0),                      # list
            7: b"",
            9: struct.pack("<5IB", 0, 0, 0, 0, 0, 0),     # 3 lists, 2 numbers, flag
            10: struct.pack("<3I", 0, 0, 0),              # 2 lists, number
            11: struct.pack("<BBI", 0, 0, 0) + string("") + string(""),
            12: b"",
            13: b"",
            15: struct.pack("<II", 0, 0),                 # list, number
        }
        if method in empty:
            return empty[method]
    if protocol == 200 and method in (6, 8):  # one list each; empty for now
        return struct.pack("<I", 0)
    if (protocol, method) == (49, 8):  # SetActionCompleted: an empty action
        return string("") * 3 + struct.pack("<i", 0) + string("") + struct.pack("<I", 0)
    if protocol == 49 and method in (1, 2, 5, 6, 7):  # Uplay actions, rewards, news: none
        return struct.pack("<I", 0)
    if (protocol, method) == (TRACKING, 4):  # GetConfiguration: track nothing
        return struct.pack("<I", 0)
    return None
