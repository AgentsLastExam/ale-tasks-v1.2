"""MIDI playback against the candidate's own notation (v1.1's playback.py).

Changes from v1.1: a drum track's notes are routed to parts by GM key (playback_score), and an
arpeggio with contradictory directions earns no coverage instead of raising. A tremolo is
performed completely when its strikes match its written rate, or, at any other rate up to an
eighth note, when they lie on a regular grid from the roll's onset (its phase of the grid for
the second note of a two-note tremolo) to one step before its end; v1.1 also accepted another
regular rate where the reference performs the roll, but only one at least as fast as the
reference performance's.
"""

from collections import defaultdict
from bisect import bisect_right
from fractions import Fraction
from statistics import median

import numpy as np

from .notation import Note, Part, Score
from .expression import expressive_notes, pedal_spans
from .notation_scoring import TIMING_TOLERANCE_SECONDS, match_notes, paired_tremolos

# The longest step between the strikes of a roll performed at another rate than written: an
# eighth note (in quarter notes), the rate of the slowest written tremolo.
ROLL_MAX_STEP = 0.5


def ornament_window(notation, part, members):
    position = members[0].start
    voices = {(note.staff, note.voice) for note in members}
    neighbors = [note for note in part.notes if (note.staff, note.voice) in voices and "grace" not in note.articulations]
    previous = max((note.start for note in neighbors if note.start < position), default=Fraction(0))
    following = min([note.end for note in members if note.end > position] + [note.start for note in neighbors if note.start > position])
    return notation.seconds(previous), notation.seconds(following)


def reference_trill_timing(notation, tracks):
    timing = []
    for part in notation.parts:
        for note in part.notes:
            if note.trill_pitch is None:
                continue
            start, end = notation.seconds(note.start), notation.seconds(note.end)
            pitches = {note.pitch, note.trill_pitch}
            attacks = sorted(
                (event for track in tracks if not track.is_drum and track.program == note.program
                 for event in track.notes if event.pitch in pitches
                 and start - TIMING_TOLERANCE_SECONDS <= event.start < end - 1e-9),
                key=lambda event: event.start,
            )
            if len(attacks) < 3 or abs(attacks[0].start - start) > TIMING_TOLERANCE_SECONDS or any(
                right.start <= left.start or (right.pitch == left.pitch and len(pitches) > 1)
                for left, right in zip(attacks, attacks[1:])
            ):
                raise ValueError(f"Reference MIDI has no complete alternating trill for {part.name} at {start}")
            gaps = [right.start - left.start for left, right in zip(attacks, attacks[1:])]
            timing.append((note.pitch, note.trill_pitch, note.program, start, end, max(gaps), end - attacks[-1].start))
    return timing


def playback_position(notation, instant):
    position = Fraction(0)
    elapsed = 0.0
    tempo = 120.0
    for following, value in notation.tempos:
        boundary = elapsed + float(following - position) * 60 / tempo
        if boundary > instant:
            break
        position, elapsed, tempo = following, boundary, value
    return float(position) + (instant - elapsed) * tempo / 60


def tremolo_regions(part):
    regions = []
    paired_ids = set()
    for first, second, beams in paired_tremolos(part):
        paired_ids.update(id(note) for note in first + second)
        regions.append(([first, second], first[0].start, max(note.end for note in second), Fraction(1, 2 ** beams)))
    regions.extend(([[note]], note.start, note.end, Fraction(1, 2 ** (note.tremolo + note.beams))) for note in part.notes if note.tremolo and id(note) not in paired_ids)
    return regions


def playback_score(tracks):
    """The MIDI tracks as a score: one part per track; a drum track's notes are split by GM key
    into voices, so that each key can be routed to the part that notates it (v1.1 routed a whole
    drum track to one part, and a drum track playing several notated percussion parts covered
    only one of them)."""
    parts = []
    locations = {}
    for track_index, track in enumerate(tracks):
        notes = []
        for event_index, event in enumerate(track.notes):
            pitch = event.pitch
            voice = "1"
            if track.is_drum:
                voice = f"key{pitch}"
                if pitch in (35, 36):
                    pitch = 35
                elif pitch in (49, 57):
                    pitch = 49
            notes.append(Note(pitch, Fraction(str(event.start)), Fraction(str(event.end)), track.program, track.is_drum, "1", voice))
            locations[id(notes[-1])] = track_index, event_index
        parts.append(Part(track.name, notes))
    return Score(parts, [(Fraction(0), 60.0)], "", ""), locations


