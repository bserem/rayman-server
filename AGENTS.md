# Rayman Legends local challenge server

Goal: give the user's Rayman Legends (Steam, Proton, Linux) its online daily and
weekly challenges back, served from this PC. Ubisoft's servers are gone.

Read `TASKS.md` for what to do next.

## Working with the user

- Commit each change to git, **single-line messages**, no body or trailer.
- Do not push; there is no remote.
- You cannot use `sudo`. The user runs the server and the redirect themselves.
- Game restarts are very slow on this machine. Avoid asking for them.
- Give precise numbered steps when the user has to do something.
- The user takes screenshots with F12 and says "check". Screenshots are in
  `~/.local/share/Steam/userdata/STEAMID/760/remote/242550/screenshots/`.
  Logs are in `data/server.log` (use `grep -a`; it has some NUL bytes).
- Say plainly what is verified and what is a guess.

## Running

    sudo python3 -I server.py on     # /etc/hosts: 3 ubi.com names -> 127.0.0.1
    sudo python3 -I server.py run    # ports 80, 443, udp 21126; drops root
    sudo python3 -I server.py off    # undo
    sudo ./play.sh                   # all of it: on, run, off at Ctrl+C

The training room mod (`patch_PC.ipk` in the game folder) replaces the game's
challenge selection scene, so the online challenge room does not appear with it.
Keep it out (`patch_PC.ipk.off`). The user does not want it; a switch script for
it lives on the `training-room` branch.

## Ubisoft Connect stub

The game's `uplay_r1_loader.dll` is replaced by a stub (`tools/stubdll.py on ACCOUNT`; the
name must be the Ubisoft account name, it is the save folder under Documents/Rayman Legends).
The game then starts without Ubisoft Connect, and Steam sees it exit. `off` restores the
original (kept as `uplay_r1_loader.dll.real`); Steam "verify files" would also undo it.
Verified by the user: fast start, save loads, exit is seen by Steam. Challenges login with
the stub not yet checked. Keep the Steam launch options empty.

## Files

- `server.py`: redirect, web server, game protocol (PRUDP). Restart the server
  after changing it (connections survive, in `data/connections.json`).
- `replies.py`: every method answer. Reloaded live; no restart needed.
- `tools/test_server.py`: run before every commit:
  `python3 -I tools/test_server.py . /tmp`
- `tools/exe.py`: reads the game's program (see its docstring). Run `dis` first.
- `data/` (ignored): logs, certificate, disassembly. Logs hold the user's name
  and local addresses; never commit or share them.
- `python3 -I` is used throughout, so modules cannot import their neighbours.

## Protocol facts (all verified against the game)

1. HTTPS `signupservice.ubi.com` `LogInAndGet`: old TLS, any certificate is
   accepted. Reply `{"LogInAndGetResult":{"Token":[bytes]}}`; the game only
   Base64-encodes the bytes.
2. HTTP `GetOnlineConfig?onlineConfigID=ab441328fcce4433932d2afa979fc6ef`:
   reply gives `SandboxUrl` = our UDP port.
3. UDP: Quazal PRUDP. Access key `LhQ6EFaR`, **4-byte** checksum (sum of
   zero-padded LE words + low byte of the key sum), RC4 key `CD&ML`.
4. Messages: `u32 size, u8 protocol|0x80 (0xff + u16 if >= 127), u32 call,
   u32 method, args`. Strings are `u16 length` (with NUL) + bytes. Lists are
   `u32 count` + items.
5. After login the reply's station URL must be **empty**; non-empty means
   "redirect and log in again", and a second redirect fails (code at 581120).
