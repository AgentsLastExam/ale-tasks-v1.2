import base64
import csv
import hashlib
import io
import math
from pathlib import Path
import re
import sys
import zipfile
from xml.etree import ElementTree

import FreeCAD
import numpy as np


TERRAIN_HASH = "f5b136d233c8bb62bfbb6f1cfba44a48470a6cccf4077a7e883c9286b9f356df"
# FreeCAD shapes are in millimetres. Lines and arcs are exact; Road draws spirals as a
# BSpline through 1 m samples, which stays within micrometres of the clothoid.
EDGE_TOLERANCE_MM = 0.001
SPIRAL_EDGE_TOLERANCE_MM = 1.0
REGISTRATION_TOLERANCE_M = 0.001
JOINT_STEP_M = 1e-3
PROFILE_POINT_TOLERANCE_M = 0.01
PROFILE_POINT_SPACING_M = 0.25
TSV_XY_TOLERANCE_M = 0.05


def _workbench_module(name):
    """Whether Python would import module ``name`` from a file under FreeCAD's own workbenches:
    getHomePath()/Mod (Draft, Part, ...) or the pinned Road workbench, which load_road adds to the
    ``freecad`` namespace (every Road proxy is a ``freecad.road.*`` class). As in gcode, the
    top-level package must resolve there before the full name is resolved, so no package outside
    them is imported to answer (find_spec imports the parents of a dotted name)."""
    import importlib.util

    import freecad

    if not re.fullmatch(r"[A-Za-z_]\w*(\.[A-Za-z_]\w*)*", name):
        return False
    roots = [(Path(FreeCAD.getHomePath()) / "Mod").resolve()]
    roots += [Path(place).resolve() for place in freecad.__path__]

    def inside(spec):
        if spec is None:
            return False
        places = [spec.origin] if spec.origin else list(spec.submodule_search_locations or [])
        return bool(places) and all(
            place and any(Path(place).resolve().is_relative_to(root) for root in roots)
            for place in places
        )

    try:
        return inside(importlib.util.find_spec(name.split(".")[0])) and inside(
            importlib.util.find_spec(name)
        )
    except (ImportError, ValueError):
        return False


def foreign_object(project):
    """The first Python object in the delivered document that FreeCAD would restore through a module
    outside its own workbenches, or through the legacy form that names a callable, or None. FreeCAD
    imports the named module and reaches into it while it restores the document, so this is checked
    before the document is opened; it reads the archive and the XML only (zipfile and ElementTree),
    never restoring anything. Mirrors gcode's tests/cam/native_project.foreign_object, with the set
    of trusted module roots widened to the Road workbench."""
    legacy = re.compile(r"\(i\w+\n\w+\n")
    with zipfile.ZipFile(project) as archive:
        names = archive.namelist()
        if len(names) != len(set(names)):
            return "the archive repeats a member name"
        for member in ("Document.xml", "GuiDocument.xml"):
            if member not in names:
                continue
            data = archive.read(member)
            if b"<!DOCTYPE" in data or b"<!ENTITY" in data:
                return f"{member} declares a document type"
            for _unused, element in ElementTree.iterparse(io.BytesIO(data)):
                if element.tag != "Python":
                    continue
                attributes = element.attrib
                module = attributes.get("module")
                if module is not None:
                    if not _workbench_module(module):
                        return (
                            f"{member} restores class {attributes.get('class')!r} from module"
                            f" {module!r}, outside FreeCAD's workbenches"
                        )
                    continue
                value = attributes.get("value", "")
                if attributes.get("encoded") == "yes":
                    try:
                        value = base64.b64decode(value).decode("utf-8", "replace")
                    except ValueError:
                        return f"{member} holds an undecodable Python object"
                if legacy.match(value):
                    return f"{member} restores a Python object in the legacy callable form"
    return None


def load_road(runtime):
    sys.path.insert(0, str(Path(runtime) / "road-python"))
    sys.path.insert(0, str(Path(runtime) / "Road"))
    import freecad

    freecad.__path__.append(str(Path(runtime) / "Road/freecad"))
    from road_compat import install
    install(read_only=True)