def playback_pairs(performance, actual, notation, expected):
    if not actual or not expected:
        return []
    programs = np.equal.outer([note.program for note in expected], [note.program for note in actual])
    durations = np.array([(notation.seconds(note.end) - notation.seconds(note.start)) *
                          (.25 if 'staccatissimo' in note.articulations else .5 if 'staccato' in note.articulations else 1)
                          for note in expected])
    lengths = np.array([float(note.end - note.start) for note in actual])
    preference = .7 * programs + .3 / (1 + abs(durations[:, None] - lengths) / TIMING_TOLERANCE_SECONDS)
    return match_notes(performance, actual, notation, expected, preference=preference)


def route_events(notation, performance, tracks, locations):
    """Pool attacks by sounding key. Reserve individual anchors, then route ornament fills."""
    targets = defaultdict(list)
    windows = defaultdict(list)
    tolerance = TIMING_TOLERANCE_SECONDS
    for part_index, part in enumerate(notation.parts):
        rolls = set()

        def window(note, start, end, pitches):
            for pitch in pitches:
                windows[pitch, note.percussion].append((start, end, note.program, part_index))

        for phases, start, end, _ in tremolo_regions(part):
            for phase in phases:
                for note in phase:
                    rolls.add(id(note))
                    window(note, notation.seconds(start) - tolerance, notation.seconds(end), [note.pitch])
        grace_positions = {note.start for note in part.notes if 'grace' in note.articulations}
        for note in part.notes:
            if id(note) not in rolls:
                targets[note.pitch, note.percussion].append((part_index, note))
            if note.trill_pitch is not None:
                window(note, notation.seconds(note.start) - tolerance, notation.seconds(note.end), [note.pitch, note.trill_pitch])
            if note.arpeggio or note.start in grace_positions:
                members = [other for other in part.notes if other.start == note.start and other.end > other.start]
                if members:
                    window(note, *ornament_window(notation, part, members), [note.pitch])
        slides = {}
        for mark in part.marks:
            if mark.kind not in ('glissando', 'slide'):
                continue
            key = mark.kind, mark.number
            if mark.value == 'start':
                slides[key] = mark
            elif mark.value == 'stop' and key in slides:
                first = slides.pop(key)
                for note in part.notes:
                    if note.start == first.position and note.staff == first.staff:
                        window(note, notation.seconds(first.position), notation.seconds(mark.position), range(128))

    controls = [tuple((control.time, control.number, control.value) for control in track.control_changes
                      if control.number in (7, 11, 64)) for track in tracks]

    def order(note):
        track, event = locations[id(note)]
        return note.start, note.end, note.program, tracks[track].notes[event].velocity, controls[track]

    pooled = defaultdict(list)
    for part in performance.parts:
        for note in part.notes:
            pooled[note.pitch, note.percussion].append(note)
    routed = [[] for part in notation.parts]
    extras = 0
    for key, events in sorted(pooled.items()):
        events.sort(key=order)
        starts = defaultdict(list)
        for event in events:
            starts[event.program].append(float(event.start))
        fills = [(start, end, program, part_index,
                  bisect_right(starts[program], end - 1e-9) > bisect_right(starts[program], start - 1e-9))
                 for start, end, program, part_index in windows[key]]
        expected = targets[key]
        pairs = playback_pairs(performance, events, notation, [note for _, note in expected])
        owners = {actual: expected[source] for actual, source in pairs}
        last = defaultdict(lambda: float('-inf'))
        for index, event in enumerate(events):
            owner, target = owners.get(index, (None, None))
            if owner is None or target.program != event.program:
                choices = [(program != event.program, last[part_index], end - start, part_index)
                           for start, end, program, part_index, played in fills
                           if start <= float(event.start) < end - 1e-9 and (program == event.program or not played)]
                if choices and (owner is None or not min(choices)[0]):
                    owner = min(choices)[-1]
                if owner is None:
                    extras += 1
                    continue
            routed[owner].append(event)
            last[owner] = float(event.start)
    return routed, extras


