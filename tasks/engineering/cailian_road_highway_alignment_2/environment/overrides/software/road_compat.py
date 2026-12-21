import csv
import hashlib
import math
import sys
from typing import Dict, List, Tuple

import FreeCAD
import MeshPart
import numpy as np

from terrain_sampling import NativeTerrainSampler


def refresh_profile(frame):
    from freecad.road.geometry.profile.profile import Profile

    alignment = frame.getParentGroup().getParentGroup()
    model = alignment.Model
    fingerprint = hashlib.sha256(repr((
        [element.to_dict() for element in model.get_elements()],
        model.coordinate_system.to_dict(),
        [(terrain.Name, terrain.Points, terrain.Faces) for terrain in frame.Terrains],
    )).encode()).hexdigest()
    if getattr(frame.Proxy, "_cailian_signature", None) == fingerprint:
        return
    alignment.Proxy.execute(alignment)
    length = model.get_length()
    start = model.get_sta_start()
    end = start + length
    stations = set(np.arange(start, end, 0.25).tolist() + [end])
    stations.update(np.arange(start, end, 20).tolist())
    for terrain in frame.Terrains:
        if terrain.Operations:
            raise ValueError("Use the supplied unchanged source terrain")
        for edge in alignment.Shape.Edges:
            parameters = [edge.FirstParameter, edge.LastParameter] + MeshPart.findSectionParameters(edge, terrain.Mesh, FreeCAD.Vector(0, 0, 1))
            for parameter in parameters:
                if edge.FirstParameter <= parameter <= edge.LastParameter:
                    point = alignment.Placement.inverse().multVec(edge.valueAt(parameter)).multiply(0.001)
                    station, offset = model.get_station_offset((point.x, point.y), input_system="current")
                    if station is not None and start <= station <= end and abs(offset) < 1e-5:
                        stations.add(station)
    ordered = sorted(stations)
    ordered = [station for index, station in enumerate(ordered) if index == 0 or station - ordered[index - 1] > 1e-8]
    ordered[-1] = end  # keep the exact end station when a crossing lies within 1e-8 m of it
    profiles = []
    for terrain in frame.Terrains:
        sampler = NativeTerrainSampler(terrain)
        data = []
        for station in ordered:
            coordinates = model.coordinate_system.transform_from_system(model.get_point_at_station(station))
            height = sampler.elevation(coordinates[1], coordinates[0])
            data.append({"pvi": {"station": station, "elevation": height}})
        profiles.append(Profile(terrain.Label, "Raw existing ground from native Points/Faces", data))
    frame.Proxy._cailian_signature = fingerprint
    model.profiles.surface_profiles = profiles
    alignment.Model = model


