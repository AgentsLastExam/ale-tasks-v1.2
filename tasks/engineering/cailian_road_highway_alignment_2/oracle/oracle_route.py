"""Recreate the archived route with its recorded point count and 100 m radius."""
import json
import math
from pathlib import Path
import sys

import numpy as np
import matplotlib.tri as mtri

sys.path.insert(0, '/opt/cailian-road/Road')
from freecad.road.geometry.alignment.alignment import Alignment

output = Path(sys.argv[1])
vertices, faces = [], []
for line in (output.parent.parent / 'input/declared-survey-terrain.obj').read_text().splitlines():
    pieces = line.split()
    if pieces and pieces[0] == 'v':
        vertices.append([float(v) for v in pieces[1:]])
    elif pieces and pieces[0] == 'f':
        faces.append([int(v) - 1 for v in pieces[1:]])
vertices, faces = np.array(vertices), np.array(faces)
finder = mtri.Triangulation(vertices[:, 0], vertices[:, 1], faces).get_trifinder()
start = np.array([-52093.6660, -5836.2683])
end = np.array([-50855.6202, -4142.4687])
distance = np.linalg.norm(end - start)
u = (end - start) / distance
v = np.array([-u[1], u[0]])


def route(pis):
    elements = []
    previous = pis[0]
    for i in range(1, len(pis) - 1):
        incoming = pis[i] - pis[i-1]
        outgoing = pis[i+1] - pis[i]
        incoming /= np.linalg.norm(incoming)
        outgoing /= np.linalg.norm(outgoing)
        angle = math.acos(np.clip(incoming @ outgoing, -1, 1))
        tangent = 100 * math.tan(angle / 2)
        pc = pis[i] - tangent * incoming
        pt = pis[i] + tangent * outgoing
        if (pc - previous) @ incoming < 0:
            raise ValueError('Overlapping curve tangents')
        cross = incoming[0] * outgoing[1] - incoming[1] * outgoing[0]
        center = pc + math.copysign(100, cross) * np.array([-incoming[1], incoming[0]])
        elements.append({'Type': 'Line', 'Start': previous.tolist(), 'End': pc.tolist()})
        elements.append({'Type': 'Curve', 'Start': pc.tolist(), 'End': pt.tolist(),
                         'Center': center.tolist(), 'rot': 'cw' if cross > 0 else 'ccw'})
        previous = pt
    elements.append({'Type': 'Line', 'Start': previous.tolist(), 'End': pis[-1].tolist()})
    return Alignment({'name': 'Cailian Road', 'desc': 'Raw existing ground', 'staStart': 0,
                      'CoordGeom': elements,
                      'coordinateSystem': {'system_type': 'custom', 'origin': start.tolist(),
                                           'rotation': 0, 'swap': True}})


for amplitude in np.arange(28, 40.1, 0.5):
    for offset in (-8, -7, -6, -9, -10):
        locations = np.linspace(65, distance - 65, 18)
        offsets = offset + amplitude * np.where(np.arange(18) % 2 == 0, 1, -1)
        pis = np.vstack([start, start + locations[:, None] * u + offsets[:, None] * v, end])
        try:
            model = route(pis)
        except ValueError:
            continue
        length = model.get_length()
        if not math.isclose(length, 2214.288827711146, abs_tol=1e-7):
            continue
        stations = np.linspace(0, length, math.ceil(length) + 1)
        points = np.array([model.coordinate_system.transform_from_system(model.get_point_at_station(float(s)))
                           for s in stations])
        if np.any(finder(points[:, 1], points[:, 0]) < 0):
            continue
        output.write_text(json.dumps({'name': model.name, 'desc': model.description, 'staStart': 0,
                                     'CoordGeom': [e.to_dict() for e in model.get_elements()],
                                     'coordinateSystem': model.coordinate_system.to_dict()}))
        sys.exit(0)
raise RuntimeError('Could not reproduce the archived route')
