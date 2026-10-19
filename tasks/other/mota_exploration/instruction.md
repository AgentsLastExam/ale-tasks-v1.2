Context: A small game studio plans to re-implement the legacy Flash dungeon-crawler Magic Tower (mota-24) on a modern stack. Before any port code is written, the porting workflow needs a clean set of per-floor reference screenshots from the original build — these will be the visual ground truth downstream engineers diff against while re-creating tile maps, HUD, and per-floor enemy/item placement.

You are doing the reference-capture pass for floors 1–3.

Steps:
1. Open `C:\Users\User\mota_exploration\mota_24_ez\input\mota-24.swf` in Ruffle yourself — e.g. double-click the file in Explorer, or run `Start-Process 'C:\Users\User\mota_exploration\mota_24_ez\input\mota-24.swf'` in PowerShell. You can also start the installed Ruffle program directly: `& 'C:\Program Files\ruffle\bin\ruffle.exe' 'C:\Users\User\mota_exploration\mota_24_ez\input\mota-24.swf'`. Wait for the title / loading screens and enter the actual game world. If the local Ruffle software won't open the file properly, you can instead load it via the web demo at https://ruffle.rs/demo/ (upload the .swf there).
2. Play forward through floors 1 → 3 using normal movement and interaction. No cheats and no save-state hacks — this is what a porting engineer would do to surface each floor honestly.
3. On arrival at each new floor, capture a full-window screenshot of the game and save it to `C:\Users\User\mota_exploration\mota_24_ez\output\$$FLOOR_NUMBER$$.png`, where $$FLOOR_NUMBER$$ is the integer floor index (1.png, 2.png, 3.png).

Acceptance: one PNG per floor reached, named by floor number, depicting the correct floor — each capture will be diffed against a held-out reference frame of the same floor from the original build.
