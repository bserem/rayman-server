# Local Rayman Legends server (stage 1: listening)

This does **not** serve challenges yet. It answers the game's configuration and
login requests and records what the game sends next.

## Test run

1. Quit Rayman Legends.
2. Move the training room mod aside, to get the original Challenges back:

       cd ~/.local/share/Steam/steamapps/common/"Rayman Legends" && mv patch_PC.ipk patch_PC.ipk.off

3. In this folder:

       sudo python3 -I server.py on
       sudo python3 -I server.py run

4. Start the game, wait at the main gallery, visit the Challenges room, then quit.
5. Press Ctrl+C, then:

       sudo python3 -I server.py off

6. Restore the mod: rename `patch_PC.ipk.off` back to `patch_PC.ipk`.

The log is `data/server.log`. Values that look like passwords, tickets or e-mail
addresses are hidden, but read it before sharing it.

While the redirect is on, other Ubisoft software on this PC is affected too.
The server only accepts connections from this PC.