# Road 1ee9e10's Alignment._create_curve_geometry (used by Alignment.from_pis and the PI editor),
# copied with three fixes marked "cailian": the tangent length of a curve side without a spiral
# was R / tan(delta/2) instead of R * tan(delta/2), the exit spiral's PI used the entry spiral's
# long tangent (a NameError without an entry spiral), and a PI without deflection divided by zero.
def _create_curve_geometry(
    pt_start: Tuple[float, float],
    pt_pi: Tuple[float, float],
    pt_end: Tuple[float, float],
    radius: float,
    spiral_in_length: float,
    spiral_out_length: float,
) -> List[Dict]:
    """
    Create Spiral + Curve + Spiral geometry.
    Handles cases where spirals can be zero (simple curve) or only one spiral exists.

    Args:
        pt_start: Starting point of the segment
        pt_pi: Point of Intersection
        pt_end: End point of the segment (next PI or alignment end)
        radius: Curve radius
        spiral_in_length: Entry spiral length (can be 0 or None)
        spiral_out_length: Exit spiral length (can be 0 or None)
        is_first_segment: True if this is the first segment in alignment

    Returns:
        List of geometry element dictionaries
    """
    from scipy.special import fresnel

    elements = []

    # Calculate incoming direction (from start to PI)
    dir_in = math.atan2(pt_pi[1] - pt_start[1], pt_pi[0] - pt_start[0])

    # Calculate outgoing direction (from PI to end)
    dir_out = math.atan2(pt_end[1] - pt_pi[1], pt_end[0] - pt_pi[0])

    # Calculate deflection angle
    delta = dir_out - dir_in

    # Normalize delta to [-π, π]
    while delta > math.pi:
        delta -= 2 * math.pi
    while delta < -math.pi:
        delta += 2 * math.pi

    # Determine rotation direction
    if delta > 0:
        rotation = 'cw'
    else:
        rotation = 'ccw'

    # Use absolute value of delta for calculations
    delta_abs = abs(delta)
    if delta_abs < 1e-9:  # cailian: Road divided by tan(0) here
        raise ValueError("PI without deflection: remove it or give it no radius")

    # Normalize spiral lengths (treat None or negative as zero)
    spiral_in_length = max(0.0, spiral_in_length or 0.0)
    spiral_out_length = max(0.0, spiral_out_length or 0.0)

    # Calculate spiral angles
    theta_in = spiral_in_length / (2 * radius) if spiral_in_length > 0 else 0.0
    theta_out = spiral_out_length / (2 * radius) if spiral_out_length > 0 else 0.0

    # Calculate entry spiral parameters
    if spiral_in_length > 0:
        A_in = math.sqrt(spiral_in_length * radius * math.pi)
        t_in = spiral_in_length / A_in
        S_in, C_in = fresnel(t_in)
        x_in = A_in * C_in
        y_in = A_in * S_in
        cx_in = x_in - radius * math.sin(theta_in)
        cy_in = y_in + radius * math.cos(theta_in)
        tangent_in = cy_in * math.tan(delta_abs / 2) + cx_in
        long_in = x_in - y_in / math.tan(theta_in)

    else:
        x_in = 0.0
        y_in = 0.0
        cy_in = radius
        tangent_in = radius * math.tan(delta_abs / 2)  # cailian: textbook T = R tan(delta/2)

    # Calculate exit spiral parameters
    if spiral_out_length > 0:
        A_out = math.sqrt(spiral_out_length * radius * math.pi)
        t_out = spiral_out_length / A_out
        S_out, C_out = fresnel(t_out)
        x_out = A_out * C_out
        y_out = A_out * S_out
        cy_out = y_out + radius * math.cos(theta_out)
        long_out = x_out - y_out / math.tan(theta_out)

    else:
        x_out = 0.0
        y_out = 0.0
        cy_out = radius

    if cy_out != cy_in:
        tangent_in += (cy_out - cy_in) / math.sin(delta_abs)

    # Remaining curve angle
    delta_curve = delta_abs - theta_in - theta_out
    if delta_curve < 0:
        raise ValueError(
            f"Spiral lengths too long: total spiral angle ({theta_in + theta_out:.4f}) "
            f"exceeds deflection angle ({delta_abs:.4f})"
        )

    # TS (Tangent to Spiral) or TC (Tangent to Curve) point
    ts_x = pt_pi[0] - tangent_in * math.cos(dir_in)
    ts_y = pt_pi[1] - tangent_in * math.sin(dir_in)

    sign = 1 if rotation == 'cw' else -1
    cos_in = math.cos(dir_in)
    sin_in = math.sin(dir_in)

    # SC (Spiral to Curve) or same as TS if no entry spiral
    if spiral_in_length > 0:
        sc_x = ts_x + x_in * cos_in - sign * y_in * sin_in
        sc_y = ts_y + x_in * sin_in + sign * y_in * cos_in
        dir_sc = dir_in + sign * theta_in
    else:
        sc_x = ts_x
        sc_y = ts_y
        dir_sc = dir_in

    # Curve center
    center_angle = dir_sc + math.pi / 2 if rotation == 'cw' else dir_sc - math.pi / 2
    center_x = sc_x + radius * math.cos(center_angle)
    center_y = sc_y + radius * math.sin(center_angle)

    # CS (Curve to Spiral) or CT (Curve to Tangent) point
    dir_cs = dir_out - sign * theta_out
    cs_angle = center_angle + delta_curve if rotation == 'cw' else center_angle - delta_curve
    cs_x = center_x + radius * math.cos(cs_angle - math.pi)
    cs_y = center_y + radius * math.sin(cs_angle - math.pi)

    # ST (Spiral to Tangent) or same as CS if no exit spiral
    if spiral_out_length > 0:
        cos_out = math.cos(dir_out)
        sin_out = math.sin(dir_out)
        st_x = cs_x + x_out * cos_out + sign * y_out * sin_out
        st_y = cs_y + x_out * sin_out - sign * y_out * cos_out
    else:
        st_x = cs_x
        st_y = cs_y

    # Entry spiral (only if length > 0)
    if spiral_in_length > 0:
        # Entry spiral PI is at the tangent intersection
        pi_in_x = ts_x + long_in * math.cos(dir_in)
        pi_in_y = ts_y + long_in * math.sin(dir_in)

        elements.append({
            'Type': 'Spiral',
            'Start': (ts_x, ts_y),
            'End': (sc_x, sc_y),
            'PI': (pi_in_x, pi_in_y),
            'length': spiral_in_length,
            'radiusStart': float('inf'),
            'radiusEnd': radius,
            'rot': rotation
        })

    # Circular curve (always present)
    elements.append({
        'Type': 'Curve',
        'Start': (sc_x, sc_y),
        'End': (cs_x, cs_y),
        'Center': (center_x, center_y),
        'PI': pt_pi,
        'rot': rotation
    })

    # Exit spiral (only if length > 0)
    if spiral_out_length > 0:
        # Exit spiral PI is at the tangent intersection
        pi_out_x = st_x - long_out * math.cos(dir_out)  # cailian: the exit spiral's own long tangent
        pi_out_y = st_y - long_out * math.sin(dir_out)

        elements.append({
            'Type': 'Spiral',
            'Start': (cs_x, cs_y),
            'End': (st_x, st_y),
            'PI': (pi_out_x, pi_out_y),
            'length': spiral_out_length,
            'radiusStart': radius,
            'radiusEnd': float('inf'),
            'rot': rotation
        })

    return elements


