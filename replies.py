"""What the server answers. The running server reloads this file when it changes,
so edits apply without restarting the server or the game."""
import json
import os
import pwd
import shutil
import struct
import threading
import time

GAME_PORT = 21126
SIMPLE_AUTH, SECURE_CONNECTION, ACCOUNT, TRACKING = 16, 11, 29, 36
PLAYER_NAME = "Player"
SUCCESS = 0x10001
NOT_IMPLEMENTED = 0x80010002
SERVER_PID, PLAYER_PID, TRACKING_PID = 2, 1000, 1001


def string(text):
    data = text.encode() + b"\0"
    return struct.pack("<H", len(data)) + data


# World keys of the game's `competitionsLevels` table (read from its memory).
RUN, SPIKYROAD, GOINGUP, CASTLE, SHAOLIN = 0x7C857D5D, 0x66D13E77, 0x1CE567C2, 0x51336C3A, 0xFEB74F1A


# Everything the game's own table offers per position (0 Daily, 1 Weekly, 2 Daily
# Expert, 3 Weekly Expert): (world, mode, goal, limit), read from its memory (tools/memdump.py).
# Modes: 0 as far as you can, 1 grab them quickly, 2 get there quickly, 4 and 5 are
# the Dojo's. Verified by playing: position 0 run/1, position 2 goingup/0, position 3
# run/1. The rest is untried.
LEVELS = {
    0: [
        (RUN, 0, -1.0, 30.0),
        (RUN, 1, 150.0, 180.0),
        (RUN, 2, 250.0, 180.0),
        (SPIKYROAD, 0, -1.0, 30.0),
        (SPIKYROAD, 1, 150.0, 180.0),
        (SPIKYROAD, 2, 250.0, 180.0),
        (CASTLE, 0, -1.0, 30.0),
        (SHAOLIN, 1, 200.0, 180.0),
        (SHAOLIN, 5, 60.0, 5.0),
    ],
    1: [
        (RUN, 0, -1.0, 30.0),
        (RUN, 1, 200.0, 180.0),
        (RUN, 2, 300.0, 180.0),
        (SPIKYROAD, 0, -1.0, 30.0),
        (SPIKYROAD, 1, 200.0, 180.0),
        (SPIKYROAD, 2, 300.0, 180.0),
        (CASTLE, 0, -1.0, 30.0),
        (SHAOLIN, 1, 250.0, 180.0),
        (SHAOLIN, 5, 60.0, 5.0),
    ],
    2: [
        (RUN, 0, -1.0, 30.0),
        (RUN, 1, 200.0, 180.0),
        (RUN, 2, 300.0, 180.0),
        (SPIKYROAD, 0, -1.0, 30.0),
        (SPIKYROAD, 1, 200.0, 180.0),
        (SPIKYROAD, 2, 300.0, 180.0),
        (GOINGUP, 0, -1.0, 30.0),
        (GOINGUP, 2, 250.0, 180.0),
        (CASTLE, 0, -1.0, 20.0),
        (CASTLE, 1, 150.0, 180.0),
        (SHAOLIN, 4, -1.0, 5.0),
        (SHAOLIN, 1, 250.0, 180.0),
        (SHAOLIN, 5, 60.0, 5.0),
    ],
    3: [
        (RUN, 0, -1.0, 30.0),
        (RUN, 1, 250.0, 180.0),
        (RUN, 2, 350.0, 180.0),
        (SPIKYROAD, 0, -1.0, 30.0),
        (SPIKYROAD, 1, 250.0, 180.0),
        (SPIKYROAD, 2, 350.0, 180.0),
        (GOINGUP, 0, -1.0, 30.0),
        (GOINGUP, 2, 300.0, 180.0),
        (CASTLE, 0, -1.0, 30.0),
        (CASTLE, 1, 200.0, 180.0),
        (SHAOLIN, 4, -1.0, 5.0),
        (SHAOLIN, 1, 300.0, 180.0),
        (SHAOLIN, 5, 60.0, 5.0),
    ],
}


