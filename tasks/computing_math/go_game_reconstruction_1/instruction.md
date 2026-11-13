You are reconstructing a professional 19x19 Go game in Sabaki on Ubuntu.

## Your Task
Use the final board image plus the known metadata to reconstruct the game move
by move inside Sabaki, then export the reconstructed game as SGF.

## Visible Inputs
- Final board image: `/media/user/data/agenthle/computing_math/go_game_reconstruction_1/base/input/input-board-position.png`
- Sabaki AppImage: `/media/user/data/agenthle/computing_math/go_game_reconstruction_1/base/software/sabaki-v0.52.2-linux-x64.AppImage`

## Known Constraints
- Total moves: `168`
- Rules: `Chinese rules`
- Result: `White wins by resignation`
- Move 1: `B at R16`
- Move 2: `W at Q4`
- Move 3: `B at C16`
- Move 4: `W at C4`
- Move 5: `B at E17`

## What You Must Do
1. Launch Sabaki from the staged AppImage, for example:
   `"/media/user/data/agenthle/computing_math/go_game_reconstruction_1/base/software/sabaki-v0.52.2-linux-x64.AppImage" --no-sandbox`
2. Use Sabaki's GUI to enter the game move by move.
3. Do not use a Go engine or a web browser.
4. Export the SGF into `/media/user/data/agenthle/computing_math/go_game_reconstruction_1/base/output`.
5. Prefer the exact filename `reconstructed_game.sgf`.

Only files under `/media/user/data/agenthle/computing_math/go_game_reconstruction_1/base/output` count as your output.

Complete the task fully autonomously; no user will intervene.
When finished, terminate all child processes you started.
The user will evaluate your performance based on your delivered artifacts.