def source_mesh(path):
    content = Path(path).read_bytes()
    if hashlib.sha256(content).hexdigest() != TERRAIN_HASH:
        raise ValueError("Fixed terrain hash mismatch")
    vertices = []
    faces = []
    for line in content.decode().splitlines():
        parts = line.split()
        if parts and parts[0] == "v":
            vertices.append([float(value) for value in parts[1:]])
        elif parts and parts[0] == "f":
            faces.append([int(value) - 1 for value in parts[1:]])
    return np.array(vertices), np.array(faces)


def model_point(model, station):
    """Traced point at a station, in the model's current system. At the route end Road either
    misses its own final station by one rounding step or, overshooting by less than 1 mm, returns
    the element's declared End; that lookup uses the last element's traced end instead."""
    elements = model.get_elements()
    end = model.station_to_internal(model.get_sta_start()) + model.get_length()
    if elements and abs(model.station_to_internal(station) - end) <= 1e-6:
        last = elements[-1]
        if abs(model.station_to_internal(last.sta_start) + last.get_length() - end) <= 1e-6:
            return model.coordinate_system.transform_to_system(last.get_point_at_distance(last.get_length()))
    return model.get_point_at_station(station)


def world_point(alignment, station):
    point = model_point(alignment.Model, station)
    return alignment.Model.coordinate_system.transform_from_system(point)[::-1]


def independent_ground(vertices, faces, queries):
    triangles = vertices[faces]
    first = triangles[:, 1, :2] - triangles[:, 0, :2]
    second = triangles[:, 2, :2] - triangles[:, 0, :2]
    determinant = first[:, 0] * second[:, 1] - first[:, 1] * second[:, 0]
    elevations = []
    for query in queries:
        relative = np.array(query) - triangles[:, 0, :2]
        weight_first = (relative[:, 0] * second[:, 1] - relative[:, 1] * second[:, 0]) / determinant
        weight_second = (first[:, 0] * relative[:, 1] - first[:, 1] * relative[:, 0]) / determinant
        selected = np.flatnonzero((weight_first >= -1e-9) & (weight_second >= -1e-9) & (weight_first + weight_second <= 1 + 1e-9))
        if not len(selected):
            raise ValueError("Route leaves fixed terrain domain")
        index = selected[0]
        heights = triangles[index, :, 2]
        elevations.append(float(heights[0] + weight_first[index] * (heights[1] - heights[0]) + weight_second[index] * (heights[2] - heights[0])))
    return elevations


def terrain_integrity(terrain, vertices, faces):
    saved = np.array([terrain.Points[str(index)] for index in range(len(vertices))]) / 1000
    saved_faces = np.array([[int(value) for value in face] for face in terrain.Faces["Visible"]])
    if not np.array_equal(saved_faces, faces) or np.max(np.abs(saved - vertices)) > 1e-10:
        raise ValueError("Saved native terrain differs from fixed source")
    if terrain.Mesh.CountFacets != len(faces) or terrain.Operations or terrain.Clusters:
        raise ValueError("Unexpected native terrain topology/operations")
    origin = terrain.Geolocation.Base.sub(terrain.Placement.Base)
    maximum = 0.0
    for facet, indices in zip(terrain.Mesh.Facets, faces):
        for actual, expected in zip(facet.Points, vertices[indices]):
            recovered = [(actual[0] + origin.x) / 1000, (actual[1] + origin.y) / 1000, actual[2] / 1000]
            maximum = max(maximum, math.dist(recovered, expected))
    if maximum > 0.001:
        raise ValueError(f"Native mesh placement or precision differs: {maximum}")
    return maximum


