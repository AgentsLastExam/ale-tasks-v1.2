"""Stream full deliveries and select reference-only, fixed audio passages."""

import hashlib
from bisect import bisect_right
from contextlib import ExitStack
from pathlib import Path

import numpy as np
import soundfile as sf


WINDOW_SECONDS = 12
QUANTILES = (0.25, 0.5, 0.75)
SILENCE_PEAK = 1e-5


def inspect_audio(path: Path) -> dict:
    with sf.SoundFile(path) as stream:
        result = {
            "frames": stream.frames,
            "rate": stream.samplerate,
            "channels": stream.channels,
            "subtype": stream.subtype,
            "duration": stream.frames / stream.samplerate,
            "finite": True,
            "peak": 0.0,
        }
        energy = 0.0
        bins = []
        bin_size = max(1, stream.samplerate // 10)
        for block in stream.blocks(blocksize=bin_size, always_2d=True):
            if not np.isfinite(block).all():
                result["finite"] = False
                bins.append(0.0)
                continue
            result["peak"] = max(result["peak"], float(np.abs(block).max()))
            power = float(np.square(block).sum())
            energy += power
            bins.append((power / block.size) ** 0.5)
    result["rms"] = (energy / max(1, result["frames"] * result["channels"])) ** 0.5
    result["valid"] = bool(
        result["frames"]
        and result["finite"]
        and result["peak"] < 1
        and result["rate"] >= 44100
        and result["channels"] in (1, 2)
    )
    result["audible"] = result["rms"] > 0
    result["playing"] = result["finite"] and result["peak"] >= SILENCE_PEAK
    levels = np.zeros(int(result["duration"]) + 1)
    seconds = np.arange(len(bins)) * bin_size // result["rate"]
    np.maximum.at(levels, seconds, bins)
    result["levels"] = levels
    activity_floor = max(bins, default=0) * 0.001
    active = [index for index, level in enumerate(bins) if level > activity_floor]
    starts = []
    for quantile in QUANTILES:
        if not active:
            break
        center = (active[min(len(active) - 1, int(quantile * len(active)))] + 0.5) / 10
        start = round(
            max(0, min(center - WINDOW_SECONDS / 2, result["duration"] - WINDOW_SECONDS)), 6
        )
        if start not in starts:
            starts.append(start)
    result["passages"] = [
        {"start": start, "duration": min(WINDOW_SECONDS, result["duration"] - start)}
        for start in starts
    ]
    return result


def extract_passage(source: Path, target: Path, start: float, duration: float):
    with sf.SoundFile(source) as stream:
        stream.seek(min(stream.frames, round(start * stream.samplerate)))
        audio = stream.read(round(duration * stream.samplerate), always_2d=True, fill_value=0)
        sf.write(target, audio, stream.samplerate, subtype=stream.subtype)


def stem_name(path: Path) -> str:
    name = path.stem
    for marker in ("乐器 - ", "Instrument - "):
        if marker in name:
            name = name.split(marker, 1)[1]
    return name.strip().casefold()


def choir_activity(manifest):
    """Seconds with unmuted vocal entrances, in the original tempo map."""
    tempos = sorted({float(row["PPQ"]): float(row["BPM"])
                     for row in manifest["original_tempos"]}.items())
    ticks, bpms = zip(*tempos)
    scale = 60 / (manifest["source_ppq"] * np.array(bpms))
    starts = np.r_[0, np.cumsum(np.diff(ticks) * scale[:-1])]
    lanes = {lane["name"] for lane in manifest["midi_lanes"] if lane["destination"] == "Choir"}
    active = set()
    for part in manifest["parts"]:
        if part["lane"] not in lanes:
            continue
        for region in part["regions"]:
            if region["muted"]:
                continue
            for note in region["expected_notes"]:
                tick = part["position"] + note[0] * manifest["source_ppq"] / manifest["ardour_ppq"]
                index = bisect_right(ticks, tick) - 1
                active.add(int(starts[index] + (tick - ticks[index]) * scale[index]))
    if not active:
        raise RuntimeError("No original Choir activity")
    return np.array(sorted(active))


def source_coverage(expected, audio):
    """Allow different attacks and releases; look for whole missing phrases, not note matches."""
    levels = audio["levels"]
    present = np.flatnonzero(levels > max(levels.max() * 0.001, 1e-7))
    matches = np.searchsorted(present, expected - 2) < np.searchsorted(present, expected + 3)
    gaps = np.diff(np.r_[-1, np.flatnonzero(matches), len(matches)]) - 1
    return {"active_seconds": len(expected), "covered_seconds": int(matches.sum()),
            "longest_missing_active_seconds": int(gaps.max()),
            "complete": bool(matches.mean() >= 0.8 and gaps.max() < WINDOW_SECONDS)}


def group_contributions(manifest, sounds):
    """Compare post-fader group taps feeding the master with their original upstream section."""
    routes = manifest["audio_routes"]
    master = next(route["name"] for route in routes if not route["destination"])
    feeds = [route for route in routes if route["destination"] == master and not route["muted"]]
    loudest = max(sounds[route["name"]]["levels"].max() for route in feeds)
    groups = {}
    for group in feeds:
        if group["instrument"] or not group["gain"]:
            continue
        name = group["name"]
        signal = sounds[name]
        inputs = [sounds[route["name"]]["levels"] for route in routes
                  if route["destination"] == name and not route["muted"]]
        dry = np.maximum.reduce(inputs) * group["gain"]
        expected = np.flatnonzero(dry > dry.max() * 0.01)
        levels = signal["levels"]
        audible = signal["playing"] and levels.max() > max(dry.max(), loudest) * 0.001
        coverage = source_coverage(expected, signal) if expected.size else {"complete": False}
        groups[name] = {"passed": bool(audible and coverage["complete"]),
                        "original_gain": group["gain"], "input_at_original_gain": float(dry.max()),
                        "output_level": float(levels.max()), "coverage": coverage}
    return groups


def bus_response(inputs, output):
    """Detect a dry wire even with active inserts. Fit a constant stereo transfer matrix."""
    with ExitStack() as stack:
        sources = [stack.enter_context(sf.SoundFile(path)) for path in inputs]
        bus = stack.enter_context(sf.SoundFile(output))
        input_channels = max(stream.channels for stream in sources)
        width = input_channels + bus.channels
        gram = np.zeros((width, width))
        input_peak = 0.0
        peak_second = 0
        while bus.tell() < bus.frames:
            wet = bus.read(bus.samplerate, always_2d=True)
            dry = sum(stream.read(len(wet), always_2d=True, fill_value=0) for stream in sources)
            if not np.isfinite(dry).all() or not np.isfinite(wet).all():
                return {"changed": False, "failure": "Nonfinite bus audio"}
            peak = float(np.abs(dry).max())
            if peak > input_peak:
                input_peak = peak
                peak_second = (bus.tell() - len(wet)) // bus.samplerate
            sample = np.column_stack((dry[::17], wet[::17]))
            gram += sample.T @ sample
    incoming = gram[:input_channels, :input_channels]
    cross = gram[:input_channels, input_channels:]
    outgoing = float(np.trace(gram[input_channels:, input_channels:]))
    explained = np.trace(cross.T @ np.linalg.pinv(incoming) @ cross)
    residual = float(np.sqrt(max(0, 1 - explained / outgoing))) if outgoing else 0.0
    return {"input_peak": input_peak, "peak_second": peak_second, "relative_residual": residual,
            "changed": bool(input_peak and residual > 1e-5)}


def check_delivery(output: Path, references: Path, evidence: Path, manifest: dict) -> dict:
    evidence.mkdir(parents=True, exist_ok=True)
    reference_files = sorted([*references.glob("*.wav"), *references.glob("*.flac")])
    if not reference_files:
        raise RuntimeError("Reference stems are unavailable; evaluator infrastructure failure")
    names = [stem_name(path) for path in reference_files]
    if len(names) != len(set(names)):
        raise RuntimeError("Ambiguous evaluator reference stems")
    instruments = {route["name"].casefold() for route in manifest["audio_routes"]
                   if route["instrument"] and not route["muted"]}
    if set(names) != instruments - {"choir"} or "choir" not in instruments:
        raise RuntimeError("Reference set does not match the original instrument channels")
    candidates = {}
    for path in sorted((output / "stems").glob("*.wav")):
        candidates.setdefault(stem_name(path), []).append(path)
    stems = []
    for index, reference in enumerate([*reference_files, Path("Choir.wav")]):
        if index < len(reference_files):
            info = inspect_audio(reference)
            if not info["finite"] or not info["audible"]:
                raise RuntimeError(f"Invalid evaluator reference: {reference.name}")
            active = np.flatnonzero(info["levels"] > info["levels"].max() * 0.01)
        else:
            info = None
            active = choir_activity(manifest)
        matches = candidates.get(stem_name(reference), [])
        candidate = matches[0] if len(matches) == 1 else None
        record = {
            "reference": reference.name,
            "reference_audio": info,
            "expected_activity": active,
            "candidate": candidate.name if candidate else None,
            "valid": False,
            "passages": [],
        }
        if candidate:
            try:
                actual = inspect_audio(candidate)
                record["candidate_audio"] = actual
                record["coverage"] = source_coverage(active, actual)
                record["valid"] = actual["valid"] and record["coverage"]["complete"]
                if not record["valid"]:
                    record["failure"] = "Invalid, clipped, silent or incomplete full-length stem"
            except (RuntimeError, ValueError, OSError) as exc:
                record["failure"] = str(exc)
        else:
            record["failure"] = "Missing or ambiguous stem name"
        if record["valid"] and info is not None:
            for passage_index, passage in enumerate(info["passages"]):
                paths = [
                    evidence / f"{index:03d}-{passage_index}-{side}.wav"
                    for side in ("reference", "candidate")
                ]
                for source, target in zip((reference, candidate), paths, strict=True):
                    extract_passage(source, target, **passage)
                record["passages"].append(
                    {
                        **passage,
                        "reference_path": str(paths[0]),
                        "candidate_path": str(paths[1]),
                        "sha256": [hashlib.sha256(path.read_bytes()).hexdigest() for path in paths],
                    }
                )
        stems.append(record)
    mix = {"valid": False, "failure": "Missing mixdown.wav"}
    if (output / "mixdown.wav").is_file():
        try:
            mix = inspect_audio(output / "mixdown.wav")
            expected = np.unique(np.concatenate([record["expected_activity"] for record in stems]))
            mix["coverage"] = source_coverage(expected, mix)
            mix["valid"] = mix["valid"] and mix["coverage"]["complete"]
        except (RuntimeError, ValueError, OSError) as exc:
            mix = {"valid": False, "failure": str(exc)}
    return {
        "expected_stems": len(stems),
        "valid_stems": sum(record["valid"] for record in stems),
        "delivery_score": sum(record["valid"] for record in stems) / len(stems),
        "mix": mix,
        "stems": stems,
        "passage_rule": "Three 12s windows at 25/50/75% of reference-active 100ms bins; activity above -60dB relative to loudest reference bin; duplicate windows merged",
    }
