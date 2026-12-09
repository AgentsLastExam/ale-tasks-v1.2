# Build smoke test, run by freecadcmd: FreeCAD 1.1.3's console with the CAM workbench modules and
# the bundled OpenCAMLib and scientific packages. freecadcmd reports an exception in a script
# file with exit status 0, so failures exit explicitly.
import traceback

try:
    import importlib.metadata as metadata

    import FreeCAD
    import matplotlib  # noqa: F401
    import numpy
    import opencamlib
    import scipy  # noqa: F401
    import shapely  # noqa: F401

    assert FreeCAD.Version()[:3] == ["1", "1", "3"], FreeCAD.Version()
    import Path.Op.Surface
    import Path.Post.Processor  # noqa: F401

    assert Path.Op.Surface.ocl is opencamlib
    print("freecad ok", FreeCAD.Version()[:3], metadata.version("opencamlib"), numpy.__version__)
except Exception:
    traceback.print_exc()
    raise SystemExit(1)