def reference_tremolo_timing(notation, tracks):
    if not any(tremolo_regions(part) for part in notation.parts):
        return []
    performance, locations = playback_score(tracks)
    routed, _ = route_events(notation, performance, tracks, locations)
    timing = []
    for part, fragments in zip(notation.parts, routed, strict=True):
        for phases, beginning, ending, _ in tremolo_regions(part):
            start, end = notation.seconds(beginning), notation.seconds(ending)
            for members in phases:
                for note in members:
                    events = [event for event in fragments if event.pitch == note.pitch and event.percussion == note.percussion]
                    boundary = end
                    if any(following.start == ending and (following.pitch, following.percussion) == (note.pitch, note.percussion) for following in part.notes):
                        boundary = min((float(event.start) for event in events if abs(float(event.start) - end) <= TIMING_TOLERANCE_SECONDS), key=lambda instant: abs(instant - end), default=end)
                    strikes = sorted({playback_position(notation, float(event.start)) for event in events if start - TIMING_TOLERANCE_SECONDS <= float(event.start) < boundary - 1e-9})
                    if len(strikes) < 2:
                        continue
                    cadence = median(right - left for left, right in zip(strikes, strikes[1:]))
                    timing.append((note.pitch, note.percussion, note.program, start, end, cadence, (strikes[0] - float(beginning)) / cadence, strikes[-1] - strikes[0] + cadence))
    return timing


def release_agrees(notation, note, event, sustain, pedals):
    duration = notation.seconds(note.end) - notation.seconds(note.start)
    length = event.end - event.start
    detached = note.articulations & {'staccato', 'staccatissimo', 'tech:spiccato', 'tech:pizzicato'}
    minimum = .12 if detached else .75 if 'legato' in note.articulations else .65
    maximum = .8 * duration + .060 if detached else 1.35 * duration + TIMING_TOLERANCE_SECONDS
    if note.pedals:
        for start, end in pedals:
            if start < note.end and note.start < end:
                span = notation.seconds(end) - notation.seconds(start)
                maximum = max(maximum, notation.seconds(end) - event.start + .125 + .05 * span)
    index = bisect_right(sustain, (event.end, 127)) - 1
    if index >= 0 and sustain[index][1] >= 64:
        release = next((time for time, value in sustain[index + 1:] if value < 64),
                       max((notation.seconds(end) for _, end in note.pedals), default=float('inf')))
        length = max(length, release - event.start)
    return max(.08 * duration, minimum * duration - .025) <= length <= maximum


