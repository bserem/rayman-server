# Next tasks

Do the code reading first: each on-screen test of the challenge list costs the
user a game restart.

## 1. Identify the challenge entry fields (method 14)
- [x] Trace the record type of list `f8` field by field (see AGENTS.md).
- [ ] Partly done (consumer is 4dfd90, see AGENTS.md). Still to find where the UI reads each field: which selects Daily / Weekly / Extreme, level, mode, goal, limit,
      seed, player count.
- [x] Find where `competitionsLevels` and `competitionsModes` are indexed (see AGENTS.md).
- [x] Check what the paintings need before they show a level preview (real world and mode keys).
- [ ] Prepare one test list that answers several unknowns in a single restart.

## 2. Make one challenge playable
- [x] Send a daily challenge with a known level, mode, goal and seed (Daily works; the other three not tried).
- [x] Note which requests follow when the player jumps into the painting (16, 53/9, 15, 14, 10, 11; see AGENTS.md).
- [ ] Give 200/10, 200/15 and 200/11 real answers; learn the download file format.
- [ ] Confirm level, mode and seed in game with `rlcm.py`.

## 3. Daily and weekly rotation
- [ ] Derive each challenge from the date (same all day, new the next day).
- [ ] Set `seconds_left` to the real time until rollover.
- [ ] Pick sensible goals and limits per mode.

## 4. Scores and leaderboard
- [x] Identify the score upload request (200/11) and store scores in `data/scores.json`; the room shows the best time.
- [ ] Return them as the leaderboard, with the player's rank.

## 5. Tidy up
- [ ] A single start/stop script (redirect, mod swap, server).
- [ ] Replace the test entries in `replies.py`.
- [ ] Answer unknown requests safely and keep logging them.

## First session checklist
1. `git log --oneline` and read `AGENTS.md`.
2. `python3 -I tools/test_server.py . /tmp`
3. `python3 -I tools/exe.py dis`
4. Start on task 1. Nothing needs to be running yet.