def optional_pi_stations(records):
    return [{key: value for key, value in record.items() if key != 'station' or value is not None}
            for record in records]


def install_road_fixes():
    from freecad.road.geometry.alignment.alignment import Alignment as AlignmentModel

    if getattr(AlignmentModel, "_cailian_fixed", False):
        return
    original_point_at_station = AlignmentModel.get_point_at_station
    original_parse_pis = AlignmentModel._parse_align_pis
    original_compute_stations = AlignmentModel._compute_pi_stations
    original_getstate = AlignmentModel.__getstate__

    def parse_pis(model, align_pis_list):
        original_parse_pis(model, optional_pi_stations(align_pis_list))

    def compute_stations(model):
        if model.align_pis and model.elements:
            first, last = model.elements[0], model.elements[-1]
            endpoints = ((model.align_pis[0], first.get_point_at_distance(0), model.sta_start),
                         (model.align_pis[-1], last.get_point_at_distance(last.get_length()), model.get_sta_end()))
            for record, point, station in endpoints:
                if record['station'] is None and math.dist(record['point'], point) <= 1e-6:
                    record['station'] = station
        original_compute_stations(model)

    def getstate(model):
        state = original_getstate(model)
        state['AlignPIs'] = optional_pi_stations(state['AlignPIs'])
        return state

    def get_point_at_station(model, station):
        # At the route end Road either misses its own final station by one rounding step or,
        # overshooting by less than 1 mm, returns the element's declared End; the final-station
        # lookup returns the last element's traced end instead. Other stations are unchanged.
        if model.elements:
            end = model.station_to_internal(model.sta_start) + model.length
            last = model.elements[-1]
            last_end = model.station_to_internal(last.sta_start) + last.get_length()
            if abs(model.station_to_internal(station) - end) <= 1e-6 and abs(last_end - end) <= 1e-6:
                return model.coordinate_system.transform_to_system(last.get_point_at_distance(last.get_length()))
        return original_point_at_station(model, station)

    AlignmentModel._create_curve_geometry = staticmethod(_create_curve_geometry)
    AlignmentModel._parse_align_pis = parse_pis
    AlignmentModel._compute_pi_stations = compute_stations
    AlignmentModel.__getstate__ = getstate
    AlignmentModel.get_point_at_station = get_point_at_station
    AlignmentModel._cailian_fixed = True


