"""Test loaded chains in Ardour, using a loud passage and a quieter copy of the same input."""

import itertools
import tempfile
from pathlib import Path
import xml.etree.ElementTree as ET

import numpy as np
import soundfile as sf

import native
from project_check import ACE_ROLES, PLUGIN_TYPES

SECONDS = 26
PHRASE = 6
QUIET = 1 / 32


def stimulus(paths, rate, peak_second):
    phrase = np.zeros((PHRASE * rate, 2))
    for path in paths:
        with sf.SoundFile(path) as stream:
            if stream.samplerate != rate:
                raise RuntimeError("Unexpected native tap sample rate")
            stream.seek(min(stream.frames, max(0, peak_second - 3) * rate))
            phrase += stream.read(len(phrase), always_2d=True, fill_value=0)
    probe = np.zeros((SECONDS * rate, 2))
    probe[rate] = 0.125
    probe[6 * rate:12 * rate] = phrase * QUIET
    probe[17 * rate:23 * rate] = phrase
    return probe


def response(wet, rate, roles):
    if len(wet) < SECONDS * rate or not np.isfinite(wet).all():
        return {"passed": False, "failure": "Truncated or nonfinite effect probe"}
    impulse = wet[rate // 2:rate // 2 + 3 * rate]
    power = np.sum(impulse ** 2, axis=1)
    tail = power[int(np.argmax(power)) + rate // 16:]
    density = int(np.count_nonzero(tail > max(1e-24, power.max() * 1e-12))) / rate
    tail_fraction = float(tail.sum() / max(power.sum(), 1e-24))
    spectrum = np.sum(abs(np.fft.rfft(impulse, axis=0)) ** 2, axis=1)
    bands = np.geomspace(80, 12000, 25) * 3
    levels = [spectrum[int(low):int(high)].mean() for low, high in zip(bands, bands[1:])]
    contrast = float(10 * np.log10((max(levels) + 1e-24) / (min(levels) + 1e-24)))
    weak = wet[6 * rate:13 * rate] / QUIET
    strong = wet[17 * rate:24 * rate]
    block = rate // 50
    count = len(weak) // block

    def energy(samples):
        return np.sum(samples[:count * block].reshape(count, -1) ** 2, axis=1)

    low, high = energy(weak), energy(strong)
    active = (low > max(low.max() * 0.01, 1e-18)) & (high > 1e-18)
    reduction = 10 * np.log10(low[active] / high[active])
    maximum = float(max(reduction, default=0))
    functions = {"reverb": density > 0.04 and tail_fraction > 1e-7,
                 "equalizer": contrast >= 0.1,
                 "dynamics": maximum >= 0.02}
    return {"passed": all(functions[role] for role in roles),
            "roles": {role: functions[role] for role in roles},
            "max_reduction_db": maximum, "band_contrast_db": contrast,
            "tail_fraction": tail_fraction, "tail_density_seconds": density}


def prepare(snapshot, inputs, structure, directory):
    """Play independent WAV tracks through the native resaved inserts, with a dry control."""
    tree = ET.parse(snapshot)
    root = tree.getroot()
    rate = int(root.get("sample-rate"))
    ids = itertools.count(int(root.get("id-counter")) + 1)

    def identifier():
        return str(next(ids))

    originals = {route.get("name"): route for route in root.findall("Routes/Route")}
    for tag in ("Sources", "Playlists", "Routes", "Regions", "UnusedPlaylists", "RouteGroups"):
        if root.find(tag) is not None:
            root.find(tag).clear()
    master = next(route for route in originals.values() if route.find("PresentationInfo") is not None
                  and "MasterOut" in route.find("PresentationInfo").get("flags", ""))
    jobs = []
    for index, name in enumerate([*inputs, None]):
        label = f"Response{index}"
        audio = inputs[name] if name else next(iter(inputs.values()))
        path = directory / f"{label}.wav"
        sf.write(path, audio, rate, subtype="FLOAT")
        playlist = ET.SubElement(root.find("Playlists"), "Playlist", id=identifier(), name=label, type="audio")
        region = ET.SubElement(playlist, "Region", id=identifier(), name=label, type="audio",
                               position="0", start="0", length=str(len(audio)), channels="2")
        for channel in range(2):
            source = ET.SubElement(root.find("Sources"), "Source", id=identifier(), name=str(path),
                                   type="audio", channel=str(channel), flags="CanRename")
            region.set(f"source-{channel}", source.get("id"))
        track = ET.SubElement(root.find("Routes"), "Route", id=identifier(), name=label, active="1",
                              version=root.get("version", "6000"),
                              attrib={"default-type": "audio", "audio-playlist": playlist.get("id")})
        playlist.set("orig-track-id", track.get("id"))
        ET.SubElement(track, "PresentationInfo", flags="AudioTrack,OrderSet", order=str(index + 1))
        for direction in ("Input", "Output"):
            ports = ET.SubElement(track, "IO", name=label, id=identifier(), direction=direction,
                                  attrib={"default-type": "audio"})
            for channel in (1, 2):
                suffix = "in" if direction == "Input" else "out"
                ET.SubElement(ports, "Port", type="audio", name=f"{label}/audio_{suffix} {channel}")
        for kind in ("diskwriter", "diskreader"):
            ET.SubElement(track, "Processor", id=identifier(), name=f"{kind}:{label}", type=kind, active="1")
        if name:
            wanted = structure["routes"][name]["effects"]
            chain = []
            for processor in originals[name].findall("Processor"):
                if processor.get("id") in wanted or processor.get("type") in ("amp", "trim"):
                    chain.append(processor)
            if structure["probes"][name] == ["dynamics"]:
                while chain and (chain[-1].get("type") in ("amp", "trim") or
                                 ACE_ROLES.get(chain[-1].get("unique-id")) in ("reverb", "equalizer")):
                    chain.pop()
            track.extend(chain)
        jobs.append((label, label))
    for node in master.findall("Processor"):
        if node.get("type") in PLUGIN_TYPES | {"amp", "trim"}:
            master.remove(node)
    for port in master.findall('IO[@direction="Input"]/Port'):
        for connection in port.findall("Connection"):
            port.remove(connection)
    root.find("Routes").append(master)
    root.set("id-counter", identifier())
    target = snapshot.parent / f"{directory.name}.ardour"
    tree.write(target, encoding="utf-8")
    native.give(directory)
    return target, jobs


def verify(snapshot, home, evidence, structure, paths, feeds, responses, sounds, duration, export_time):
    probes = structure["probes"]
    inputs = {}
    root = ET.parse(snapshot).getroot()
    rate = int(root.get("sample-rate"))
    results = {}
    for name, roles in probes.items():
        if name in feeds:
            inputs[name] = stimulus(feeds[name], rate, responses[name]["peak_second"])
        elif "dynamics" in roles:
            dry = instrument_input(snapshot, name, structure, home, evidence, duration, export_time)
            with sf.SoundFile(dry) as stream:
                peaks = [np.max(abs(block)) for block in stream.blocks(rate)]
            inputs[name] = stimulus([dry], rate, int(np.argmax(peaks)))
        else:
            inputs[name] = stimulus([paths[name]], rate, int(np.argmax(sounds[name]["levels"])))
    if not inputs:
        return results
    directory = Path(tempfile.mkdtemp(prefix="effects-", dir=home))
    prepared, jobs = prepare(snapshot, inputs, structure, directory)
    rendered, failure = native.export(snapshot.parent, prepared, jobs, "EvaluatorEffects", home,
                                      evidence, SECONDS, min(export_time(), native.CONTROL_EXPORT_TIMEOUT))
    if rendered is None:
        raise RuntimeError(f"Ardour could not render the effect probe ({failure})")
    control, actual_rate = sf.read(rendered[jobs[-1][0]], always_2d=True)
    expected = next(iter(inputs.values()))
    control = control[:len(expected)]
    if actual_rate != rate or control.shape != expected.shape or not np.isfinite(control).all():
        raise RuntimeError("Invalid dry effect control")
    gain = control[rate] / expected[rate]
    if np.min(abs(gain)) < 1e-6 or not np.allclose(control, expected * gain, atol=1e-6, rtol=1e-4):
        raise RuntimeError("Ardour's dry control did not reproduce the probe input")
    for name, (label, _) in zip(inputs, jobs):
        wet, actual_rate = sf.read(rendered[label], always_2d=True)
        if actual_rate != rate:
            raise RuntimeError("Ardour changed the effect probe rate")
        results[name] = response(wet, rate, probes[name])
        results[name]["passage_peak"] = float(np.max(abs(inputs[name][17 * rate:])))
    return results


def instrument_input(snapshot, name, structure, home, evidence, duration, export_time):
    """Render the vocal instrument without its output chain, retaining its MIDI and patch state."""
    tree = ET.parse(snapshot)
    root = tree.getroot()
    for route in root.findall('Routes/Route'):
        if route.get('midi-playlist'):
            continue
        target = route.get('name') == name
        for processor in route.findall('Processor'):
            kind = processor.get('type')
            if kind in PLUGIN_TYPES and (not target or
                    processor.get('id') in structure['routes'][name]['effects']):
                route.remove(processor)
            if target and kind in ('amp', 'trim'):
                route.remove(processor)
        if target:
            panner = route.find('Processor/PannerShell')
            if panner is not None:
                panner.set('bypassed', '1')
    prepared = snapshot.with_name('EvaluatorInstrument.ardour')
    tree.write(prepared, encoding='utf-8')
    rendered, failure = native.export(snapshot.parent, prepared, [('dry', name)],
                                      'EvaluatorDry', home, evidence, duration, export_time())
    if rendered is None:
        raise RuntimeError(f"Ardour could not render the dry instrument ({failure})")
    return rendered['dry']
