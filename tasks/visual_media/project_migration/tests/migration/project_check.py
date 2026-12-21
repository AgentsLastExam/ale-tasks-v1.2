"""Check conserved original music independently of replacement plugin choices."""

from collections import Counter, defaultdict, deque
import hashlib
import math
from pathlib import Path
import re
import xml.etree.ElementTree as ET

import mido


SIMPLE_SETTERS = {1, 2, 7, 10, 11}
CONTROLLER_TICKS = 5


def midi_events(path):
    midi = mido.MidiFile(path)
    events = []
    tick = 0
    for message in mido.merge_tracks(midi.tracks):
        tick += message.time
        if not message.is_meta:
            fields = message.dict()
            fields.pop("time")
            events.append((round(tick * 1920 / midi.ticks_per_beat), fields))
    return events


def source_path(project, source):
    name = source.get("name")
    if Path(name).name != name:
        raise ValueError("External MIDI sources must be collected into the delivered project")
    matches = list(project.glob("interchange/*/midifiles/" + name))
    if len(matches) != 1:
        raise ValueError(f"Missing or ambiguous MIDI source: {name}")
    return matches[0]


def note_events(events):
    active = defaultdict(deque)
    notes = Counter()
    for tick, message in events:
        kind = message["type"]
        if kind not in ("note_on", "note_off"):
            continue
        key = (message["channel"], message["note"])
        if kind == "note_on" and message["velocity"]:
            active[key].append((tick, message["velocity"]))
        elif active[key]:
            start, velocity = active[key].popleft()
            notes[(start, tick, *key, velocity, message["velocity"])] += 1
    if any(active.values()):
        raise ValueError("Unterminated MIDI notes")
    return notes


def control_curves(events):
    curves = defaultdict(list)
    ordered = []
    for tick, message in events:
        if message["type"] in ("note_on", "note_off"):
            continue
        if message["type"] == "control_change" and message["control"] in SIMPLE_SETTERS:
            key = (message["channel"], message["control"])
            points = curves[key]
            if not points or points[-1][1] != message["value"]:
                points.append((tick, message["value"]))
        else:
            ordered.append((tick, message))
    return curves, ordered


def initial_midi_setters(tree, route, project):
    playlist = tree.find(f'Playlists/Playlist[@id="{route.get("midi-playlist")}"]')
    if playlist is None:
        return {}
    sources = {source.get("id"): source for source in tree.findall("Sources/Source")}
    timeline = []
    try:
        for region_index, region in enumerate(playlist.findall("Region")):
            if region.get("muted") == "1":
                continue
            start = float(region.attrib["start-beats"]) * 1920
            end = start + float(region.attrib["length-beats"]) * 1920
            position = float(region.attrib["beat"]) * 1920
            events = midi_events(source_path(project, sources[region.get("source-0")]))
            for order, (tick, message) in enumerate(events):
                if start <= tick < end:
                    timeline.append((position + tick - start, region_index, order, message))
    except (KeyError, ValueError, OSError, EOFError):
        return {}
    first_notes = {}
    for tick, region_index, order, message in sorted(timeline, key=lambda entry: entry[:3]):
        if message["type"] == "note_on" and message["velocity"]:
            first_notes.setdefault(message["channel"], (tick, region_index, order))
    setters = defaultdict(list)
    for tick, region_index, order, message in timeline:
        if message["type"] != "control_change" or message["control"] not in SIMPLE_SETTERS:
            continue
        note = first_notes.get(message["channel"])
        if note is not None and (
            tick < note[0] or (tick == note[0] and region_index == note[1] and order < note[2])
        ):
            setters[(message["channel"], message["control"])].append(
                (tick, region_index, order, message["value"])
            )
    result = {}
    for key, points in setters.items():
        last_tick = max(point[0] for point in points)
        last = [point for point in points if point[0] == last_tick]
        if len({point[1] for point in last}) == 1:
            result[key] = max(last, key=lambda point: point[2])[3]
    return result