# Mixes: one world's scene (background, camera, special actors) with the bricks of another
# world. The generator file is a copy of the other world's generator that tools/mix.py adds to
# the game under the scene world's folder (patch_PC.ipk); the game's table row is then pointed
# at the new name in memory (set_row_generator). VERIFIED (19-20 Dec): castle scene with run
# bricks and run scene with castle bricks both load and play. Castle bricks need the scene's
# Murfy (a `DRCPlayer` actor in challenge_castle_main_am): in another scene the levers have no
# Murfy, so castle bricks stay in the castle scene. Whether spikyroad bricks and scene fit
# other worlds is untried.
# world key: (folder under cache/itf_cooked/pc/world/challenge/, short name, generator copied)
WORLD_FILES = {
    RUN: ("run/challengerun/brick/", "run", "challenge_run_default_normal"),
    SPIKYROAD: ("goingdown/spikyroad/brick/", "spiky", "challenge_spikyroad_default_normal"),
    CASTLE: ("drc/drc_run/brick/", "drc", "challenge_drc_castle_default_normal"),
}
# (scene world, bricks world)
# VERIFIED by playing: run bricks fit any horizontal scene (castle: plays; spikyroad scene:
# plays, jungle background). Spikyroad bricks are VERTICAL (a fall through a vine tunnel), so
# in a horizontal scene half the screen is empty and the level cannot be played. Castle bricks
# need their own scene's Murfy. So run bricks are the only donor.
# RESULT (20 Dec): every mix that loads is NOT PLAYABLE ("they load, they are not playable"),
# so the list is empty and nothing is mixed. The machinery (tools/mix.py, set_row_generator,
# data/force_mix) stays for other experiments.
MIX_PAIRS = []


def mix_name(scene, bricks):
    return f"challenge_{WORLD_FILES[scene][1]}_x_{WORLD_FILES[bricks][1]}.isg"


# Mixes are "as far as you can" (mode 0), which every one of these scenes has in the table.
MIXES = {p: [(scene, 0, -1.0, 30.0, mix_name(scene, bricks)) for scene, bricks in MIX_PAIRS] for p in range(4)}


def variants(option):
    """The game's table row and versions of it with other numbers. VERIFIED: the game takes
    the goal and the limit from our 200/16 row, not from its table (HUD showed 0 m/100 m
    for a goal of 100). Which numbers are playable is partly a guess: only values at or
    below the table's goals are used (a level may not hold more lums or metres than the
    table's biggest goal), and "as far as you can" (goal -1) only changes its limit."""
    world, mode, goal, limit = option[:4]
    extra = option[4:]  # the generator name of a mix, if any
    if goal < 0:  # as far as you can: other limits (the table has 30 or 20)
        return [option] + [(world, mode, goal, limit * f) + extra for f in (1.5, 2.0)]
    if mode in (1, 2):  # lums or metres quickly: a sprint with half the goal in half the time
        return [option, (world, mode, round(goal / 2), limit / 2) + extra]
    return [option]  # the Dojo modes stay as they are


def rotation(position):
    """The options of a position with the worlds taking turns, so that two days in
    a row are never the same world (until a world runs out of modes)."""
    worlds = {}
    for option in LEVELS[position] + MIXES.get(position, []):
        for variant in variants(option):
            worlds.setdefault(option[0], []).append(variant)
    rounds = max(len(options) for options in worlds.values())
    return [options[i] for i in range(rounds) for options in worlds.values() if i < len(options)]


def rotation_offset():
    """For testing: `echo 1 > data/rotation_offset` moves every challenge on by one
    day (daily) or week (weekly), so combinations can be tried without waiting. No
    file means 0, the real schedule. The ids change with it, so the game sees new challenges."""
    try:
        with open(os.path.join(DATA_DIR, "rotation_offset")) as f:
            return int(f.read().strip() or 0)
    except (OSError, ValueError, TypeError):
        return 0


