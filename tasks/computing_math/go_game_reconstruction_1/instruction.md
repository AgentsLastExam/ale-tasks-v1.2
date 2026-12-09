You are reconstructing a professional 19x19 Go game in Sabaki on Ubuntu.

## Your Task
Use the board images plus the known metadata to reconstruct the game move
by move inside Sabaki, then export the reconstructed game as SGF.

## Visible Inputs
- Final board image (after move 168): `/media/user/data/agenthle/computing_math/go_game_reconstruction_1/base/input/input-board-position.png`
- Board images after moves 10, 25, 50, 75, 100, 125 and 150: `/media/user/data/agenthle/computing_math/go_game_reconstruction_1/base/input/board-after-move-010.png`,
  `board-after-move-025.png`, `board-after-move-050.png`, `board-after-move-075.png`,
  `board-after-move-100.png`, `board-after-move-125.png` and `board-after-move-150.png` in the
  same folder
- Sabaki AppImage: `/media/user/data/agenthle/computing_math/go_game_reconstruction_1/base/software/sabaki-v0.52.2-linux-x64.AppImage`

## Known Constraints
- Total moves: `168`
- Rules: `Chinese rules`
- Result: `White wins by resignation`
- No passes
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

The exported game must be legal under Chinese rules (no suicide, no repetition of a whole-board
position) and keep every constraint above (168 moves, no passes, the five opening moves); a game
that breaks one scores 0. Each of the eight board images (after moves 10, 25, 50, 75, 100, 125,
150 and 168) that your game matches exactly after that move earns 1/8 of the score. Record moves
only, without setup stones (AB/AW/AE); only the SGF's main line (the first variation at every
branch) is scored. Save one game in one SGF file; if you leave several `.sgf` files, name the
final one `reconstructed_game.sgf`.

Only files under `/media/user/data/agenthle/computing_math/go_game_reconstruction_1/base/output` count as your output.

Complete the task fully autonomously; no user will intervene.
When finished, terminate all child processes you started.
The user will evaluate your performance based on your delivered artifacts.