def ordered_controls_preserved(original_events, events):
    original = control_curves(original_events)[1]
    first_notes = {}
    for index, (tick, message) in enumerate(events):
        if message["type"] == "note_on" and message["velocity"]:
            first_notes.setdefault(message["channel"], (tick, index))
    consumed = 0
    maximum_offset = 0
    initializers = []
    for index, (tick, message) in enumerate(events):
        if message["type"] in ("note_on", "note_off") or (
            message["type"] == "control_change" and message["control"] in SIMPLE_SETTERS
        ):
            continue
        if (
            consumed < len(original)
            and message == original[consumed][1]
            and abs(tick - original[consumed][0]) <= CONTROLLER_TICKS
        ):
            maximum_offset = max(maximum_offset, abs(tick - original[consumed][0]))
            consumed += 1
            continue
        first_note = first_notes.get(message.get("channel"))
        patch_initializer = message["type"] == "program_change" or (
            message["type"] == "control_change" and message["control"] in (0, 32)
        )
        if not patch_initializer or first_note is None or (tick, index) >= first_note:
            return False, maximum_offset, initializers
        initializers.append((tick, message))
    return consumed == len(original), maximum_offset, initializers


def compare_project(baseline_path: Path, candidate_path: Path) -> dict:
    baseline = ET.parse(baseline_path).getroot()
    try:
        candidate = ET.parse(candidate_path).getroot()
    except (OSError, ET.ParseError) as exc:
        return {"passed": False, "failures": [str(exc)], "notes": 0}
    failures = []
    observations = []
    instrument_initializers = []
    maximum_offset = 0
    totals = Counter()
    for tag in ("Tempo", "Meter"):
        original = [entry.attrib for entry in baseline.findall("TempoMap/" + tag)]
        actual = [entry.attrib for entry in candidate.findall("TempoMap/" + tag)]
        if original != actual:
            failures.append(f"Changed {tag} map")
    original_routes = {route.get("name"): route for route in baseline.findall("Routes/Route")}
    routes = {route.get("name"): route for route in candidate.findall("Routes/Route")}
    if original_routes.keys() != routes.keys():
        failures.append("Changed original track/bus inventory")
    original_sources = {source.get("id"): source for source in baseline.findall("Sources/Source")}
    sources = {source.get("id"): source for source in candidate.findall("Sources/Source")}
    for name, original in original_routes.items():
        actual = routes.get(name)
        if actual is None:
            continue
        for key in ("playback-channel-mode", "playback-channel-mask"):
            if original.get(key) != actual.get(key):
                failures.append(f"{name}: changed {key}")
        for direction in ("Input", "Output"):
            expression = f'IO[@direction="{direction}"]/Port/Connection'
            before = sorted(node.get("other") for node in original.findall(expression))
            after = sorted(node.get("other") for node in actual.findall(expression))
            original_info = original.find("PresentationInfo")
            actual_info = actual.find("PresentationInfo")
            if direction == "Output" and all(
                info is not None and "MasterOut" in info.get("flags", "").split(",")
                for info in (original_info, actual_info)
            ):
                before = [
                    target for target in before
                    if not re.fullmatch(r"system:playback_[1-9][0-9]*", target or "")
                ]
                after = [
                    target for target in after
                    if not re.fullmatch(r"system:playback_[1-9][0-9]*", target or "")
                ]
            if before != after:
                failures.append(f"{name}: changed {direction} routing")
        for node in original.findall("Controllable"):
            control = node.get("name")
            if control not in ("solo", "mute") and not control.startswith("midicc-"):
                continue
            target = actual.find(f'Controllable[@name="{control}"]')
            if target is None or float(node.get("value")) != float(target.get("value")):
                if target is not None and control.startswith("midicc-"):
                    try:
                        key = tuple(map(int, control.split("-")[1:]))
                        before = initial_midi_setters(baseline, original, baseline_path.parent)
                        after = initial_midi_setters(candidate, actual, candidate_path.parent)
                        if key in before and before[key] == after.get(key):
                            continue
                    except ValueError:
                        pass
                failures.append(f"{name}: changed {control} initial state")
        for node in original.findall(".//AutomationList"):
            if node.get("state") in (None, "Off"):
                continue
            targets = actual.findall(f'.//AutomationList[@id="{node.get("id")}"]')
            if len(targets) != 1 or ET.tostring(node).strip() != ET.tostring(targets[0]).strip():
                observations.append(
                    f"{name}: active automation needs equivalent-adapter verification"
                )
        playlist_id = original.get("midi-playlist")
        if playlist_id is None:
            continue
        original_playlist = baseline.find(f'Playlists/Playlist[@id="{playlist_id}"]')
        playlist = candidate.find(f'Playlists/Playlist[@id="{actual.get("midi-playlist")}"]')
        if playlist is None:
            failures.append(f"{name}: missing editable playlist")
            continue
        before = sorted(
            original_playlist.findall("Region"),
            key=lambda entry: (entry.get("position"), entry.get("name")),
        )
        after = sorted(
            playlist.findall("Region"), key=lambda entry: (entry.get("position"), entry.get("name"))
        )
        if len(before) != len(after):
            failures.append(f"{name}: changed region inventory")
            continue
        for source_region, region in zip(before, after, strict=True):
            totals["regions"] += 1
            for field in ("muted", "position", "length", "start", "start-beats", "length-beats"):
                expected_value, actual_value = source_region.get(field), region.get(field)
                same = expected_value == actual_value
                if field != "muted" and expected_value is not None and actual_value is not None:
                    same = float(expected_value) == float(actual_value)
                if not same:
                    failures.append(f"{name}: changed region {field}")
            zero_notes = source_region.find("Extra/OriginalCubaseZeroVelocityNotes")
            if zero_notes is not None:
                counterpart = region.find("Extra/OriginalCubaseZeroVelocityNotes")
                if counterpart is None or [entry.attrib for entry in zero_notes] != [
                    entry.attrib for entry in counterpart
                ]:
                    failures.append(f"{name}: lost silent original velocity metadata")
            try:
                original_path = source_path(
                    baseline_path.parent, original_sources[source_region.get("source-0")]
                )
                path = source_path(candidate_path.parent, sources[region.get("source-0")])
                original_events, events = midi_events(original_path), midi_events(path)
                original_notes, notes = note_events(original_events), note_events(events)
                totals["notes"] += notes.total()
                if region.get("muted") == "1":
                    totals["muted_notes"] += notes.total()
                if original_notes != notes:
                    failures.append(
                        f"{name}: notes differ (missing {(original_notes - notes).total()}, extra {(notes - original_notes).total()})"
                    )
                old_curves, _ = control_curves(original_events)
                curves, _ = control_curves(events)
                preserved, offset, initializers = ordered_controls_preserved(original_events, events)
                if not preserved:
                    failures.append(
                        f"{name}: changed ordered bank/program, switch or stateful messages"
                    )
                else:
                    maximum_offset = max(maximum_offset, offset)
                    if offset > CONTROLLER_TICKS:
                        failures.append(f"{name}: ordered message displaced {offset}/1920 beats")
                    if initializers:
                        instrument_initializers.append({"route": name, "events": initializers})
                if old_curves.keys() != curves.keys():
                    failures.append(f"{name}: changed controller inventory")
                for key, points in old_curves.items():
                    other = curves.get(key, [])
                    if [value for _, value in points] != [value for _, value in other]:
                        failures.append(f"{name}: CC{key} effective values changed")
                    else:
                        offset = max(
                            (abs(left[0] - right[0]) for left, right in zip(points, other)),
                            default=0,
                        )
                        maximum_offset = max(maximum_offset, offset)
                        if offset > CONTROLLER_TICKS:
                            failures.append(f"{name}: CC{key} change displaced {offset}/1920 beats")
            except (ValueError, OSError, KeyError, EOFError) as exc:
                failures.append(f"{name}: {exc}")
    unresolved = [
        processor.get("name")
        for processor in candidate.findall("Routes/Route/Processor")
        if processor.get("active") == "1"
        and processor.find("OriginalCubasePlugin") is not None
        and processor.get("name", "").startswith("Unavailable:")
        and not (
            processor.find("OriginalCubasePlugin/Equalizer") is not None
            and all(
                band.find("Enabled").get("value") == "false"
                for band in processor.findall("OriginalCubasePlugin/Equalizer/Band")
            )
        )
    ]
    return {
        "passed": not failures and not observations,
        "failures": failures,
        "unsupported": observations,
        **totals,
        "routes": len(routes),
        "maximum_controller_offset_ticks": maximum_offset,
        "instrument_initializers": instrument_initializers,
        "unresolved_active_plugins": unresolved,
        "candidate_sha256": hashlib.sha256(candidate_path.read_bytes()).hexdigest(),
    }


