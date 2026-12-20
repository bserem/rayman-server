# Next tasks

Each on-screen test of a new list costs a game restart; replies to 200/16, 53/9
and the download reload live, so prefer changing those.

## Done (verified in game)
- Challenge list with real levels (type = position, world, mode), timers.
- Opening a painting, downloading the file, "Play now!", playing the level.
- Same level layout for every attempt: the seed is the last u32 of the 200/16 row.
- Score upload (200/11) stored in `data/scores.json`; the room shows the best.
- Daily/Weekly rotation from the game's own table (UTC midnight / Monday).
- Played and working: Daily (run, lums), Daily Expert (goingup, distance),
  Weekly Expert (run, lums), Weekly (run, mode 2, 300 m: finished in 32"39, shown as best score).

## 1. Try the rest
- [ ] Play other (world, mode) pairs as they
      come up in the rotation (shaolin, drc castle, spikyroad lums/time).
- [ ] Modes 3, 4, 5 are left out of `LEVELS`; try them one at a time.
- [ ] Find what the other three floats of the 200/11 upload mean, and what the
      other four trailing floats of the 200/16 row do.

## 2. Tidy up
- [x] A single start/stop script: `sudo ./play.sh` (redirect, mod aside, server, redirect off on Ctrl+C).
- [x] Format of the downloaded file: a ghost (see AGENTS.md). Served from data/ghosts, but the
      game does not show it yet (see the leaderboard task below).
- [ ] Try `onlineconfighost.txt` (the program reads it) instead of /etc/hosts.
- [ ] Answer unknown requests safely and keep logging them.
- [ ] Faster game start (see the slow start note; the user paused this).

## 3. Leaderboard (lowest priority)
- [x] Own score on the board and the Leaderboard (see AGENTS.md).
- [ ] Decode 200/15 (args 0, 59, 0, 1), the two u32 lists of 200/9, row fields 1, 2, 3, 4; the
      other tabs; other players' scores (none exist here).

## 4. Ideas for later (researched, not done)
- [ ] **Olympus Maximus (or other campaign) levels in the challenge room.** Unscored at best.
  What is known (19-20 Dec): the levels are in the `mountain` world (`world/mountain/level/mo_rl_1_flyingshield`,
  `mo_rl_2_mazecube`, `mo_rl_3_hellgate`, `mo_rl_4_darkcpursuit`, `mo_rl_5_missileairlines`; also `_am`, `_inv` and
  `pal/` variants). The room maps a world key to a folder + scene in `gameconfig.isg` (key 7c857d5d = run ->
  `world/challenge/run/challengerun/` + `challenge_run_main.isc`). In memory the entries hold hashed path ids
  (look at them with `python3 -I tools/mapscan.py` while the game runs); the hash is NOT plain CRC32 (tried the
  usual variants on known pairs). Next steps: find the game's string-id hash in its code, compute the id of the
  Olympus scene path, write it into a live map entry, try one painting. Risks: no timer, goal or score upload
  (campaign scenes lack the challenge parts), the level end may write campaign progress to the save (back it up
  first), a crash costs a slow restart.
- [ ] Mixed worlds are a dead end (see AGENTS.md): only recombining the five worlds' own bricks, none playable.
- [ ] Ghost display (see the leaderboard notes in AGENTS.md): the consumer 4cc5f0 is probably fed from leaderboard rows.
