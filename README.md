# Local Rayman Legends server (work in progress)

The game logs in and opens its Challenges room, showing Challenge of the Day,
of the Week and Extreme, served from here. They are **not playable yet**: the
level, mode, goal and seed fields of a challenge entry are still unknown.

Known about the challenge list (protocol 200, method 14): the game asks for it
once per session, and the 4th number of an entry is the time left in seconds.
The version check (method 1) accepts only 91 or 92.

Replies live in `replies.py`. The running server reloads it on every change, so
neither the server nor the game needs restarting. Open connections are also kept
if the server is restarted.

## Run it

1. Quit Rayman Legends.
2. Move the training room mod aside, to get the online Challenges room:

       cd ~/.local/share/Steam/steamapps/common/"Rayman Legends" && mv patch_PC.ipk patch_PC.ipk.off

3. In this folder (this also does step 2 and, on Ctrl+C, "off" below):

       sudo ./play.sh

   or by hand: `sudo python3 -I server.py on`, then `sudo python3 -I server.py run`.

4. Start the game and jump into the Challenges painting.

## Stop and go back to normal

1. Quit the game, then press Ctrl+C in the server window.
2. `sudo python3 -I server.py off`
3. Rename `patch_PC.ipk.off` back to `patch_PC.ipk`.

Notes for development are in `AGENTS.md`, next steps in `TASKS.md`.

The log is `data/server.log`. Values that look like passwords, tickets or e-mail
addresses are hidden, but read it before sharing it.

While the redirect is on, other Ubisoft software on this PC is affected too.
The server only accepts connections from this PC.
