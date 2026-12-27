"""Build check (smoke_test.sh): Kit starts headless offline, the asset root is the local mirror and
every mirrored file resolves through it, and the URDF importer 2.4.31 converts the task's robot.
There is no GPU at build time, so the simulator runs on the CPU here and PhysX's GPU plugins log
errors; the GPU path is exercised by the reference solution's calibration case."""

import os
import sys
import tempfile

base = sys.argv[1]
from isaaclab.app import AppLauncher  # noqa: E402

app = AppLauncher(headless=True, device="cpu").app
ok = False
try:
    import carb
    import omni.kit.app

    settings = carb.settings.get_settings()
    for key in ("default", "cloud", "nvidia"):
        value = settings.get(f"/persistent/isaac/asset_root/{key}")
        assert value == "/opt/isaac-assets", (key, value)
    from isaaclab.utils.assets import ISAAC_NUCLEUS_DIR, ISAACLAB_NUCLEUS_DIR, check_file_path

    assert ISAAC_NUCLEUS_DIR == "/opt/isaac-assets/Isaac", ISAAC_NUCLEUS_DIR
    mirrored = [
        f"{ISAAC_NUCLEUS_DIR}/Environments/Grid/default_environment.usd",
        f"{ISAAC_NUCLEUS_DIR}/Environments/Grid/Materials/Textures/Wireframe_blue.png",
        f"{ISAAC_NUCLEUS_DIR}/Materials/Textures/Skies/PolyHaven/kloofendal_43d_clear_puresky_4k.hdr",
        f"{ISAAC_NUCLEUS_DIR}/Props/UIElements/arrow_x.usd",
        f"{ISAAC_NUCLEUS_DIR}/Props/UIElements/frame_prim.usd",
        f"{ISAACLAB_NUCLEUS_DIR}/Materials/TilesMarbleSpiderWhiteBrickBondHoned/TilesMarbleSpiderWhiteBrickBondHoned.mdl",
    ]
    for path in mirrored:
        assert check_file_path(path) == 1, path
    manager = omni.kit.app.get_app().get_extension_manager()
    sys.path.insert(0, os.path.join(base, "input"))
    from assets.articulation_cfg import HUMANOID_CFG
    from isaaclab.sim.converters import UrdfConverter

    with tempfile.TemporaryDirectory() as tmp:
        converter = UrdfConverter(HUMANOID_CFG.spawn.replace(usd_dir=tmp, force_usd_conversion=True))
        assert manager.is_extension_enabled("isaacsim.asset.importer.urdf-2.4.31")
        assert os.path.getsize(converter.usd_path) > 0, converter.usd_path
        print("kit smoke: robot.urdf converted to", os.path.basename(converter.usd_path), flush=True)
    ok = True
except BaseException:
    import traceback

    traceback.print_exc()
finally:
    print("kit smoke:", "ok" if ok else "FAILED", flush=True)
    if not ok:
        os._exit(1)  # Kit's close() exits with status 0
    app.close()
