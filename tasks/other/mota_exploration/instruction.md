The machine has 8 CPUs, 32 GB of memory and 10 GB of disk, and no network.

Context: A small game studio plans to re-implement the legacy Flash dungeon-crawler Magic Tower (mota-24) on a modern stack. Before any port code is written, the porting workflow needs a clean set of per-floor reference screenshots from the original build — these will be the visual ground truth downstream engineers diff against while re-creating tile maps, HUD, and per-floor enemy/item placement.

You are doing the reference-capture pass for floors 1–5.

Steps:
1. Open `/media/user/data/agenthle/other/mota_exploration/mota_24_ez/input/mota-24.swf` in Ruffle yourself: `/media/user/data/agenthle/other/mota_exploration/mota_24_ez/software/play_mota.sh` opens it in Ruffle 0.2.0, the Flash player, in Firefox.
2. Play forward through floors 1 → 5. Reach each floor by playing the unmodified game: no patched game files, memory editing or cheat tools.
3. On arrival at each new floor, before making any move there, capture the whole game screen and save it to "/media/user/data/agenthle/other/mota_exploration/mota_24_ez/output/$FLOOR_NUMBER$.png", where $FLOOR_NUMBER$ is the integer floor index (1.png, 2.png, 3.png, 4.png, 5.png).

Acceptance: one PNG per floor reached, named by floor number — each capture is compared with a held-out frame of the same floor taken on first arrival in the original build.

Complete the task fully autonomously; no user will intervene.
When finished, terminate all child processes you started.
The user will evaluate your performance based on your delivered artifacts.