# ---- rebuild: placeholders and replacements are judged by what Ardour loaded, not by names ----
PLUGIN_TYPES = {"lv2", "ladspa", "luaproc", "vst", "vst3", "lxvst", "windows-vst", "mac-vst", "audiounit"}

# The role of each active original effect, by its plugin's device id in the input project.
ORIGINAL_ROLES = {
    "297BA567D83144E1AE921DEF07B41156": "equalizer",  # EQ: Cubase's channel equalizer
    "44A0C349905B45D0B97C72D2C6F5B565": "dynamics",   # Maximizer: Steinberg's loudness limiter
    "5B38F28281144FFE80285FF7CCF20483": "dynamics",   # Compressor: Steinberg's compressor
    "5653544336515363362073746572656F": "dynamics",   # C6 Stereo: Waves' multiband compressor
    "56535448525353682D72657665726220": "reverb",     # H-Reverb Stereo: Waves' reverb
}
ACE_ROLES = {"urn:ardour:a-reverb": "reverb", "urn:ardour:a-eq": "equalizer",
             "urn:ardour:a-comp": "dynamics", "urn:ardour:a-comp#stereo": "dynamics"}


def flat_equalizer(processor):
    bands = processor.findall("OriginalCubasePlugin/Equalizer/Band")
    return bool(bands) and all(band.find("Enabled").get("value") == "false" for band in bands)


