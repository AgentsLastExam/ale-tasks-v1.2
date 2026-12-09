"""Regenerate assets/reference.npz from the reference scene (not run during verification).

Run in the verifier image as root with the reference solution's output/ at its absolute path:

    python make_reference.py assets/reference.npz [DIR]

It runs the verifier's own probe on that scene and keeps, at the reference framing, the label
image (props 1-3, table 4) and each prop's shadow offset and strength (scoring.shadow_lobes).
The reference scene renders the props where reference_render.png shows them (centroids within
a pixel), so its labels mark the props' pixels in reference_render.png. DIR, if given, receives
the probe's renders for inspection.
"""

import shutil
import sys
import tempfile
from pathlib import Path

import numpy as np

import scoring
import verify

target = Path(sys.argv[1])
keep = Path(sys.argv[2]) if len(sys.argv) > 2 else None
verify.restore_layout()
with tempfile.TemporaryDirectory() as directory:
    root = Path(directory)
    root.chmod(0o755)
    blender = verify.Blender(root)
    vertices, triangles, _ = scoring.read_obj(verify.INPUT / "meshes" / "table.obj")
    points = root / "table_points.npy"
    np.save(points, scoring.sample_surface(vertices, triangles, 20000, seed=11))
    points.chmod(0o644)
    status, files, failure = blender.run("measure", ["--table-points", str(points)])
    if failure or not status.get("appearance_done"):
        raise SystemExit(f"probe failed: {failure}")
    main, _ = scoring.load_rgb(files["main.png"])
    noprops, _ = scoring.load_rgb(files["noprops.png"])
    labels = verify.crop(scoring.decode_mask(files["mask.png"]))
    shadows = scoring.shadow_lobes(verify.crop(main), verify.crop(noprops, half=True), labels)
    arrays = {"labels": labels}
    for name in verify.PROPS:
        offset, peak = shadows[name]
        arrays[f"{name}_shadow"] = offset
        arrays[f"{name}_peak"] = np.array(peak)
        print(name, "shadow offset", offset.round(1), "angle", round(float(np.degrees(np.arctan2(offset[1], offset[0]))), 1),
              "peak", round(peak, 3), "pixels", int((labels == verify.PROPS.index(name) + 1).sum()))
    np.savez_compressed(target, **arrays)
    if keep:
        keep.mkdir(parents=True, exist_ok=True)
        for name in ("main.png", "noprops.png", "mask.png", "status.json", "stage.txt"):
            (keep / name).write_bytes(files[name])
        shutil.copy(next(root.glob("measure-*/blender.log")), keep / "blender.log")
print("written", target)
