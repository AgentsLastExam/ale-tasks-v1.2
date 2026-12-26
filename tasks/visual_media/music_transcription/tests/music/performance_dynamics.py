"""Compare within-player expression, not absolute output volume."""

from bisect import bisect_right
from collections import defaultdict
from fractions import Fraction

import numpy as np
from scipy.stats import spearmanr

from .notation import dynamic_values
from .playback import compare_playback, reference_tremolo_timing, reference_trill_timing


def loudness_profile(tracks, matches, fractions):
    """Sample sounding attacks and controller motion, averaging repeated ornament strikes."""
    envelopes = []
    for track in tracks:
        controls = {}
        for number in (7, 11):
            changes = sorted(((event.time, event.value) for event in track.control_changes if event.number == number), key=lambda pair: pair[0])
            controls[number] = ([entry[0] for entry in changes], [entry[1] for entry in changes])
        envelopes.append(controls)
    profile = {}
    for identity, matched in matches.items():
        samples = []
        for fraction in fractions:
            attacks = defaultdict(float)
            for track, index in matched:
                event = tracks[track].notes[index]
                instant = event.start + float(fraction) * (event.end - event.start)
                value = float(event.velocity)
                for times, values in envelopes[track].values():
                    position = bisect_right(times, instant) - 1
                    if position >= 0:
                        value *= values[position] / 127
                attacks[event.start] = max(attacks[event.start], value)
            samples.append(sum(attacks.values()) / len(attacks))
        profile[identity] = samples
    return profile


def contour(expected, actual, *, written=False):
    """Allow gain, compression and local accents but not flat or inverted phrasing."""
    if len(expected) < 2 or np.ptp(expected) < 1e-8 or np.ptp(actual) < 1e-8:
        return 0.0
    contrast = .04 * np.std(expected) if written else .35 * np.std(expected) / np.mean(expected)
    correlation = float(np.corrcoef(expected, actual)[0, 1])
    return float(max(0, min(1, correlation / .85, np.std(actual) / (contrast * np.mean(actual)))))


def marked_dynamics(part, reference, candidate, fractions):
    """Accept the recorded MIDI contour or the written contour. Engravers may realize
    open-ended hairpins differently; also compare explicitly anchored stretches."""
    marked, anchored, performed = [], [], []
    staves = defaultdict(list)
    for note in part.notes:
        if id(note) in candidate:
            staves[note.staff].append(note)
    for staff, notes in staves.items():
        positions = [note.start + fraction * (note.end - note.start) for note in notes for fraction in fractions]
        levels = iter(dynamic_values(part, staff, positions))
        directions = sorted((mark.position, 1 if mark.kind == "dynamic" else 0 if mark.value == "stop" else 2)
                            for mark in part.marks if mark.staff == staff and mark.kind in {"dynamic", "wedge"})
        for note in notes:
            for index, fraction in enumerate(fractions):
                level = next(levels)
                value = candidate[id(note)][index]
                if id(note) in reference:
                    performed.append((reference[id(note)][index], value))
                if level is not None:
                    marked.append((level, value))
                    position = bisect_right(directions, (note.start, 1)) - 1
                    if not fraction and position >= 0 and directions[position][1] == 1:
                        anchored.append((level, value))
    written = contour(*zip(*marked), written=True) if marked else 0.0
    explicit = contour(*zip(*anchored), written=True) if anchored else 0.0
    performance = contour(*zip(*performed)) if performed else 0.0
    if marked and np.ptp([level for level, _ in marked]) < 1e-8:
        written = float(any(value > 0 for _, value in marked))
    return {"score": max(written, explicit, performance), "written_contour": written,
            "anchored_contour": explicit, "reference_contour": performance,
            "matched_notes": sum(map(len, staves.values()))}


def compare_performance_dynamics(notation, reference_tracks, candidate_tracks, unmarked_parts, *, trill_timing=None, tremolo_timing=None):
    if trill_timing is None:
        trill_timing = reference_trill_timing(notation, reference_tracks)
    if tremolo_timing is None:
        tremolo_timing = reference_tremolo_timing(notation, reference_tracks)
    profiles = []
    fractions = (Fraction(0), Fraction(1, 2), Fraction(9, 10))
    for tracks in (reference_tracks, candidate_tracks):
        matches = {}
        compare_playback(notation, tracks, note_matches=matches, trill_timing=trill_timing, tremolo_timing=tremolo_timing)
        profiles.append(loudness_profile(tracks, matches, fractions))
    reference, candidate = profiles
    results = {}
    for part_index, part in enumerate(notation.parts):
        if part_index not in unmarked_parts:
            results[part_index] = marked_dynamics(part, reference, candidate, fractions)
            continue
        notes = part.notes
        expected = [id(note) for note in notes if id(note) in reference]
        actual = [id(note) for note in notes if id(note) in candidate]
        if not expected:
            raise ValueError(f"Reference MIDI has no performance for {notation.parts[part_index].name}")
        if len(expected) != len(notes):
            raise ValueError(f"Reference MIDI does not cover every written note of {notation.parts[part_index].name}")
        matches = [identity for identity in expected if identity in candidate]
        source_values = [reference[identity][0] for identity in matches]
        candidate_values = [candidate[identity][0] for identity in matches]
        if not matches:
            similarity = 0.0
        elif np.ptp(source_values) < 1e-9:
            similarity = float(np.ptp(candidate_values) < 1e-9)
        elif np.ptp(candidate_values) < 1e-9:
            similarity = 0.0
        else:
            correlation = float(spearmanr(source_values, candidate_values).statistic)
            similarity = max(0.0, correlation) if np.isfinite(correlation) else 0.0
        coverage = 2 * len(matches) / (len(expected) + len(actual))
        results[part_index] = {
            "score": similarity * coverage,
            "correlation": similarity,
            "matched_notes": len(matches),
            "reference_notes": len(expected),
            "candidate_notes": len(actual),
        }
    return results