def placed_edge_error(alignment, terrain, elements):
    """Compare placed edges in the same frame as the hash-checked mesh facets."""
    edges = alignment.Shape.Edges
    if not elements or len(edges) != len(elements):
        raise ValueError("Native shape/model element mismatch")
    alignment_parent = alignment.getGlobalPlacement().multiply(alignment.Placement.inverse())
    terrain_parent = terrain.getGlobalPlacement().multiply(terrain.Placement.inverse())
    to_mesh_frame = terrain_parent.inverse().multiply(alignment_parent)
    origin = terrain.Geolocation.Base.sub(terrain.Placement.Base)
    maximum = 0.0
    for edge, element in zip(edges, elements):
        if abs(edge.Length / 1000 - element.get_length()) > 1e-6:
            raise ValueError("Native edge/model length mismatch")
        if element.get_type() == "Curve" and (not hasattr(edge.Curve, "Radius") or abs(edge.Curve.Radius / 1000 - element.radius) > 1e-7):
            raise ValueError("Native edge is not the declared circular arc")
        tolerance = SPIRAL_EDGE_TOLERANCE_MM if element.get_type() == "Spiral" else EDGE_TOLERANCE_MM
        for fraction in (0, 0.5, 1):
            point = edge.valueAt(edge.FirstParameter + fraction * (edge.LastParameter - edge.FirstParameter))
            survey = element.get_point_at_distance(element.get_length() * fraction)
            local = alignment.Model.coordinate_system.transform_to_system(survey)
            expected = alignment.Placement.multVec(FreeCAD.Vector(*local).multiply(1000))
            if not point.distanceToPoint(expected) <= tolerance:
                raise ValueError("Native edge placement/model mismatch")
            placed = to_mesh_frame.multVec(point)
            recovered = ((placed.y + origin.y) / 1000, (placed.x + origin.x) / 1000)
            error = math.dist(recovered, survey)
            if not math.isfinite(error):
                raise ValueError("Invalid native edge coordinates")
            maximum = max(maximum, error)
    return maximum


def check_registration(receipt, error):
    receipt["native_checks"]["registration_max_xy_error_m"] = error
    if error > REGISTRATION_TOLERANCE_M:
        receipt["native_road_verified"] = False
        receipt["error"] = f"Placed alignment is not registered with the terrain: {error:.9g} m"
    return receipt


def road_type(obj):
    return getattr(getattr(obj, "Proxy", None), "Type", None)


def surface_profile(objects, alignment, terrain):
    profiles = alignment.Model.get_profiles().surface_profiles
    frames = [obj for obj in objects if road_type(obj) == "Road::ProfileFrame"]
    if len(profiles) != 1 or len(frames) != 1:
        raise ValueError("Need exactly one native ProfileFrame and one surface profile")
    frame = frames[0]
    group = frame.getParentGroup()
    if (road_type(group) != "Road::Profiles" or group.getParentGroup() != alignment
            or list(frame.Terrains) != [terrain] or not frame.Shape.Edges):
        raise ValueError("Need a nonempty ProfileFrame linked to the supplied terrain in the alignment's Profiles group")
    return profiles[0]


def profile_spacing(points, length):
    if len(points) < 2 or not all(math.isfinite(value) for point in points for value in point):
        raise ValueError("Need finite ground profile points")
    if abs(points[0][0]) > 1e-6 or abs(points[-1][0] - length) > 1e-6:
        raise ValueError("Profile must include station 0 and the traced alignment end")
    intervals = [following[0] - previous[0] for previous, following in zip(points, points[1:])]
    if min(intervals) <= 0:
        raise ValueError("Profile points must have increasing stations")
    spacing = max(intervals)
    if spacing > PROFILE_POINT_SPACING_M + 1e-6:
        raise ValueError(f"Profile points are more than 0.25 m apart: {spacing}")
    return spacing