def compare_playback(notation, tracks, *, note_matches=None, trill_timing=None, tremolo_timing=None):
    performance, locations = playback_score(tracks)
    groups, extra_notes = route_events(notation, performance, tracks, locations)
    sustain = [sorted((control.time, control.value) for control in track.control_changes if control.number == 64) for track in tracks]
    details = []
    for part, actual in zip(notation.parts, groups, strict=True):
        regions = tremolo_regions(part)
        tremolo_ids = {id(note) for phases, _, _, _ in regions for members in phases for note in members}
        arpeggios = defaultdict(list)
        for note in part.notes:
            if note.arpeggio:
                arpeggios[note.start, note.arpeggio[0]].append(note)
        arpeggios = [members for members in arpeggios.values() if len({note.pitch for note in members}) > 1]
        arpeggio_ids = {id(note) for members in arpeggios for note in members}
        grace_groups = defaultdict(list)
        for note in part.notes:
            if "grace" in note.articulations:
                grace_groups[note.start, note.staff, note.voice].append(note)
        consumed = set()
        covered = 0
        correct_programs = 0
        ornament_ids = {id(note) for note in part.notes if note.trill_pitch is not None or (note.start, note.staff, note.voice) in grace_groups}
        local_matches = {}

        def remember(source_note, indices):
            local_matches[id(source_note)] = indices
            if note_matches is not None:
                note_matches[id(source_note)] = [locations[id(actual[index])] for index in indices]

        ordinary = [note for note in part.notes if id(note) not in tremolo_ids | arpeggio_ids | ornament_ids]
        anchors = playback_pairs(performance, actual, notation, ordinary)
        consumed.update(agent_index for agent_index, _ in anchors)
        covered += len(anchors)
        correct_programs += sum(actual[agent_index].program == ordinary[source_index].program for agent_index, source_index in anchors)
        for agent_index, source_index in anchors:
            remember(ordinary[source_index], [agent_index])
        for (position, staff, voice), graces in grace_groups.items():
            principals = [note for note in part.notes if note.start == position and note.staff == staff and note.voice == voice and "grace" not in note.articulations]
            if not principals:
                continue
            beginning = notation.seconds(position)
            earliest, latest = ornament_window(notation, part, principals)
            selected = []
            previous = earliest
            previous_order = None
            for source_note in sorted(graces, key=lambda note: (note.grace_order or 0, note.pitch)):
                order = source_note.grace_order or 0
                eligible = [index for index, note in enumerate(actual) if index not in consumed and index not in selected and note.pitch == source_note.pitch and note.percussion == source_note.percussion and previous <= float(note.start) < latest and (previous_order is None or previous_order == order or float(note.start) > previous)]
                if not eligible:
                    break
                chosen = min(eligible, key=lambda index: actual[index].start)
                selected.append(chosen)
                previous = float(actual[chosen].start)
                previous_order = order
            if len(selected) != len(graces):
                continue
            principal_indices = []
            for source_note in principals:
                eligible = [index for index, note in enumerate(actual) if index not in consumed and index not in selected and index not in principal_indices and note.pitch == source_note.pitch and note.percussion == source_note.percussion and previous < float(note.start) < latest]
                if not eligible:
                    break
                principal_indices.append(min(eligible, key=lambda index: abs(float(actual[index].start) - beginning)))
            if len(principal_indices) != len(principals):
                continue
            principal_time = min(float(actual[index].start) for index in principal_indices)
            first_time = float(actual[selected[0]].start)
            if min(abs(first_time - beginning), abs(principal_time - beginning)) > TIMING_TOLERANCE_SECONDS:
                continue
            covered += len(graces) + len(principals)
            consumed.update(selected + principal_indices)
            ordered_graces = sorted(graces, key=lambda note: (note.grace_order or 0, note.pitch))
            correct_programs += sum(actual[index].program == note.program for index, note in zip(selected + principal_indices, ordered_graces + principals, strict=True))
            for index, note in zip(selected + principal_indices, ordered_graces + principals, strict=True):
                remember(note, [index])
        for source_note in part.notes:
            if source_note.trill_pitch is None:
                continue
            beginning = notation.seconds(source_note.start)
            ending = notation.seconds(source_note.end)
            pitches = {source_note.pitch, source_note.trill_pitch}
            selected = sorted((index for index, note in enumerate(actual) if index not in consumed and not note.percussion and note.pitch in pitches and beginning - TIMING_TOLERANCE_SECONDS <= float(note.start) < ending - 1e-9), key=lambda index: actual[index].start)
            if len(selected) < 3:
                continue
            starts = [float(actual[index].start) for index in selected]
            alternating = all(actual[left].pitch != actual[right].pitch or len(pitches) == 1 for left, right in zip(selected, selected[1:]))
            if trill_timing is None:
                complete = float(actual[selected[-1]].end) >= ending - TIMING_TOLERANCE_SECONDS and all(
                    float(actual[right].start - actual[left].end) <= TIMING_TOLERANCE_SECONDS
                    for left, right in zip(selected, selected[1:])
                )
            else:
                source_timing = [entry for entry in trill_timing if entry[:3] == (source_note.pitch, source_note.trill_pitch, source_note.program) and abs(entry[3] - beginning) <= TIMING_TOLERANCE_SECONDS and abs(entry[4] - ending) <= TIMING_TOLERANCE_SECONDS]
                complete = any(
                    ending - starts[-1] <= tail + TIMING_TOLERANCE_SECONDS
                    and all(right - left <= gap + TIMING_TOLERANCE_SECONDS for left, right in zip(starts, starts[1:]))
                    for _, _, _, _, _, gap, tail in source_timing
                )
            if abs(starts[0] - beginning) <= TIMING_TOLERANCE_SECONDS and complete and all(right > left for left, right in zip(starts, starts[1:])) and alternating:
                covered += 1
                consumed.update(selected)
                correct_programs += sum(actual[index].program == source_note.program for index in selected)
                remember(source_note, selected)
        for members in arpeggios:
            directions = {note.arpeggio[1] for note in members}
            if len(directions) != 1:
                continue  # contradictory directions: this arpeggio earns no coverage (v1.1 raised)
            pitches = sorted({note.pitch for note in members}, reverse=directions == {"down"})
            beginning = notation.seconds(members[0].start)
            earliest, latest = ornament_window(notation, part, members)
            selected = []
            previous = earliest
            for pitch in pitches:
                eligible = [index for index, note in enumerate(actual) if index not in consumed and index not in selected and note.pitch == pitch and not note.percussion and previous <= float(note.start) < latest]
                if not eligible:
                    break
                index = min(eligible, key=lambda candidate: actual[candidate].start)
                selected.append(index)
                previous = float(actual[index].start)
            complete = len(selected) == len(pitches)
            spread = float(actual[selected[-1]].start - actual[selected[0]].start) if complete else 0
            anchored = complete and min(abs(float(actual[index].start) - beginning) for index in (selected[0], selected[-1])) <= TIMING_TOLERANCE_SECONDS
            if anchored and spread > 0:
                covered += len(members)
                consumed.update(selected)
                correct_programs += sum(any(note.pitch == actual[index].pitch and note.program == actual[index].program for note in members) for index in selected)
                for note in members:
                    remember(note, [index for index in selected if actual[index].pitch == note.pitch])
        for phases, beginning, ending, step in regions:
            source_notes = [note for members in phases for note in members]
            interval = step * len(phases)
            start = notation.seconds(beginning)
            end = notation.seconds(ending)
            instants = [start]
            position = beginning
            while position < ending:
                position = min(position + interval, ending)
                instants.append(notation.seconds(position))
            intervals = [right - left for left, right in zip(instants, instants[1:])]
            identities = {(note.pitch, note.percussion) for note in source_notes}
            boundaries = dict.fromkeys(identities, end)
            for identity in identities:
                if any(note.start == ending and (note.pitch, note.percussion) == identity for note in part.notes):
                    boundaries[identity] = min((float(note.start) for note in actual if (note.pitch, note.percussion) == identity and abs(float(note.start) - end) <= TIMING_TOLERANCE_SECONDS), key=lambda instant: abs(instant - end), default=end)
            eligible = [index for index, note in enumerate(actual) if index not in consumed and (note.pitch, note.percussion) in identities and start - TIMING_TOLERANCE_SECONDS <= float(note.start) < boundaries[note.pitch, note.percussion] - 1e-9]
            valid = True
            for identity in identities:
                strikes = sorted(float(actual[index].start) for index in eligible if (actual[index].pitch, actual[index].percussion) == identity)
                if len(strikes) < 2:
                    valid = False
                    continue
                phase = next(index for index, members in enumerate(phases) if any((note.pitch, note.percussion) == identity for note in members))
                written_instants = []
                position = beginning + phase * step
                while position < ending:
                    written_instants.append(notation.seconds(position))
                    position += interval
                if len(strikes) == len(written_instants) and all(
                    abs(actual - expected) <= TIMING_TOLERANCE_SECONDS
                    for actual, expected in zip(strikes, written_instants, strict=True)
                ):
                    continue
                # A complete roll at another rate: strikes on a regular grid at most an eighth
                # apart, the first at the roll's phase of that grid and the last one step before
                # the roll's end, as written or as the reference performs the roll here.
                source_timing = [entry for entry in tremolo_timing or [] if entry[:2] == identity and entry[2] == next(note.program for note in source_notes if (note.pitch, note.percussion) == identity) and abs(entry[3] - start) <= TIMING_TOLERANCE_SECONDS and abs(entry[4] - end) <= TIMING_TOLERANCE_SECONDS]
                shapes = [(Fraction(phase, len(phases)), float(ending - beginning))]
                shapes += [(source_phase, extent) for _, _, _, _, _, _, source_phase, extent in source_timing]
                positions = [playback_position(notation, instant) for instant in strikes]
                cadence = median(right - left for left, right in zip(positions, positions[1:]))
                if 0 < cadence <= ROLL_MAX_STEP and all(round((instant - positions[0]) / cadence) == index for index, instant in enumerate(positions)) and any(
                    abs(strikes[0] - notation.seconds(beginning + Fraction(str(float(roll_phase) * cadence)))) <= TIMING_TOLERANCE_SECONDS
                    and abs(notation.seconds(beginning + Fraction(str(positions[-1] - positions[0] + cadence))) - notation.seconds(beginning + Fraction(str(extent)))) <= TIMING_TOLERANCE_SECONDS
                    for roll_phase, extent in shapes
                ):
                    continue
                if source_timing:
                    valid = False
                    continue
                if abs(strikes[0] - notation.seconds(beginning + phase * step)) > TIMING_TOLERANCE_SECONDS:
                    valid = False
                for left, right in zip(strikes, [*strikes[1:], end], strict=True):
                    interval_index = min(len(intervals) - 1, max(0, bisect_right(instants, left + TIMING_TOLERANCE_SECONDS) - 1))
                    if right - left > intervals[interval_index] + TIMING_TOLERANCE_SECONDS:
                        valid = False
            if valid:
                covered += len(source_notes)
                consumed.update(eligible)
                expected_programs = {(note.pitch, note.percussion): note.program for note in source_notes}
                correct_programs += sum(actual[index].program == expected_programs[actual[index].pitch, actual[index].percussion] for index in eligible)
                for note in source_notes:
                    remember(note, [index for index in eligible if (actual[index].pitch, actual[index].percussion) == (note.pitch, note.percussion)])
        glissandi = {}
        deducted = set()
        for mark in part.marks:
            if mark.kind not in {"glissando", "slide"}:
                continue
            key = mark.kind, mark.number
            if mark.value == "start":
                glissandi[key] = mark
            elif mark.value == "stop" and key in glissandi:
                beginning = glissandi.pop(key)
                first = [note for note in part.notes if note.start == beginning.position and note.staff == beginning.staff and (beginning.note_pitch is None or note.pitch == beginning.note_pitch)]
                last = [note for note in part.notes if note.start == mark.position and note.staff == mark.staff and (mark.note_pitch is None or note.pitch == mark.note_pitch)]
                if len(first) != 1 or len(last) != 1:
                    continue
                start = notation.seconds(beginning.position)
                end = notation.seconds(mark.position)
                lower, upper = sorted((first[0].pitch, last[0].pitch))
                selected = sorted((index for index, note in enumerate(actual) if index not in consumed and not note.percussion and start <= float(note.start) < end and lower <= note.pitch <= upper), key=lambda index: actual[index].start)
                direction = 1 if first[0].pitch < last[0].pitch else -1
                complete = any(lower < actual[index].pitch < upper for index in selected) and all((actual[right].pitch - actual[left].pitch) * direction >= 0 for left, right in zip(selected, selected[1:]))
                if complete:
                    consumed.update(selected)
                    correct_programs += sum(actual[index].program == first[0].program for index in selected)
                else:
                    for note in first + last:
                        if id(note) in local_matches and id(note) not in deducted:
                            covered -= 1
                            deducted.add(id(note))
                        if note_matches is not None:
                            note_matches.pop(id(note), None)
        pedals = pedal_spans(part)
        missing_pedal = 0
        for note in part.notes:
            required = [(max(beginning, note.start), ending) for beginning, ending in pedals if beginning < note.end and note.start < ending]
            if not required or id(note) not in local_matches or id(note) in deducted:
                continue
            valid = True
            for beginning, ending in required:
                start, end = notation.seconds(beginning), notation.seconds(ending)
                for index in local_matches[id(note)]:
                    track_index, event_index = locations[id(actual[index])]
                    event = tracks[track_index].notes[event_index]
                    if event.end >= end - TIMING_TOLERANCE_SECONDS:
                        continue
                    controls = sustain[track_index]
                    times = [instant for instant, _ in controls]
                    midpoint = (start + end) / 2
                    for instant in (min(start + TIMING_TOLERANCE_SECONDS, midpoint), midpoint, max(end - TIMING_TOLERANCE_SECONDS, midpoint)):
                        control_index = bisect_right(times, instant) - 1
                        if control_index < 0 or controls[control_index][1] < 64:
                            valid = False
            if not valid:
                covered -= 1
                missing_pedal += 1
                deducted.add(id(note))
                if note_matches is not None:
                    note_matches.pop(id(note), None)
        expressive = expressive_notes(part, ordinary)
        release_errors = checked = 0
        for agent_index, source_index in anchors:
            note = expressive[source_index]
            if note.percussion or 'glissando:start' in note.articulations or id(ordinary[source_index]) in deducted:
                continue
            track, event = locations[id(actual[agent_index])]
            checked += 1
            if not release_agrees(notation, note, tracks[track].notes[event], sustain[track], pedals):
                release_errors += 1
        covered -= release_errors
        details.append({
            "part": part.name,
            "notation_notes": len(part.notes),
            "covered_notation_notes": covered,
            "midi_notes": len(actual),
            "explained_midi_notes": len(consumed),
            "correct_program_notes": correct_programs,
            "missing_pedal_notes": missing_pedal,
            "release_errors": release_errors,
            "releases_checked": checked,
        })
    expected = sum(entry["notation_notes"] for entry in details)
    observed = sum(entry["midi_notes"] for entry in details) + extra_notes
    explained = sum(entry["explained_midi_notes"] for entry in details)
    return {
        "notation_coverage": sum(entry["covered_notation_notes"] for entry in details) / expected if expected else 0.0,
        "midi_precision": explained / observed if observed else 0.0,
        "program_accuracy": sum(entry["correct_program_notes"] for entry in details) / explained if explained else 0.0,
        "unassigned_midi_notes": extra_notes,
        "release_errors": sum(entry["release_errors"] for entry in details),
        "releases_checked": sum(entry["releases_checked"] for entry in details),
        "parts": details,
    }
