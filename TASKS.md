# Next tasks

Do the code reading first: each on-screen test of the challenge list costs the
user a game restart.

## 1. Identify the challenge entry fields (method 14)
- [x] Trace the record type of list `f8` field by field (see AGENTS.md).
- [ ] Partly done (consumer is 4dfd90, see AGENTS.md). Still to find where the UI reads each field: which selects Daily / Weekly / Extreme, level, mode, goal, limit,
      seed, player count.
- [x] Find where `competitionsLevels` and `competitionsModes` are indexed (see AGENTS.md).
- [ ] Check what the paintings need before they show a level preview.
- [ ] Prepare one test list that answers several unknowns in a single restart.

## 2. Make one challenge playable
- [ ] Send a daily challenge with a known level, mode, goal and seed.
- [ ] Note which requests follow when the player jumps into the painting
      (4, 5, 9, 10, 15 are candidates) and give them real answers.
- [ ] Confirm level, mode and seed in game with `rlcm.py`.

## 3. Daily and weekly rotation
- [ ] Derive each challenge from the date (same all day, new the next day).
- [ ] Set `seconds_left` to the real time until rollover.
- [ ] Pick sensible goals and limits per mode.

## 4. Scores and leaderboard
- [ ] Identify the score upload request and store scores in `data/`.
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