def original_needs(baseline_path: Path) -> dict:
    """Per route of the input project: whether it had an active original instrument, and the
    roles of its active original effects other than equalizers with every band disabled."""
    needs = {}
    for route in ET.parse(baseline_path).getroot().findall("Routes/Route"):
        instrument, roles = False, set()
        for processor in route.findall("Processor"):
            original = processor.find("OriginalCubasePlugin")
            if original is None or processor.get("active") != "1":
                continue
            device = next(iter(original), None)
            role = device.get("deviceRole") if device is not None else None
            if role == "instrument":
                instrument = True
            elif not flat_equalizer(processor):
                roles.add(ORIGINAL_ROLES[original.get("device-id")])
        if instrument or roles:
            needs[route.get("name")] = {"instrument": instrument, "roles": sorted(roles)}
    return needs


def flat_equalizer_ids(baseline_path: Path) -> set:
    return {
        processor.get("id")
        for processor in ET.parse(baseline_path).getroot().findall("Routes/Route/Processor")
        if processor.find("OriginalCubasePlugin") is not None and flat_equalizer(processor)
    }


def effect_state(processor):
    """Inspect Ardour's resaved controls, including plugin-internal bypass and pin routing."""
    uid = processor.get("unique-id")
    for direction in ("InputMap-", "OutputMap-"):
        maps = [child for child in processor if child.tag.startswith(direction)]
        if maps and not any(pin.get("type") == "audio" for mapping in maps for pin in mapping):
            return False, "No connected audio pins"

    ports = {port.get("symbol"): float(port.get("value")) for port in processor.findall("lv2/Port")}
    if not all(math.isfinite(value) for value in ports.values()):
        return False, "Nonfinite controls"
    if uid in ACE_ROLES and (ports.get("enable", 1) < 0.5 or ports.get("bypass", 0) >= 0.5):
        return False, "Internally bypassed"
    if uid == "urn:ardour:a-reverb":
        wet = ports["blend"]
        return wet >= 0.001, f"Wet blend {wet:g}"
    if uid in {"urn:ardour:a-comp", "urn:ardour:a-comp#stereo"}:
        ratio, threshold = ports["rat"], ports["thr"]
        if ports.get("sidech", 0) >= 0.5 and processor.find(".//Connection") is None:
            return False, "External detector without a connected sidechain"
        return ratio > 1.001, f"Ratio {ratio:g}, threshold {threshold:g} dB, knee {ports.get('kn', 0):g}"
    if uid == "urn:ardour:a-eq":
        gains = [abs(ports["g" + band]) for band in "l1234h"
                 if ports["filtog" + band] >= 0.5]
        gain = max(gains, default=0)
        return gain >= 0.01, f"Largest enabled band change {gain:g} dB"
    return True, "Role requires native response check"