def install_pi_default():
    """Use the same patched model in the PI editor's legacy import and the Road API."""
    from freecad.road.geometry.alignment.alignment import Alignment as AlignmentModel

    sys.modules['Road.geometry.alignment.alignment'] = sys.modules['freecad.road.geometry.alignment.alignment']
    original_from_pis = AlignmentModel.from_pis

    def from_pis(pi_list, name='Alignment', sta_start=0.0, coordinate_system=None):
        if coordinate_system is None and pi_list:
            coordinate_system = {'system_type': 'custom', 'origin': pi_list[0]['point'], 'swap': True}
        return original_from_pis(pi_list, name, sta_start, coordinate_system)

    AlignmentModel.from_pis = staticmethod(from_pis)


def install(read_only=False):
    install_road_fixes()
    from freecad.road.objects.profile_frame import ProfileFrame
    from freecad.road.objects.alignment import Alignment
    from freecad.road.objects.geo_object import GeoObject
    from freecad.road.viewproviders.view_group import ViewProviderGroup

    if getattr(ProfileFrame, "_cailian_installed", False):
        return
    if not read_only:
        install_pi_default()
    original_execute = ProfileFrame.execute
    original_alignment_changed = Alignment.onChanged

    def on_changed(proxy, obj, prop):
        if obj.Document.Restoring:
            return
        GeoObject.onChanged(proxy, obj, prop)
        if prop == "Terrains":
            obj.touch()

    def execute(proxy, obj):
        if obj.Document.Restoring:
            return
        group = obj.getParentGroup()
        alignment = group.getParentGroup() if group else None
        if alignment is None or not alignment.Model:
            return
        if not read_only and obj.Terrains:
            refresh_profile(obj)
        original_execute(proxy, obj)

    def alignment_changed(proxy, obj, prop):
        original_alignment_changed(proxy, obj, prop)
        if prop == "Model" and not obj.Document.Restoring and hasattr(obj, "Group"):
            for group in obj.Group:
                if getattr(group.Proxy, "Type", None) == "Road::Profiles":
                    for frame in group.Group:
                        frame.touch()

    def dump_icon(proxy):
        return getattr(proxy, "icon", getattr(proxy, "Icon", ""))

    def load_icon(proxy, state):
        proxy.icon = state or ""
        proxy.Icon = proxy.icon

    ProfileFrame.onChanged = on_changed
    ProfileFrame.execute = execute
    ProfileFrame._cailian_installed = True
    Alignment.onChanged = alignment_changed
    ViewProviderGroup.dumps = dump_icon
    ViewProviderGroup.loads = load_icon
    ViewProviderGroup.getIcon = dump_icon


def export_metrics(alignment, destination):
    model = alignment.Model
    start = model.get_sta_start()
    end = start + model.get_length()
    profiles = model.get_profiles().surface_profiles
    if len(profiles) != 1:
        raise ValueError("Select one associated existing-ground profile")
    with open(destination, "w") as stream:
        writer = csv.writer(stream, delimiter="\t", lineterminator="\n")
        writer.writerow(["Station", "X", "Y", "Z"])
        for station in np.arange(start, end, 20).tolist() + [end]:
            northing, easting = model.coordinate_system.transform_from_system(model.get_point_at_station(station))
            height = profiles[0].get_elevation_at_station(station)
            writer.writerow([f"{value:.9f}" for value in (station, northing, easting, height)])