def joint_continuity(model):
    """Gaps, heading changes and stationing gaps between consecutive elements, all measured on
    the traced geometry (get_point_at_distance), never on declared Start/End attributes."""
    elements = model.get_elements()
    max_gap = max_turn = max_station_gap = 0.0
    for element in elements:
        if not element.get_length() > 1e-9:
            raise ValueError("Zero-length alignment element")
    first_station = model.station_to_internal(elements[0].sta_start)
    max_station_gap = abs(first_station - model.station_to_internal(model.get_sta_start()))
    for previous, following in zip(elements, elements[1:]):
        length_previous, length_following = previous.get_length(), following.get_length()
        step_previous = min(JOINT_STEP_M, length_previous / 2)
        step_following = min(JOINT_STEP_M, length_following / 2)
        end = np.array(previous.get_point_at_distance(length_previous))
        before_end = np.array(previous.get_point_at_distance(length_previous - step_previous))
        start = np.array(following.get_point_at_distance(0))
        after_start = np.array(following.get_point_at_distance(step_following))
        max_gap = max(max_gap, float(np.linalg.norm(end - start)))
        incoming = (end - before_end) / np.linalg.norm(end - before_end)
        outgoing = (after_start - start) / np.linalg.norm(after_start - start)
        turn = math.degrees(math.atan2(abs(incoming[0] * outgoing[1] - incoming[1] * outgoing[0]), float(incoming @ outgoing)))
        max_turn = max(max_turn, turn)
        expected_station = model.station_to_internal(previous.sta_start) + length_previous
        max_station_gap = max(max_station_gap, abs(model.station_to_internal(following.sta_start) - expected_station))
    return {"max_joint_gap_m": max_gap, "max_joint_turn_deg": max_turn, "max_station_gap_m": max_station_gap}


def checked_table(path, alignment, length, vertices, faces):
    with Path(path).open(encoding="utf-8-sig") as stream:
        reader = csv.DictReader(stream, delimiter="\t")
        headers = reader.fieldnames
        rows = list(reader)
    if headers != ["Station", "X", "Y", "Z"]:
        raise ValueError("Expected TSV columns Station, X, Y, Z in that order")
    if not all(math.isfinite(float(value)) for row in rows for value in row.values()):
        raise ValueError("TSV contains nonfinite values")
    stations = [float(row["Station"]) for row in rows]
    expected_stations = list(np.arange(0, length, 20)) + [length]
    if len(stations) != len(expected_stations) or any(abs(actual - expected) > 0.5 for actual, expected in zip(stations, expected_stations)):
        raise ValueError("TSV does not cover the saved route at 20 m stations including its end")
    queries = [world_point(alignment, min(length, max(0, station))) for station in stations]
    xy_error = max(math.dist(point, (float(row["Y"]), float(row["X"]))) for point, row in zip(queries, rows))
    if xy_error > TSV_XY_TOLERANCE_M:
        raise ValueError("TSV XY does not belong to saved native alignment")
    return headers, rows, xy_error, independent_ground(vertices, faces, queries)


def check_native_export(path, alignment, length, vertices, faces):
    from road_compat import export_metrics

    export_metrics(alignment, path)
    _, rows, xy_error, heights = checked_table(path, alignment, length, vertices, faces)
    return {"native_export_rows": len(rows), "native_export_max_xy_error_m": xy_error,
            "native_export_max_z_error_m": max(abs(float(row["Z"]) - ground) for row, ground in zip(rows, heights))}