6. Order seen: 16/2 LoginWithToken, 16/6 Register, 29/3 GetAccount, 49/7,
   200/1, 200/2. A second connection (account "Tracking") does 16/4, 16/6, 36/4.
   Entering Challenges: 49/*, 200/6, 200/14, 200/8, 200/3, later 200/16.
7. The game fetches the challenge list (200/14) **once per game session**.
   Seeing a changed list needs a game restart.

Reference implementation for the generic Ubisoft protocols (another game, 1-byte
checksum, no licence file): https://github.com/unixoide/5th-echelon
(`tools/rmc.txt` names protocol and method numbers).

## Protocol 200: Rayman's "OLSStorage" (17 methods)

Addresses are virtual addresses in `Rayman Legends.exe` (image base 400000).

- Senders for methods 1..17: 90a190 90a310 90a470 90a6d0 90a830 90a990 90aae0
  90ac60 90adb0 90af70 90b100 90b310 90b470 90b600 90b750 90b8f0 90ba80
- Their callers: 58d519 58d7f6 915d1d 915e94 8cb3b7 8c489e 58afa1 8ce37e 908162
  8ce049 58cdf9 58d128 91591f 58bf1e 9163d4 91696b 916f6e
- Reply reader: switch at 90bc10 (jump table 90be00, method id - 0x8001).
- Field readers: 572be0 u32, 911760 u16, 572c60 u8, 572c20 u8, 574f30 u64,
  8f5a50 string, 8f9a60 list<u32>, 900f70 list<string>, 90d910 and 90d9e0
  list<struct>.

| Method | Returns | Notes |
|---|---|---|
| 1 | u32 version, string sandbox, u32 ? | "LoadVersion"; version must be 91 or 92 (58d54b) |
| 2 | nothing | sends language and player name |
| 3 | 4 x u16, u8 | game uploads its player card (cups: gold, silver, bronze seen) |
| 4, 5 | list | not requested yet |
| 6 | list of {u32, string, u32, u32, u8} (bb01b0) | probably messages |
| 8 | list of {4 x u8, u64, u32, string, string, list<string>, list} (bb0220) | probably messages |
| 9 | 3 lists, u32, u32, u8 | not requested yet |
| 10 | list, list, u32 | shares a record type with method 14 |
| 11 | u8, u8, u32, string, string | not requested yet |
| 14 | **challenge list** (bb0410) | see below |
| 15 | list, u32 | not requested yet |
| 16 | list, u32, list | requested after a while in the room |
| 7, 12, 13, 17 | nothing | |

Rows 4-16 without a note about being requested are shapes read from code only.

### Challenge entry (method 14)

    u32 f1, u32 f2, list<u32> f3, u32 f4, u32 f5, u32 f6, u32 seconds_left,
    list<record> f8, u32 f9

- Only `seconds_left` is identified (on screen).
- Test data currently sent: 4 entries, f1 = 1..4, f2 = 0..3, f3 empty,
  f4/f5/f6 = 600/1200/1800, seconds_left = 2400, f8 empty, f9 = 0.
- Result: Daily and Weekly showed "39 minutes left"; Extreme showed
  "2 players ... challenge". Paintings stay blank. Which entry or field drives
  each painting is **not** known.
- f8 record (wire, read at bb00c0, **read from code, not yet seen on screen**):
  `u32, string, u64, u32, u32, u32, u32, f32` (looks like a score row: id, name,
  u64, four numbers, float). The game copies them into 0x38-byte rows.
- Consumer (read from code): the event handler at 4c9d90 creates the request
  (factory 58bdf0, object 0xa8 bytes). The reply callback is **4dfd90**; it
  copies the list (4de350) into an array of 0x64-byte objects (at +0x3e4 of the
  owner). Mapping wire -> object: f1 -> +0 (a change resets the entry),
  f2 -> +4, f3 -> list at +0x1c, f4/f5/f6 -> +0x30/+0x34/+0x38, f7 (seconds
  left) -> +0x3c, f8 -> rows at +0x48, f9 -> +0x5c.
- 4c8c50(f6, f2) turns (f6, f2) into a tier 0..3 using 95/50/10/1 percent of f2:
  f2 is probably the number of players and f6 the player's rank (cup tier).
- **Level lookup (read from the game's memory with tools/memdump.py; the
  on-screen result is not yet confirmed):** an entry's position in the list is
  its type (0 Daily, 1 Weekly, 2 Daily Expert, 3 Weekly Expert). f4 is a world
  key and f5 a mode number (0..6, the `competitionsModes` row). The game finds
  the level in `competitionsLevels` (44 rows of 0xa4 bytes: world key, mode,
  type, goal float, limit float, file name). World keys: run 7c857d5d, spikyroad
  66d13e77, goingup 1ce567c2, drc castle 51336c3a, shaolin feb74f1a. Not every
  (type, world, mode) exists; expert-only worlds: goingup, castle, shaolin mode 4.
  Seed source is still unknown (maybe f1).
- **Verified on screen (screenshot 20261213144637):** with real world keys and
  modes, the Daily and Daily Expert paintings (X-TREM badge) show level
  previews and "59 minutes left" (seconds_left 3600). Only two paintings were on
  that screen; the weekly pair was not looked at. Which level each picture is
  was not identified.
- **Opening a painting (verified in the log and on screen, 14:53):** the game
  sends 200/16 with one u32 (the entry's position, 0 = Daily). With empty lists
  it stayed on "Connecting to Ubisoft server". With one score row (layout from
  baff60, answered in replies.py) it showed the "Daily Challenge" room (score
  board, "Your score 0.00 m", a tape-measure frame) and then sent 200/15 with
  args u32 0, u32 59, u32 0 (meaning not known). Whether the row layout is right
  is not confirmed: the room opens, that is all.
- **A challenge is playable (verified on screen and in the log, 15:47):**
  Daily, run, lums attack: "Collect 150 Lums as quickly as possible!", the
  game started and the user finished it. What made it work, in order:
  1. 200/14 list entry: (type = position, world f4, mode f5), see above.
  2. 200/16 reply = ONE challenge row (no count), then a u32 **seconds left**
     (the game stamps it with its clock; 0 shows "The Challenge is now over"),
     then a list (we send empty). Row, from baff60/916990:
     `u32 id, string name, u64, u64, u32 world, u32 mode, u32, u32, string,
     u32, f32 goal, f32 limit, u64 ghost id, 5 x f32`. The game looks the level
     up with (world, mode, position). The u64 at the end (we send a date) is
     the **ghost id**: the game then downloads it.
  3. The game sends 53/9 (UserStorage GetContentURL) with `u32 0x80000002,
     u64 ghost id`. Reply is just `string url`; we point it at
     http://onlineconfigservice.ubi.com/content/challenge (our web server).
  4. The game GETs that URL. An empty 200 left it on "Please wait while the
     challenge is downloading" (Cancel then crashed the game). **4096 zero
     bytes were accepted** and the challenge started. The real format is not
     known; replies.py `web()` serves it.
  5. 200/15 (args 0, 59, 0, unknown) and 200/14 (again) follow; both are
     answered with empty data for now.
  Then: 200/10 when the player presses Play (arg = challenge id; we answer
  `0,0,0`), 200/11 when the level ends (score upload, see below).
- 200/11 request (score upload, 4 uploads seen, Daily lums attack):
  `u32 challenge id, u8 completed, f32 score, f32, f32, f32, u32 0x8e1c879b`.
  Verified: a 34"14 run that finished the level sent completed=1, score 34.1497
  and three zero floats. Unfinished runs sent completed=0 and nonzero floats
  (e.g. 14.92 s / 64.2 / -8.5, 7.35 s / 24.4 / -8.5, 48.5 s / 388.9 / -14.4; the
  user had 144 of 150 lums in the last one). We answer `0,0,0,"",""` and
  store runs in data/scores.json (replies.py store_score).
- **Score display (verified, 15:56):** the first of the five floats at the end of
  the 200/16 row is the player's best score; with 34.15 the room shows "Your
  score 0'34"14". The other four floats are not identified.
- The `3/0/5120` / `0/0/0` text under the painting is not the row's date.
- The program reads an optional file `onlineconfighost.txt` ("Online config host
  overload", at 5738b0). Not tried.
- **Weekly painting (verified 17:21 local, 19 Dec):** position 1, run mode 2 (300 m),
  finished in 32"39; 200/11 sent completed=1, score 32.3997, floats 0; the room
  showed "Your score 0'32"39" and 32:38:21 left (correct to Monday 00:00 UTC).
- **The download is a ghost file (read from code; display NOT working yet):** header 0x400 bytes,
  big-endian: u8 version (12), u32 magic feedbaaf, two strings (u32 length + bytes: scene
  folder, scene file), u32 (+0x88 of the name object), then u32 values at struct+0x494.. :
  +0x49c is the seed, +0x4a0/+0x4a4 floats (goal/score). A zlib stream (78 9c) follows at 0x400.
  The game saves one per run in `gamesave/saveghost/`; replies.py `keep_ghost` copies the newest
  one after a new best run to data/ghosts/<challenge id>.ghost and `web()` serves it (id sent
  as the "ghost id" u64 in the 200/16 row; 53/9 puts it in the URL). The consumer 4cc5f0 keeps
  a ghost only if version >= 12, root+0x268 and root+0x290 are non-zero and header +0x498 equals
  root+0x294 (the seed); `fit_ghost` patches +0x498. Read live with `tools/ghostcheck.py`
  (no sudo needed here): root+0x268 = challenge id, +0x290 = world key, +0x294 = seed (all as
  expected). Result 19 Dec 17:43: downloaded twice, level plays, **no ghost seen** with
  "display ghost" on. Unknown which gate still fails. Guess: 4cc5f0 is fed by the pending list at
  root+0x424 (4d9100), likely from leaderboard rows (third list of 200/16, 200/15), not by the
  challenge row's own ghost id.
- **Score board and Leaderboard (verified on screen, 19 Dec 18:47):** a score row is
  `u32 id, string name, 5 x 4 bytes`; field 0 is the time as a float (seconds, or metres/count);
  field 3 seems to pick the icon (guess); 1, 2, 4 not identified. 200/16's third part is a list of
  rows: the room shows a name tag and "Your score". 200/9 (the Y screen; arg = challenge id, or
  0xfffffffd from the room, mapped to the painting opened last) answers: list of rows, list<u32>,
  list<u32>, u32 unit (0 = 0'00"00, 1 = "m"; 7 gave no labels), u32 count shown under "Weekly
  Challengers", u8. Rank on Top 10 is the list position. Everyone is a chart on a time axis.
  replies.py `board_rows` sends only the player's best. Other tabs (Friends, Country) not looked at.
- **Mixing worlds (tried 19-20 Dec, FAILED):** `tools/ipk.py` reads and writes .ipk bundles
  (big-endian v5: index of entries at 0x30, data after the base offset; a patch bundle of stored
  files is accepted by the game as patch_PC.ipk). A challenge level = main scene (background,
  camera, special actors such as Murfy's `DRCPlayer` in challenge_castle_main_am) + one generator
  `.isg` that embeds its world's bricks (ld/graph/sound). `tools/mix.py` adds a copy of another
  world's generator under a scene's folder and `replies.set_row_generator` points the game's table
  row at it in memory (writing /proc/pid/mem works without sudo; the row's file name is 36 bytes
  at +0x14). The game also takes goal and limit from our 200/16 row, not from its table (verified).
  Results: they load, none is playable: spikyroad bricks are vertical (half the screen empty in a
  horizontal scene), castle bricks need their scene's Murfy, run bricks in the castle and spikyroad
  scenes load but could not be played. `MIX_PAIRS` is empty. New backgrounds would need new scene
  files, not recombination.
- **Rotation (replies.py LEVELS, period, seconds_left, challenge_id):** the
  game's table has, per type 0..3, many (world, mode) pairs. We rotate through
  those with modes 0, 1, 2: Daily and Daily Expert change at UTC midnight,
  Weekly and Weekly Expert on Monday 00:00 UTC; seconds left counts down to
  that. The id is `period * 4 + position + 1000`. Verified by playing before
  rotation existed: position 0 run/mode 1 (lums, 34"14) and position 2
  goingup/mode 0 (distance, 140.0 m, completed flag 1; two unfinished tries sent
  flag 0). Not yet tried: the weekly paintings and any other (world, mode).
- **The level seed (verified with RLCM, 15:xx):** it is the last u32 of the 200/16
  row (the one after the string that follows the four world/mode numbers). With
  marker E3000000 there, RLCM showed `seed 00 00 00 E3` and "ONLINE (read only)",
  and the layout was the same on two attempts. The game's own value was 0
  ("still loading") before; the 200/10 reply number, the list entry's last
  number and the download file are NOT the seed. replies.py sends
  `challenge_seed(id)`, the same for every attempt of a challenge.
- **Which levels exist (bundle index, read from Bundle_PC.ipk's first 3.7 MB):**
  the only challenge generators (`.isg`) are run, spikyroad, goingup, drc_castle
  and shaolin, plus unusable scenes `challenge_goingdown[_web]`. Campaign levels
  (Mount Olympus etc.) are not challenges and cannot be started by the server.
  `replies.LEVELS` holds every (world, mode) row of the game's table; `rotation()`
  makes the worlds take turns so two days in a row differ.
- **Testing the rotation:** `echo 1 > data/rotation_offset` moves every challenge
  on by one day (daily) or week (weekly); `rm data/rotation_offset` goes back to
  the real schedule. The id changes with it (scores are stored by id, so remove
  the file when done; an offset id can equal a real future id). Decided with the
  user: layouts stay fixed per challenge, and every row of the game's table is in
  the rotation; broken combinations get removed from `LEVELS` when found.
- Old note, now explained: the wire has **no level, mode or seed**. Those are most likely local, from the
  game's config `competitionsLevels` / `competitionsModes` (read at 4e3c5f..72),
  so f1/f2/f3 may only index into them. The config lives inside `Bundle_PC.ipk`
  (5.6 GB); no extractor exists here yet.

## Clues for the missing fields

From RLCM (https://github.com/loriswit/rlcm), the running challenge in memory
(base 400000, pointer at +ae7868): online flag +268, seed +294, mode +298
(0-5), goal +2a0 (float), limit +2a4 (float), level file name +2c8, e.g.
`challenge_shaolin_default_expert.isg`.
Levels: spikyroad, run, goingup, drc, shaolin; difficulties normal, expert.
Modes: 0 as far as you can, 1 grab them quickly, 2 get there quickly,
3 against the clock, 4 as many as you can, 5 as many as you can (time limit).

`~/Downloads/rlcm-python/rlcm.py` shows these live (needs sudo; never yet run
against the real game). It is the way to check that a challenge we send arrives
with the intended level, mode and seed.

The program also names `competitionsLevels`, `competitionsModes` and
`CompetitionFrequencyIcon_{Daily,Weekly}[_Expert]`.

## Safety

- The game uploads the player's real stats to this server. Back up the save
  before risky experiments: `python3 -I ~/Downloads/rayman-tools/rayman.py backup`
- The login request carries a userName and password. The log hides them; keep
  it that way.
