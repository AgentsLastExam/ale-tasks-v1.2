"""Check a hash-verified historical build script's pre-Blender geometry."""

import hashlib
import math
from pathlib import Path
import sys
import types


EXPECTED_SHA256 = "3ba53247258f3b50c1ca608790047e51741615344530f95e641252f820f5b268"


class Vector:
    """The two-dimensional mathutils operations used by the build script."""

    def __init__(self, coordinates):
        self.x, self.y = coordinates

    @property
    def length(self):
        return math.hypot(self.x, self.y)

    def __add__(self, other):
        return Vector((self.x + other.x, self.y + other.y))

    def __mul__(self, scalar):
        return Vector((self.x * scalar, self.y * scalar))

    def __truediv__(self, scalar):
        return self * (1 / scalar)


def main():
    if len(sys.argv) != 2:
        raise SystemExit(
            "usage: python3 probe-recovered-geometry.py "
            "/path/to/private/recovered-opus-build.py"
        )
    data = Path(sys.argv[1]).read_bytes()
    if hashlib.sha256(data).hexdigest() != EXPECTED_SHA256:
        raise SystemExit("refusing to execute: recovered script SHA-256 mismatch")

    mathutils = types.ModuleType("mathutils")
    mathutils.Vector = Vector
    sys.modules["mathutils"] = mathutils
    sys.modules["bpy"] = types.ModuleType("bpy")

    source = data.decode("utf-8")
    start = source.index("    def obj(self, coll):")
    end = source.index("\ndef lerp(", start)
    source = (
        source[:start]
        + "    def obj(self, coll):\n        captured.append(self)\n        return self\n"
        + source[end:]
    )
    start = source.index("bpy.ops.wm.read_factory_settings")
    end = source.index("# ----------------------------------------------------------------------------- key dimensions", start)
    source = source[:start] + "C_HALL=C_STRUCT=C_MOD=C_FC=C_TOWER=None\n" + source[end:]
    source = source[:source.index("# ============================================================================= finalize")]

    namespace = {"captured": []}
    exec(compile(source, "recovered.py", "exec"), namespace)
    objects = namespace["captured"]
    vertices = [vertex for obj in objects for vertex in obj.v]
    faces = [face for obj in objects for face in obj.f]
    print("objects", len(objects), "vertices", len(vertices), "faces", len(faces))
    bounds = [
        (round(min(v[i] for v in vertices), 3), round(max(v[i] for v in vertices), 3))
        for i in range(3)
    ]
    print("bounds mm", bounds)
    assert (len(objects), len(vertices), len(faces)) == (16, 2780, 2074)
    assert min(vertex[2] for vertex in vertices) >= 0
    assert all(math.isfinite(value) for vertex in vertices for value in vertex)
    assert all(
        0 <= index < len(obj.v)
        for obj in objects
        for face in obj.f
        for index in face
    )
    print("PASS: historical geometry counts, finite coordinates, no below-ground points, face indices")


if __name__ == "__main__":
    main()