def verify(request):
    vertices, faces = source_mesh(request["terrain"])
    source_document = FreeCAD.openDocument(str(Path(request["terrain"]).with_suffix(".FCStd")))
    source_terrains = [obj for obj in source_document.Objects if road_type(obj) == "Road::Terrain"]
    if len(source_terrains) != 1 or any(road_type(obj) in {"Road::Alignment", "Road::ProfileFrame"} for obj in source_document.Objects):
        raise ValueError("Native source input must contain only the fixed terrain, without route answers")
    terrain_integrity(source_terrains[0], vertices, faces)
    FreeCAD.closeDocument(source_document.Name)
    # Reject a delivered document whose Python-object restore would reach outside FreeCAD's
    # workbenches before it is opened, so restoring it runs no delivered code (gcode's foreign_object).
    foreign = foreign_object(request["alignment"])
    if foreign:
        raise ValueError(
            f"Delivered alignment holds an object FreeCAD would not restore safely: {foreign}"
        )
    document = FreeCAD.openDocument(request["alignment"])
    alignments = [obj for obj in document.Objects if road_type(obj) == "Road::Alignment"]
    terrains = [obj for obj in document.Objects if road_type(obj) == "Road::Terrain"]
    if len(alignments) != 1 or len(terrains) != 1:
        raise ValueError("Need one native Road alignment and its fixed source terrain")
    alignment, terrain = alignments[0], terrains[0]
    mesh_error = terrain_integrity(terrain, vertices, faces)
    elements = alignment.Model.get_elements()
    registration_error = placed_edge_error(alignment, terrain, elements)
    continuity = joint_continuity(alignment.Model)
    profile = surface_profile(document.Objects, alignment, terrain)
    # Length is the traced route's, and stations are distances along it from 0: a declared
    # length or a station equation could otherwise stretch a route past the length gates.
    length = sum(element.get_length() for element in elements)
    if abs(alignment.Model.get_length() - length) > 1e-6 or abs(alignment.Shape.Length / 1000 - length) > 1e-6:
        raise ValueError("Declared alignment length differs from the traced route")
    if abs(alignment.Model.get_sta_start()) > 1e-6:
        raise ValueError("Stationing must start at 0")
    if any(abs(alignment.Model.station_to_internal(station) - station) > 1e-6 for station in np.linspace(0, length, 101)):
        raise ValueError("Station equations are not allowed: stations must equal distance along the alignment")
    # Start and end gates use the traced route (first element at distance 0, last element at its
    # length; stationing is checked contiguous from 0), not the declared Start/End attributes.
    start = elements[0].get_point_at_distance(0)
    end = elements[-1].get_point_at_distance(elements[-1].get_length())
    headers, rows, xy_error, reference_heights = checked_table(request["tsv"], alignment, length, vertices, faces)
    # The route lies on the surface at every 0.25 m (raises otherwise).
    surface_stations = np.linspace(0, length, math.ceil(length / PROFILE_POINT_SPACING_M) + 1)
    joint_points = [element.get_point_at_distance(distance)[::-1] for element in elements
                    for distance in (0, element.get_length())]
    independent_ground(vertices, faces, joint_points + [world_point(alignment, float(station)) for station in surface_stations])
    # Every stored profile point is a ground height at its station, at most 0.25 m apart,
    # covering the route; the profile is no longer judged by interpolating between its points.
    points = [(float(entry["pvi"]["station"]), float(entry["pvi"]["elevation"])) for entry in profile.data]
    spacing = profile_spacing(points, length)
    point_stations = [station for station, _ in points]
    point_ground = independent_ground(vertices, faces, [world_point(alignment, min(length, max(0.0, station))) for station in point_stations])
    point_error = max(abs(elevation - ground) for (_, elevation), ground in zip(points, point_ground))
    if point_error > PROFILE_POINT_TOLERANCE_M:
        raise ValueError(f"Profile points differ from fixed source terrain: {point_error}")
    curves = [element.to_dict() for element in elements if element.get_type() == "Curve"]
    spirals = [element.to_dict() for element in elements if element.get_type() == "Spiral"]
    checks = {"fresh_process_reopen": True, "shape_edges": len(elements),
              "mesh_vertices": terrain.Mesh.CountPoints, "mesh_faces": terrain.Mesh.CountFacets,
              "mesh_max_vertex_error_m": mesh_error, "tsv_max_xy_error_m": xy_error,
              "profile_points": len(points),
              "profile_point_max_z_error_m": point_error, "profile_point_max_spacing_m": spacing,
              "surface_samples": len(surface_stations) + len(joint_points),
              "native_shape_length_m": alignment.Shape.Length / 1000}
    checks.update(check_native_export(Path(request["receipt"]).with_suffix(".tsv"), alignment, length, vertices, faces))
    receipt = {"native_road_verified": True, "terrain_sha256": TERRAIN_HASH,
            "alignment_info": {"start_x": start[0], "start_y": start[1], "end_x": end[0], "end_y": end[1],
                               "length": length, "n_curves": len(curves), "curves": curves,
                               "spirals": spirals, **continuity},
            "profile_info": {"count": 1}, "tsv_exists": True, "tsv_headers": headers,
            "tsv_row_count": len(rows), "surface_elevations": reference_heights,
            "tsv_rows": rows, "native_checks": checks}
    return check_registration(receipt, registration_error)


def run(request):
    load_road(request["runtime"])
    return verify(request)
