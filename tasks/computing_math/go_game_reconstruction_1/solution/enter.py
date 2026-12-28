"""Enter the reference through the default 564 x 629 Sabaki window."""

import os
import signal
import subprocess
import sys
import time
from pathlib import Path

from sgfmill import sgf

base = Path("/media/user/data/agenthle/computing_math/go_game_reconstruction_1/base")
output = base / "output/reconstructed_game.sgf"
output.write_text("(;SZ[19])")
app = base / "software/sabaki-v0.52.2-linux-x64.AppImage"
game = sgf.Sgf_game.from_bytes(Path(sys.argv[1]).read_bytes().removeprefix(b"\xef\xbb\xbf"))
os.environ.setdefault("DISPLAY", ":1")
process = subprocess.Popen(
    [app, output, "--no-sandbox"], start_new_session=True,
    stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
)
try:
    for _ in range(90):
        found = subprocess.run(
            ["xdotool", "search", "--onlyvisible", "--name", "reconstructed_game.sgf"],
            capture_output=True,
            text=True,
            check=False,
        )
        if found.stdout.strip():
            window = found.stdout.splitlines()[0]
            break
        time.sleep(1)
    else:
        raise RuntimeError("Sabaki did not open the blank template")
    time.sleep(1)
    clicks = ["xdotool", "windowactivate", "--sync", window]
    for node in game.get_main_sequence():
        color, point = node.get_move()
        if color:
            row, col = point
            clicks.extend(
                [
                    "mousemove",
                    "--window",
                    window,
                    str(30 + 28 * col),
                    str(55 + 28 * (18 - row)),
                    "click",
                    "1",
                ]
            )
    subprocess.run([*clicks, "sleep", "0.5", "key", "ctrl+s", "sleep", "1"], check=True)
    saved = sgf.Sgf_game.from_bytes(output.read_bytes())
    assert [n.get_move() for n in saved.get_main_sequence() if n.get_move()[0]] == [
        n.get_move() for n in game.get_main_sequence() if n.get_move()[0]
    ]
finally:
    process.terminate()
    try:
        process.wait(timeout=10)
    except subprocess.TimeoutExpired:
        # A GUI close dialog can keep Electron and its helpers alive.
        os.killpg(process.pid, signal.SIGKILL)
        process.wait(timeout=5)