def structural_check(baseline_path: Path, candidate_path: Path, readback: dict, *, reopened: Path) -> dict:
    """Check loaded inserts; defer dynamics and unfamiliar audio effects to a native probe."""
    failures = []
    candidate = ET.parse(candidate_path).getroot()
    exempt = flat_equalizer_ids(baseline_path)
    unknown_by_route = {}
    for entry in readback["processors"]:
        if entry["kind"] == "unknown":
            unknown_by_route.setdefault(entry["route"], []).append(entry)
    for route in candidate.findall("Routes/Route"):
        name = route.get("name")
        loaded = unknown_by_route.get(name, [])
        plugin_nodes = [p for p in route.findall("Processor") if p.get("type") in PLUGIN_TYPES]
        # Ardour keeps an unloadable plugin as a stub in the processor order; pair the stubs it
        # reports with the saved plugin nodes it could not load, in order.
        installed = {uid for _, uid in readback["plugins"]}
        unloaded = [
            p for p in plugin_nodes
            if p.get("type") != "luaproc" and p.get("unique-id") not in installed
        ]
        if len(unloaded) != len(loaded):
            failures.append(f"{name}: {len(loaded)} plugins did not load, {len(unloaded)} unknown in the saved project")
        for node in unloaded:
            if node.get("active") == "1" and node.get("id") not in exempt:
                failures.append(f"{name}: active plugin that cannot load: {node.get('name')}")
    saved = defaultdict(deque)
    for route in ET.parse(reopened).findall("Routes/Route"):
        for processor in route.findall('Processor[@active="1"]'):
            if processor.get("type") in PLUGIN_TYPES:
                saved[route.get("name"), processor.get("unique-id")].append(processor)
    routes = {}
    settings = []
    needs = original_needs(baseline_path)
    for entry in readback["processors"]:
        if entry["kind"] != "insert" or not entry["active"]:
            continue
        name, uid = entry["route"], entry["unique_id"]
        counts = routes.setdefault(name, {"instrument": 0, "roles": set(), "effects": []})
        if entry["in_midi"] > 0 and entry["out_audio"] > 0:
            counts["instrument"] += 1
        if not needs.get(name, {}).get("roles"):
            continue
        if needs[name]["instrument"] and not counts["instrument"]:
            continue
        matches = saved[name, uid]
        if not matches:
            continue
        processor = matches.popleft()
        if not entry["in_audio"] or not entry["out_audio"]:
            if not all(processor.find(f"{side}Map-0/Channelmap[@type='audio']") is not None
                       for side in ("Input", "Output")):
                continue
        role = ACE_ROLES.get(uid) if processor.get("type") == "lv2" else None
        enabled, detail = effect_state(processor)
        settings.append({"route": name, "role": role, "plugin": uid, "enabled": enabled, "detail": detail})
        counts["effects"].append(processor.get("id"))
        if enabled:
            counts["roles"].add(role or "unclassified")
    probes = {}
    for name, need in needs.items():
        counts = routes.get(name, {"instrument": 0, "roles": set()})
        if need["instrument"] and not counts["instrument"]:
            failures.append(f"{name}: no active installed instrument replaces the original instrument")
        for role in need["roles"]:
            if role not in counts["roles"] and "unclassified" not in counts["roles"]:
                failures.append(f"{name}: no enabled audio insert replaces the original {role}")
            elif role == "dynamics" or role not in counts["roles"]:
                probes.setdefault(name, []).append(role)
    for counts in routes.values():
        counts["roles"] = sorted(counts["roles"])
    return {"passed": not failures, "failures": failures, "routes": routes, "needs": needs,
            "settings": settings, "probes": probes}