def period(position, now=None):
    """Which day (positions 0, 2) or week (positions 1, 3, starting Monday, UTC)
    it is: the challenge stays the same for that long."""
    days = int((time.time() if now is None else now) // 86400)
    return (days if position in (0, 2) else (days + 3) // 7) + rotation_offset()


def seconds_left(position, now=None):
    """Seconds until the next UTC midnight (daily) or Monday 00:00 UTC (weekly)."""
    now = time.time() if now is None else now
    days = int(now // 86400)
    end = (days + 1) if position in (0, 2) else ((days + 3) // 7 + 1) * 7 - 3
    return max(1, int(end * 86400 - now))


def forced_mix(position):
    """For testing: data/force_mix holds lines `position=generator name` (for example
    `0=challenge_run_x_spiky.isg`); that painting then serves this mix every time. The level
    is chosen from the 200/16 row, so no game restart is needed (the file must already be in
    the installed patch)."""
    try:
        with open(os.path.join(DATA_DIR, "force_mix")) as f:
            for line in f:
                key, _, name = line.strip().partition("=")
                if key == str(position):
                    for scene, bricks in MIX_PAIRS:
                        if mix_name(scene, bricks) == name:
                            return (scene, 0, -1.0, 30.0, name)
    except (OSError, TypeError):
        pass
    return None


def option_for(position, which=None):
    forced = forced_mix(position)
    if forced and (which is None or which == period(position)):
        return forced
    options = rotation(position)
    # the offset keeps the four paintings of one day from showing the same level
    return options[((period(position) if which is None else which) + 5 * position) % len(options)]


def challenge_for(position, which=None):
    """(world, mode, goal, limit) of a position; `which` is the period."""
    return option_for(position, which)[:4]


def generator_for(position, which=None):
    """The mixed generator name of a position's challenge, or None for the game's own."""
    option = option_for(position, which)
    return option[4] if len(option) > 4 else None


def challenge_id(position):
    """Identifier of the challenge at a position: it changes when the day (or
    week) does, which is when the game forgets what it knew. Its remainder
    modulo 4 is the position."""
    return period(position) * 4 + position + 1000


def challenge_seed(challenge):
    """The same number for every attempt (and player) of a challenge."""
    return (challenge * 2654435761) & 0x7FFFFFFF


DATA_DIR = None  # set by server.py after loading: the folder for logs and scores
LOWER_IS_BETTER = {1, 2, 3}  # modes scored by time ("quickly"); the others by count or distance. A guess.


def scores_path():
    return os.path.join(DATA_DIR, "scores.json") if DATA_DIR else None


def load_scores():
    try:
        with open(scores_path()) as f:
            return json.load(f)
    except (OSError, ValueError, TypeError):
        return {}


def store_score(arguments):
    """200/11: the game uploads a run. Layout (4 uploads): u32 challenge id, u8
    completed flag (1 after finishing the level), f32 score (the time in seconds:
    34.15 for a 34"14 run), 3 more floats (zero when completed, progress numbers
    when not, not identified), u32 constant."""
    if len(arguments) < 25:
        return
    challenge, flag, score, b, c, d, tail = struct.unpack_from("<IB4fI", arguments, 0)
    scores = load_scores()
    entry = scores.setdefault(str(challenge), {"best": None, "runs": []})
    entry["runs"].append({"time": time.time(), "completed": bool(flag), "score": score, "floats": [b, c, d], "tail": tail})
    if flag:  # only finished runs count (an unfinished run sends flag 0 and progress numbers)
        position = (challenge - 1000) % 4
        mode = challenge_for(position, (challenge - 1000) // 4)[1]
        better = min if mode in LOWER_IS_BETTER else max
        old = entry["best"]
        entry["best"] = score if old is None else better(old, score)
        if old is None or entry["best"] != old:
            keep_ghost(challenge)
    if not scores_path():
        return
    os.makedirs(DATA_DIR, exist_ok=True)
    with open(scores_path(), "w") as f:
        json.dump(scores, f, indent=1)


def game_ghost_dir():
    """Where the game saves the ghost of every run (read from the real files, 19 Dec)."""
    home = pwd.getpwuid(os.getuid()).pw_dir
    return os.path.join(home, ".local/share/Steam/steamapps/common/Rayman Legends/gamesave/saveghost")


def ghost_file(challenge):
    return os.path.join(DATA_DIR, "ghosts", f"{int(challenge)}.ghost") if DATA_DIR else None


def fit_ghost(data, seed):
    """The game keeps a downloaded ghost only if the header u32 at struct+0x498 equals the
    challenge seed (4cc64b; the saved ghosts have 0 there and the seed one field later).
    The header is big-endian: version byte, u32 magic, two strings (u32 length + bytes),
    then u32 values; the field is the third of those. It is outside the zlib data."""
    try:
        offset = 5
        for _ in range(2):
            offset += 4 + struct.unpack_from(">I", data, offset)[0]
        offset += 4 + 4  # the value after the strings, then +0x494
        return data[:offset] + struct.pack(">I", seed) + data[offset + 4:]
    except struct.error:
        return data


def keep_ghost(challenge, started=None):
    """A new best run: copy the ghost the game just saved (the newest .ghost file) to
    data/ghosts/<challenge id>.ghost, to be offered as the challenger ghost. The game
    writes it around the time of the 200/11 upload, so wait a little."""
    started = time.time() if started is None else started

    def copy():
        time.sleep(4)
        try:
            folder = game_ghost_dir()
            files = [os.path.join(folder, n) for n in os.listdir(folder) if n.endswith(".ghost")]
            files = [f for f in files if os.path.getmtime(f) >= started - 30]
            if files:
                os.makedirs(os.path.dirname(ghost_file(challenge)), exist_ok=True)
                shutil.copyfile(max(files, key=os.path.getmtime), ghost_file(challenge))
        except OSError:
            pass
    threading.Thread(target=copy, daemon=True).start()


def game_pid():
    """The running game's process id (the Proton process, as in tools/memdump.py)."""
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


def set_row_generator(world, mode, position, name):
    """Point the game's table row (world, mode, type = position) at another generator file
    (`name`, 35 characters at most) by writing into the game's memory, or back at its own
    name when `name` is None. VERIFIED: the game's memory can be written without sudo.
    The row layout is from tools/memdump.py: records of 0xa4 bytes, key, mode, type, goal,
    limit, then the name (36 bytes). Returns True when the row was found and written."""
    pid = game_pid()
    if pid is None or not DATA_DIR:
        return False
    try:
        with open(f"/proc/{pid}/mem", "r+b", 0) as mem:
            def u32(addr):
                mem.seek(addr)
                return struct.unpack("<I", mem.read(4))[0]
            config = u32(u32(0xEE7868) + 0x1C)
            count, data = u32(config + 0x1E0), u32(config + 0x1E4)
            names_path = os.path.join(DATA_DIR, "row_names.json")
            try:
                with open(names_path) as f:
                    originals = json.load(f)
            except (OSError, ValueError):
                originals = {}
            for i in range(min(count, 200)):
                mem.seek(data + i * 0xA4)
                row = mem.read(0x38)
                key, row_mode, row_type = struct.unpack_from("<III", row, 0)
                current = row[0x14:0x38].split(b"\0")[0].decode("latin-1")
                if (key, row_mode, row_type) != (world, mode, position):
                    continue
                label = f"{key}:{row_mode}:{row_type}"
                if "_x_" not in current and originals.get(label) != current:
                    originals[label] = current  # remember the game's own name before touching it
                    with open(names_path, "w") as f:
                        json.dump(originals, f)
                wanted = name or originals.get(label, current)
                if len(wanted) > 35 or not wanted.startswith("challenge_"):
                    return False
                if wanted != current:
                    mem.seek(data + i * 0xA4 + 0x14)
                    mem.write(wanted.encode().ljust(36, b"\0"))
                return True
    except (OSError, struct.error):
        return False
    return False


def apply_generator(position, which=None):
    """Make the table row of the challenge served at a position use its mix (or its own file)."""
    world, mode = challenge_for(position, which)[:2]
    return set_row_generator(world, mode, position, generator_for(position, which))


def last_position(new=None):
    """The painting opened last (200/16), kept in a file because this module reloads."""
    path = os.path.join(DATA_DIR, "last_position") if DATA_DIR else None
    if path is None:
        return 0
    if new is not None:
        with open(path, "w") as f:
            f.write(str(new))
    try:
        with open(path) as f:
            return int(f.read()) % 4
    except (OSError, ValueError):
        return 0


def board_rows(challenge):
    """Score rows for a challenge: our player's best, if any. Row layout (bb02f0): u32 id,
    string name, 5 x 4 bytes. Field 0 is the time as a float in seconds (verified: it moves the
    marker on the Everyone chart); field 3 seems to pick the icon (guess); 1, 2 and 4 are not
    identified and stay 0."""
    best = best_score(challenge)
    if best is None:
        return []
    return [struct.pack("<I", 1001) + string(PLAYER_NAME) + struct.pack("<5f", best, 0, 0, 0, 0)]


def board(challenge):
    rows = board_rows(challenge)
    return struct.pack("<I", len(rows)) + b"".join(rows)


def best_score(challenge):
    return (load_scores().get(str(challenge)) or {}).get("best")


def packed_date():
    """Today as the game packs dates (read from its code at 7af7a0): the low 17
    bits are seconds in the day, then 5 bits day, 4 bits month, 14 bits year."""
    now = time.gmtime()
    seconds = now.tm_hour * 3600 + now.tm_min * 60 + now.tm_sec
    return seconds | (now.tm_mday << 17) | (now.tm_mon << 22) | (now.tm_year << 26)


def competition(identifier, world, mode, seconds_left, players=0, rank=0):
    """One entry of the challenge list (method 14).

    The entry's position in the list is its type: 0 Daily, 1 Weekly, 2 Daily
    Expert, 3 Weekly Expert. The game finds the level in its own table from
    (type, world, mode). Fields: identifier (a change resets the entry), players
    and rank (together a cup tier), a list, world, mode, rank, time left, a list
    of score rows, a number (not identified: the seed is not it)."""
    empty_list = struct.pack("<I", 0)
    return (struct.pack("<II", identifier, players) + empty_list
            + struct.pack("<IIII", world, mode, rank, seconds_left) + empty_list + struct.pack("<I", 0))


def web(path):
    """Answer a download from our web server: (status, body)."""
    if path.startswith("/content/challenge"):
        # The file is a ghost in the game's own format (header of 0x400 bytes starting
        # with version 0x0c, then a zlib stream; read from 506a30 and 508080, and seen
        # in the game's saved .ghost files). Without one, 4096 zero bytes are accepted
        # (an empty file left the game on "Please wait while the challenge is downloading").
        name = ghost_file(path.rsplit("/", 1)[-1]) if path.rsplit("/", 1)[-1].isdigit() else None
        if name and os.path.exists(name):
            with open(name, "rb") as f:
                return 200, fit_ghost(f.read(), challenge_seed(int(path.rsplit("/", 1)[-1])))
        return 200, bytes(4096)
    return 404, b""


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
    if (protocol, method) == (53, 9):  # UserStorage GetContentURL
        # The game wants to download a file (a challenge or ghost) keyed by the
        # row's date. Layout is a guess (one URL string); the point is to see what
        # it asks for on our web server.
        ghost = struct.unpack_from("<Q", arguments, 4)[0] if len(arguments) >= 12 else 0
        return string(f"http://onlineconfigservice.ubi.com/content/challenge/{ghost}")
    # Protocol 200 is Rayman's own "OLSStorage" service (17 methods). Layouts
    # here were read from the game's code.
    if (protocol, method) == (200, 1):  # LoadVersion
        # version, sandbox name, unknown. The game accepts only versions 91-92.
        return struct.pack("<I", 91) + string("local") + struct.pack("<I", 0)
    if (protocol, method) == (200, 10):  # the player pressed Play; the argument is the challenge id
        # Two lists and a number. Experiment: the number is the random seed of the
        # level layout, the same for every attempt of the same challenge. Without it
        # the game rolled a new layout on every attempt.
        challenge = struct.unpack("<I", arguments[:4])[0] if len(arguments) >= 4 else 0
        if challenge >= 1000:  # again, in case the row was reset since the painting was opened
            apply_generator((challenge - 1000) % 4, (challenge - 1000) // 4)
        return struct.pack("<II", 0, 0) + struct.pack("<I", 0)
    if (protocol, method) == (200, 11):  # a finished run is uploaded
        store_score(arguments)
        return struct.pack("<BBI", 0, 0, 0) + string("") + string("")
    if protocol == 200 and method in (2, 17):  # no return values, only success
        return b""
    if (protocol, method) == (200, 3):  # player card upload (cups etc.)
        return struct.pack("<4H?", 0, 0, 0, 0, False)  # four numbers and a flag
    if (protocol, method) == (200, 14):  # the challenge list
        # Test: one level per type, all combinations that exist in the game's table.
        entries = []
        for position in range(4):
            world, mode, goal, limit = challenge_for(position)
            entries.append(competition(challenge_id(position), world, mode, seconds_left(position), players=5))
        return struct.pack("<I", len(entries)) + b"".join(entries)
    if (protocol, method) == (200, 16):  # opening a painting: challenge row, number, list
        # The argument is the entry's position (0 Daily .. 3 Weekly Expert). The
        # reply is ONE row (no count in front; read from baff60 and 916990), a
        # number, and a list. The row holds the level choice: world, mode, goal, limit.
        position = struct.unpack("<I", arguments[:4])[0] if len(arguments) >= 4 else 0
        position = position % 4
        last_position(position)
        apply_generator(position)
        world, mode, goal, limit = challenge_for(position)
        best = best_score(challenge_id(position))
        row = (struct.pack("<I", challenge_id(position)) + string(PLAYER_NAME)  # same id as the list entry
                + struct.pack("<QQ", 0, 0)
               + struct.pack("<IIII", world, mode, 0, 0) + string("")
               + struct.pack("<I", challenge_seed(challenge_id(position)))  # the level seed (verified with RLCM)
               + struct.pack("<ff", goal, limit) + struct.pack("<Q", challenge_id(position)) + struct.pack("<5f", best or 0.0, 0, 0, 0, 0))
        # The number after the row is stored with the game's clock: seconds left (0 = "over").
        # The third part is the score board: a list of rows (see board_rows).
        return row + struct.pack("<I", seconds_left(position)) + board(challenge_id(position))
    # Not requested yet. Shapes are from the game's code, contents are empty.
    if protocol == 200:
        empty = {
            4: struct.pack("<I", 0),                      # list
            5: struct.pack("<I", 0),                      # list
            7: b"",
            11: struct.pack("<BBI", 0, 0, 0) + string("") + string(""),
            12: b"",
            13: b"",
            15: struct.pack("<II", 0, 0),                 # list, number
        }
        if method in empty:
            return empty[method]
    if (protocol, method) == (200, 9):  # leaderboard (the Y screen), layout read at 90c780
        # list of rows, list<u32>, list<u32>, then two u32 (the second is the number shown under
        # "Weekly Challengers"; the first is not identified) and a byte. The first argument is the
        # challenge id (0xfffffffd the first time, not a challenge).
        challenge = struct.unpack("<I", arguments[:4])[0] if len(arguments) >= 4 else 0
        if challenge >= 0xFFFFFF00:  # pressed Y in the room (verified 0xfffffffd): the painting opened last
            challenge = challenge_id(last_position())
        rows = board_rows(challenge)
        # The first number picks the unit of the times on the chart (seen: 0 = minutes and
        # seconds, 1 = "m"; 7 showed no labels). Time modes get 0, the rest 1 (a guess for counts).
        mode = challenge_for((challenge - 1000) % 4, (challenge - 1000) // 4)[1]
        unit = 0 if mode in LOWER_IS_BETTER else 1
        return (board(challenge) + struct.pack("<2I", 0, 0) + struct.pack("<2IB", unit, len(rows), 0))
    if protocol == 200 and method in (6, 8):  # one list each; empty for now
        return struct.pack("<I", 0)
    if (protocol, method) == (49, 8):  # SetActionCompleted: an empty action
        return string("") * 3 + struct.pack("<i", 0) + string("") + struct.pack("<I", 0)
    if protocol == 49 and method in (1, 2, 5, 6, 7):  # Uplay actions, rewards, news: none
        return struct.pack("<I", 0)
    if (protocol, method) == (TRACKING, 4):  # GetConfiguration: track nothing
        return struct.pack("<I", 0)
    return None
