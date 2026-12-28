You are reconstructing a professional 19x19 Go game in Sabaki on Ubuntu.

## Your Task
Construct any legal game consistent with the eight board images and the constraints below.
You need not recover the historical order between images. Enter the moves in Sabaki and
export the reconstructed game as SGF.

## Visible Inputs
- Final board image (after move 168): `/media/user/data/agenthle/computing_math/go_game_reconstruction_1/base/input/input-board-position.png`
- Board images after moves 10, 25, 50, 75, 100, 125 and 150: `/media/user/data/agenthle/computing_math/go_game_reconstruction_1/base/input/board-after-move-010.png`,
  `board-after-move-025.png`, `board-after-move-050.png`, `board-after-move-075.png`,
  `board-after-move-100.png`, `board-after-move-125.png` and `board-after-move-150.png` in the
  same folder
- Sabaki 0.52.2 with built-in entry recording: `/media/user/data/agenthle/computing_math/go_game_reconstruction_1/base/software/sabaki-v0.52.2-linux-x64.AppImage`

## Known Constraints
- Total moves: `168`
- Rules: `Chinese rules`
- No passes
- Move 1: `B at R16`
- Move 2: `W at Q4`
- Move 3: `B at C16`
- Move 4: `W at C4`
- Move 5: `B at E17`

Historical context: White won by resignation. Result and rules labels are optional and
unscored. If included, use e.g. `RE[W+R]` and `RU[Chinese]`. The result is not inferred
from the last board, and a rules label does not establish legality.

## What You Must Do
1. Launch Sabaki using the staged launcher, for example:
   ```sh
   cd /media/user/data/agenthle/computing_math/go_game_reconstruction_1/base
   printf '(;SZ[19])' > output/blank.sgf
   software/sabaki-v0.52.2-linux-x64.AppImage "$PWD/output/blank.sgf" --no-sandbox
   ```
   Only create this blank file for a new game. Use Save As for the final file.
   If using a blank template, pass the template path before any flags.
2. Use Sabaki's GUI to enter all moves of the submitted main line. Scripted board clicks,
   corrections, re-entry and a blank or metadata-only template are fine. Loading a
   prewritten move sequence and navigating or resaving it does not count as entry.
3. Do not use a Go playing/analysis engine or a web browser. Local image extraction,
   rule simulation and constraint search are allowed.
4. Export the SGF into `/media/user/data/agenthle/computing_math/go_game_reconstruction_1/base/output`.
5. Prefer the exact filename `reconstructed_game.sgf`.

Method and board replay are checked separately. Credit requires GUI entry and export as
specified above. Sabaki automatically records which moves you entered when you save.
Keep the recorder running. Use the supplied launcher and save through the File menu or Ctrl+S.
You can resume a saved partial line, edit metadata or rename the export. Opening a populated
SGF and saving it without entering its moves earns no credit. No agent log is required.

The exported game must be legal under Chinese rules (no suicide, no repetition of a whole-board
position) and have 168 alternating placements starting with Black, no passes and the five
specified opening moves. A violation of the method or game requirements scores 0.
Each of the eight board images (after moves 10, 25, 50, 75, 100, 125,
150 and 168) that your game matches exactly after that move earns 1/8 of the score. Record moves
only, without setup stones (AB/AW/AE); only the SGF's main line (the first variation at every
branch) is scored. Save one game in one SGF file; if you leave several `.sgf` files, name the
final one `reconstructed_game.sgf`; otherwise the choice is ambiguous and scores 0.

Only files under `/media/user/data/agenthle/computing_math/go_game_reconstruction_1/base/output` count as your output.

Complete the task fully autonomously; no user will intervene.
When finished, terminate all child processes you started.
