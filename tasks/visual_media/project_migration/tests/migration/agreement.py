"""Does a delivered WAV agree with the verifier's own render of the same project route?

Renders of one project are not sample-stable from run to run, so agreement compares loudness
envelopes, not samples: each file is cut to the compared span and its RMS taken over
FRAME-second frames; constant overall gain is divided out (each envelope over its own RMS);
frames quieter than FLOOR_DB below their file's loudest frame in both files are left out. The
distance is the mean absolute difference of the two envelopes in dB over the remaining frames,
each floored at FLOOR_DB below its own file's loudest frame.

A stereo file's envelope averages its channels' power. A mono delivery of a stereo render is
compared with the render's channel-power average, its mid channel (L+R)/2, its left and its
right channel, and the closest counts, since any of them is a fair mono version of the render.
"""

import numpy as np
import soundfile as sf

FRAME = 0.05  # seconds
FLOOR_DB = 50.0  # dB below the loudest frame
BLOCK_SECONDS = 30


def envelopes(path, seconds):
    """Frame RMS of the first `seconds` of a file: {"power": channel-power average, and for a
    stereo file also "mid", "left", "right"}; plus the channel count."""
    with sf.SoundFile(path) as stream:
        rate, channels = stream.samplerate, stream.channels
        frames = int(np.ceil(seconds / FRAME))
        edges = np.rint(np.arange(frames + 1) * FRAME * rate).astype(int)
        names = ["power"] + (["mid", "left", "right"] if channels == 2 else [])
        result = {name: np.zeros(frames) for name in names}
        done = 0
        per_block = max(1, round(BLOCK_SECONDS / FRAME))
        while done < frames and stream.tell() < stream.frames:
            count = min(per_block, frames - done)
            offsets = edges[done:done + count + 1] - edges[done]
            block = stream.read(int(offsets[-1]), always_2d=True, fill_value=0)
            signals = {"power": np.square(block).mean(axis=1)}
            if channels == 2:
                signals["mid"] = np.square(block.mean(axis=1))
                signals["left"] = np.square(block[:, 0])
                signals["right"] = np.square(block[:, 1])
            for name, power in signals.items():
                result[name][done:done + count] = np.sqrt(
                    np.add.reduceat(power, offsets[:-1]) / np.diff(offsets))
            done += count
    return result, channels


def distance(first, second):
    """Mean and 90th percentile |dB difference| of two gain-normalised envelopes over their
    active frames, or (None, None) when either is silent."""
    count = min(len(first), len(second))
    first, second = first[:count], second[:count]
    if not count or not first.any() or not second.any():
        return None, None
    levels = []
    for values in (first, second):
        values = values / np.sqrt(np.mean(np.square(values)))
        levels.append(20 * np.log10(np.maximum(values, 1e-12)))
    floors = [level.max() - FLOOR_DB for level in levels]
    active = (levels[0] > floors[0]) | (levels[1] > floors[1])
    clipped = [np.maximum(level, floor) for level, floor in zip(levels, floors)]
    difference = np.abs(clipped[0] - clipped[1])[active]
    if not difference.size or not np.isfinite(difference).all():
        return None, None
    return float(difference.mean()), float(np.percentile(difference, 90))


def playback_coverage(delivery, native, subtype):
    """Detect muted passages and cut releases that disappear in a song-wide mean."""
    gain = np.linalg.norm(delivery) / np.linalg.norm(native)
    half_step = {"PCM_16": 2**-16, "PCM_24": 2**-24, "PCM_32": 2**-32}.get(subtype, 0)
    floor = max(native.max() * 1e-4, 1e-5, half_step / gain)
    audible = np.flatnonzero(native > floor)
    present = np.flatnonzero(delivery > floor * gain * 0.25)
    if not audible.size or not present.size:
        return {"complete": False}
    body_floor = max(floor, native.max() * 10**(-FLOOR_DB / 20))
    active = np.flatnonzero(native > body_floor)
    body = np.flatnonzero(delivery > body_floor * gain * 0.1)
    covered = np.searchsorted(body, active - 2) < np.searchsorted(body, active + 3)
    gaps = np.diff(np.r_[-1, np.flatnonzero(covered), len(covered)]) - 1
    tail = max(0, int(audible[-1] - present[-1])) * FRAME
    longest = int(gaps.max()) * FRAME
    return {"complete": tail <= 0.2 and longest < 1.0,
            "native_end_s": (int(audible[-1]) + 1) * FRAME,
            "missing_tail_s": tail, "longest_gap_s": longest,
            "missing_activity_s": int((~covered).sum()) * FRAME}


def compare(delivered, rendered, seconds):
    """Envelope distance in dB between a delivered file and a render over `seconds` seconds."""
    mine, delivered_channels = envelopes(delivered, seconds)
    theirs, _ = envelopes(rendered, seconds)
    variants = ["power"]
    if delivered_channels == 1:
        variants += [name for name in ("mid", "left", "right") if name in theirs]
    best = {"distance_db": None, "p90_db": None, "render_channels": None, "complete": False}
    for name in variants:
        value, p90 = distance(mine["power"], theirs[name])
        if value is not None and (best["distance_db"] is None or value < best["distance_db"]):
            best = {"distance_db": value, "p90_db": p90, "render_channels": name}
    if best["render_channels"] is not None:
        best.update(playback_coverage(mine["power"], theirs[best["render_channels"]],
                                      sf.info(delivered).subtype))
    best["silent"] = [not mine["power"].any(), not theirs["power"].any()]
    return best
