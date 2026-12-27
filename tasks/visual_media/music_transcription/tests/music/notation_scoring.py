"""Notation comparison against the reference (v1.1's notation_scoring.py).

Changes from v1.1:
- Tremolos (rolls). v1.1 expanded every tremolo into strikes at its written rate and matched
  the strikes one by one, so an alternative complete roll rate, which the instruction accepts,
  lost pitch and rhythm credit. The notation comparison now treats a tremolo span as one event
  per sounding pitch (pitch, onset, span), marked as a roll for the rhythm check, whatever its
  rate; written-out repeated notes that fill a reference tremolo span completely count as that
  span (the instruction accepts complete written-out ornaments). Playback (playback.py) checks
  that the MIDI fills the span, at the written or another regular rate.
- Staccato. A staccato note and a note of at most three quarters of its value followed by a
  rest that reaches its end are equivalent written forms, in either direction: a reference
  staccato note written as the shorter note and rest, or a reference shorter note and rest
  written as the staccato note, earns rhythm credit when every other duration mark agrees.
- An invalid paired tremolo is a local defect: its notes count as plain notes. v1.1 raised.
"""

from collections import defaultdict
from dataclasses import replace
from fractions import Fraction

import numpy as np
from scipy.optimize import linear_sum_assignment
from scipy.stats import rankdata, spearmanr

from .notation import Mark, dynamic_values
from .expression import TECHNIQUES, expressive_notes
from .roles import player


TIMING_TOLERANCE_SECONDS = 0.040
PHRASING_SHARE = 0.10
# A tremolo span's mark. It cannot be a MusicXML element name, so no submitted articulation
# element can pose as a roll.
ROLL = "ornament:tremolo"
DURATION_MARKS = frozenset({"staccato", "staccatissimo", "tenuto", "detached-legato", "grace", "legato", "glissando:start", "glissando:stop", ROLL})
STACCATO_MAX_FRACTION = 0.75
CONTIGUOUS_SECONDS = 0.001
MAX_NOTES = 100000


def paired_tremolos(part):
    paired = {}
    spans = []
    for mark in part.marks:
        if mark.kind != "tremolo" or mark.value not in {"start", "stop"}:
            continue
        key = mark.staff, mark.number
        if mark.value == "start":
            paired[key] = mark
        elif key in paired:
            start = paired.pop(key)
            voice, _, beams = mark.number.partition(":")
            first = [note for note in part.notes if note.start == start.position and note.staff == mark.staff and note.voice == voice]
            second = [note for note in part.notes if note.start == mark.position and note.staff == mark.staff and note.voice == voice]
            if not first or not second or start.position >= mark.position or not beams.strip().isdigit():
                continue
            spans.append((first, second, int(beams.strip())))
    return spans


def paired_strikes(first, second, beams):
    start = first[0].start
    end = max(note.end for note in second)
    step = Fraction(1, 2 ** beams)
    instant = start
    strike = 0
    while instant < end:
        for note in first if strike % 2 == 0 else second:
            yield replace(note, start=instant, end=min(instant + step, end), tremolo=0, free_until=None)
        instant += step
        strike += 1


def expanded_notes(part):
    """Notes with each tremolo expanded into strikes at its written rate (size check)."""
    spans = paired_tremolos(part)
    consumed = set()
    result = []
    for first, second, beams in spans:
        consumed.update(id(note) for note in first + second)
        for note in paired_strikes(first, second, beams):
            result.append(note)
            if len(result) > MAX_NOTES:
                raise ValueError("Expanded part exceeds 100,000 notes")
    for note in part.notes:
        if id(note) in consumed:
            continue
        if note.tremolo:
            step = Fraction(1, 2 ** (note.tremolo + note.beams))
            instant = note.start
            while instant < note.end:
                result.append(replace(note, start=instant, end=min(instant + step, note.end), tremolo=0))
                instant += step
                if len(result) > MAX_NOTES:
                    raise ValueError("Expanded part exceeds 100,000 notes")
        else:
            result.append(note)
    if len(result) > MAX_NOTES:
        raise ValueError("Expanded part exceeds 100,000 notes")
    return expressive_notes(part, sorted(result, key=lambda note: (note.start, note.pitch, note.end)))


def check_size(score, tracks):
    """ValueError when a notation part (with its trills' upper notes, and its tremolos expanded
    into strikes) or a MIDI track has more notes than the scorer takes (MAX_NOTES): such a
    delivery is unreadable, found while reading it rather than while scoring it."""
    for part in score.parts:
        trills = sum(note.trill_pitch is not None for note in part.notes)
        if len(part.notes) + trills > MAX_NOTES or len(expanded_notes(part)) + trills > MAX_NOTES:
            raise ValueError("Part exceeds 100,000 notes")
    if any(len(track.notes) > MAX_NOTES for track in tracks):
        raise ValueError("MIDI track exceeds 100,000 notes")


def notation_events(part, expand_pair=None):
    """Notes with each tremolo span as one event per pitch, marked ROLL (notation comparison).

    Slurs, pedals, glissandi and techniques attach to the written notes first, so a mark on
    the second note of a paired tremolo is kept on its pitch's event."""
    if len(part.notes) > MAX_NOTES:
        raise ValueError("Part exceeds 100,000 notes")
    expressive = dict(zip((id(note) for note in part.notes), expressive_notes(part, part.notes), strict=True))
    consumed = set()
    result = []
    for first, second, beams in paired_tremolos(part):
        consumed.update(id(note) for note in first + second)
        start = first[0].start
        end = max(note.end for note in second)
        if expand_pair and expand_pair(first, second, start, end):
            phases = [[replace(note, articulations=note.articulations | (expressive[id(note)].articulations & {'legato'}))
                       for note in phase] for phase in (first, second)]
            result.extend(expressive_notes(part, paired_strikes(*phases, beams)))
            continue
        pitches = defaultdict(list)
        for note in first + second:
            pitches[note.pitch, note.percussion].append(expressive[id(note)])
        techniques = defaultdict(set)
        if any(mark.kind in {'words', 'technique'} and start < mark.position < end for mark in part.marks):
            for strike in expressive_notes(part, paired_strikes(first, second, beams)):
                techniques[strike.pitch, strike.percussion].update(strike.articulations & TECHNIQUES)
        for key, members in pitches.items():
            articulations = frozenset().union(*(note.articulations for note in members)) | techniques[key] | {ROLL}
            pedals = tuple(sorted({interval for note in members for interval in note.pedals}))
            result.append(replace(members[0], start=start, end=end, tremolo=0, articulations=articulations, pedals=pedals))
    for note in part.notes:
        if id(note) in consumed:
            continue
        note = expressive[id(note)]
        if note.tremolo:
            result.append(replace(note, tremolo=0, articulations=note.articulations | {ROLL}))
        else:
            result.append(note)
    return sorted(result, key=lambda note: (note.start, note.pitch, note.end))


def reference_tremolo_spans(part):
    """Each reference tremolo span: (phases as pitch sets, start, end, percussion)."""
    spans = []
    paired_ids = set()
    for first, second, _ in paired_tremolos(part):
        paired_ids.update(id(note) for note in first + second)
        spans.append(([frozenset(note.pitch for note in first), frozenset(note.pitch for note in second)],
                      first[0].start, max(note.end for note in second), first[0].percussion))
    singles = defaultdict(list)
    for note in part.notes:
        if note.tremolo and id(note) not in paired_ids:
            singles[note.start, note.end, note.staff, note.voice, note.percussion].append(note)
    for (start, end, _, _, percussion), members in singles.items():
        spans.append(([frozenset(note.pitch for note in members)], start, end, percussion))
    return spans


def collapse_written_tremolos(agent_score, candidate, reference_score, reference_part):
    """Replace written-out repeated notes that completely fill a reference tremolo span by that span.

    Within one staff and voice of the candidate, the strikes must start on the span's onset,
    each be at most an eighth long, follow one another without gaps (each note ending where the
    next strike begins), alternate between the span's pitch sets (each pitch once per strike)
    and end with the span."""
    spans = reference_tremolo_spans(reference_part)
    if not spans:
        return candidate
    tolerance = TIMING_TOLERANCE_SECONDS
    entries = list(candidate)
    for phases, beginning, ending, percussion in spans:
        start, end = reference_score.seconds(beginning), reference_score.seconds(ending)
        pitches = frozenset().union(*phases)
        voices = defaultdict(list)
        for index, (part_index, note) in enumerate(entries):
            if (ROLL not in note.articulations and note.trill_pitch is None and "grace" not in note.articulations
                    and note.percussion == percussion and note.pitch in pitches
                    and start - tolerance <= agent_score.seconds(note.start) < end - 1e-9):
                voices[part_index, note.staff, note.voice].append(index)
        for indices in voices.values():
            attacks = defaultdict(list)
            for index in indices:
                attacks[entries[index][1].start].append(index)
            ordered = [attacks[position] for position in sorted(attacks)]
            if len(ordered) < 2:
                continue
            notes = [[entries[index][1] for index in members] for members in ordered]
            if any(len({note.pitch for note in strike}) != len(strike) for strike in notes):
                continue
            if any(frozenset(note.pitch for note in strike) != phases[number % len(phases)] for number, strike in enumerate(notes)):
                continue
            if any(note.end - note.start > Fraction(1, 2) for strike in notes for note in strike):
                continue
            if any(abs(agent_score.seconds(note.end) - agent_score.seconds(following[0].start)) > CONTIGUOUS_SECONDS
                   for strike, following in zip(notes, notes[1:]) for note in strike):
                continue
            if abs(agent_score.seconds(notes[0][0].start) - start) > tolerance or any(abs(agent_score.seconds(note.end) - end) > tolerance for note in notes[-1]):
                continue
            removed = {index for members in ordered for index in members}
            part_index = entries[ordered[0][0]][0]
            by_pitch = defaultdict(list)
            for strike in notes:
                for note in strike:
                    by_pitch[note.pitch].append(note)
            spans_added = []
            for members in by_pitch.values():
                articulations = frozenset().union(*(note.articulations for note in members)) | {ROLL}
                pedals = tuple(sorted({interval for note in members for interval in note.pedals}))
                spans_added.append((part_index, replace(members[0], start=notes[0][0].start, end=notes[-1][0].end,
                                                        articulations=articulations, pedals=pedals)))
            entries = [entry for index, entry in enumerate(entries) if index not in removed] + spans_added
            break
    return entries


def match_notes(agent_score, agent_notes, reference_score, reference_notes, *, rhythm=False, preference=None, ignore_slurs=False):
    if not agent_notes or not reference_notes:
        return []
    tolerance = TIMING_TOLERANCE_SECONDS
    agent_starts = np.array([agent_score.seconds(note.start) for note in agent_notes])
    reference_starts = np.array([reference_score.seconds(note.start) for note in reference_notes])
    errors = abs(reference_starts[:, None] - agent_starts)
    eligible = errors <= tolerance + 1e-9
    eligible &= np.array([note.percussion for note in reference_notes])[:, None] == np.array([note.percussion for note in agent_notes])
    if rhythm:
        reference_durations = np.array([reference_score.seconds(note.end) - reference_score.seconds(note.start) for note in reference_notes])
        agent_durations = np.array([agent_score.seconds(note.end) - agent_score.seconds(note.start) for note in agent_notes])
        duration_errors = abs(reference_durations[:, None] - agent_durations)
        identities = {}

        def identity(value):
            return identities.setdefault(value, len(identities))

        duration_marks = DURATION_MARKS - {"legato"} if ignore_slurs else DURATION_MARKS

        def marks(note):
            return (note.articulations & duration_marks, note.arpeggio[1] if note.arpeggio else None, note.grace_order, note.trill_pitch - note.pitch if note.trill_pitch is not None else None)

        reference_marks = [marks(note) for note in reference_notes]
        agent_marks = [marks(note) for note in agent_notes]
        reference_ids = np.array([identity(value) for value in reference_marks])
        agent_ids = np.array([identity(value) for value in agent_marks])
        regular = (duration_errors <= tolerance + 1e-9) & (reference_ids[:, None] == agent_ids)

        def staccato_forms(score, notes, starts, durations, values):
            """Per note: whether it is staccato, the identity of its marks with staccato added (-1
            when it is staccato), until when a rest follows it and whether one does."""
            staccato = np.array(["staccato" in value[0] for value in values])
            as_staccato = np.array([-1 if "staccato" in value[0] else identity((value[0] | {"staccato"}, *value[1:])) for value in values])
            free = np.array([score.seconds(note.free_until if note.free_until is not None else note.end) for note in notes])
            return staccato, as_staccato, free, free > starts + durations + 1e-9

        def written_short(staccato_ids, staccato_durations, staccato_ends, as_staccato, durations, free, rested):
            """Whether a note writes a staccato note as a shorter note and a rest: its marks are the
            staccato note's but staccato, its value at most STACCATO_MAX_FRACTION of the staccato
            note's, and a rest follows it to the staccato note's end."""
            return ((as_staccato == staccato_ids) & rested
                    & (durations <= STACCATO_MAX_FRACTION * staccato_durations + 1e-9)
                    & (free >= staccato_ends - tolerance - 1e-9))

        reference_staccato, reference_as_staccato, reference_free, reference_rested = staccato_forms(reference_score, reference_notes, reference_starts, reference_durations, reference_marks)
        agent_staccato, agent_as_staccato, agent_free, agent_rested = staccato_forms(agent_score, agent_notes, agent_starts, agent_durations, agent_marks)
        reference_ends, agent_ends = reference_starts + reference_durations, agent_starts + agent_durations
        # Rows are reference notes, columns submitted notes. A reference staccato note written as
        # a shorter note and a rest, and a reference shorter note and rest written as a staccato note.
        short_for_staccato = reference_staccato[:, None] & written_short(
            reference_ids[:, None], reference_durations[:, None], reference_ends[:, None],
            agent_as_staccato[None, :], agent_durations[None, :], agent_free[None, :], agent_rested[None, :])
        staccato_for_short = agent_staccato[None, :] & written_short(
            agent_ids[None, :], agent_durations[None, :], agent_ends[None, :],
            reference_as_staccato[:, None], reference_durations[:, None], reference_free[:, None], reference_rested[:, None])
        errors = np.maximum(errors, np.where(regular, duration_errors, 0.0))
        eligible &= regular | short_for_staccato | staccato_for_short
        if any(note.pedals for note in reference_notes + agent_notes):
            pedal_intervals = []
            for score, notes in ((reference_score, reference_notes), (agent_score, agent_notes)):
                intervals = []
                for note in notes:
                    boundaries = [(score.seconds(start), score.seconds(end)) for start, end in note.pedals]
                    intervals.append([(start, end) for start, end in boundaries if end - score.seconds(note.start) > tolerance + 1e-9])
                pedal_intervals.append(intervals)
            for reference_index, agent_index in zip(*np.nonzero(eligible), strict=True):
                expected = pedal_intervals[0][reference_index]
                actual = pedal_intervals[1][agent_index]
                eligible[reference_index, agent_index] = len(expected) == len(actual) and all(
                    abs(expected_start - actual_start) <= tolerance + 1e-9
                    and abs(expected_end - actual_end) <= tolerance + 1e-9
                    for (expected_start, expected_end), (actual_start, actual_end) in zip(expected, actual)
                )
    else:
        eligible &= np.array([note.pitch for note in reference_notes])[:, None] == np.array([note.pitch for note in agent_notes])
    quality = 1 / (1 + errors / tolerance)
    if preference is not None:
        if preference.shape != eligible.shape or not np.isfinite(preference).all() or np.any((preference < 0) | (preference > 1)):
            raise ValueError("Invalid note pairing preference")
        quality = (quality + preference) / 2
    weights = eligible * (1 + quality / (min(eligible.shape) + 1))
    rows, columns = linear_sum_assignment(weights, maximize=True)
    return [(int(column), int(row)) for row, column in zip(rows, columns, strict=True) if eligible[row, column]]


def assign_parts(agent_score, reference_score):
    references = [notation_events(part) for part in reference_score.parts]
    marked_pairs = [(phases, reference_score.seconds(start), reference_score.seconds(end), percussion)
                    for part in reference_score.parts for phases, start, end, percussion in reference_tremolo_spans(part)
                    if len(phases) == 2]

    def expand_pair(first, second, start, end):
        phases = [frozenset(note.pitch for note in members) for members in (first, second)]
        return not any(phases == expected and first[0].percussion == percussion
                       and abs(agent_score.seconds(start) - beginning) <= TIMING_TOLERANCE_SECONDS
                       and abs(agent_score.seconds(end) - ending) <= TIMING_TOLERANCE_SECONDS
                       for expected, beginning, ending, percussion in marked_pairs)

    fragments = []
    for part_index, part in enumerate(agent_score.parts):
        voices = defaultdict(list)
        for note in notation_events(part, expand_pair):
            voices[note.staff, note.voice, note.role].append(note)
        fragments.extend((part_index, notes) for notes in voices.values())
    similarities = np.zeros((len(references), len(fragments)))
    for reference_index, notes in enumerate(references):
        for fragment_index, (part_index, candidate) in enumerate(fragments):
            matches = match_notes(agent_score, candidate, reference_score, notes)
            role_matches = sum(role_of(agent_score.parts[part_index], candidate[actual]) == role_of(reference_score.parts[reference_index], notes[expected]) for actual, expected in matches)
            similarities[reference_index, fragment_index] = len(matches) + role_matches / (len(candidate) + len(notes) + 1)
            if not matches:
                rhythm_matches = match_notes(agent_score, candidate, reference_score, notes, rhythm=True, ignore_slurs=True)
                similarities[reference_index, fragment_index] = len(rhythm_matches) / (2 * (len(candidate) + len(notes) + 1))
    for index, (_, fragment) in enumerate(fragments):
        column = similarities[:, index]
        complete_with_role = column > len(fragment)
        if complete_with_role.any():
            column[~complete_with_role] = 0
    rows, columns = linear_sum_assignment(similarities, maximize=True)
    selected = defaultdict(list)
    assigned = set()
    for reference_index, fragment_index in zip(rows, columns, strict=True):
        if similarities[reference_index, fragment_index] > 0:
            selected[int(reference_index)].append(int(fragment_index))
            assigned.add(int(fragment_index))
    remaining = {}
    for reference_index, notes in enumerate(references):
        candidates = [note for fragment_index in selected[reference_index] for note in fragments[fragment_index][1]]
        matches = match_notes(agent_score, candidates, reference_score, notes)
        if not matches:
            matches = match_notes(agent_score, candidates, reference_score, notes, rhythm=True, ignore_slurs=True)
        matched = {source_index for _, source_index in matches}
        remaining[reference_index] = [note for source_index, note in enumerate(notes) if source_index not in matched]
    for fragment_index, (part_index, candidate) in enumerate(fragments):
        if fragment_index in assigned:
            continue
        alternatives = []
        for reference_index, notes in remaining.items():
            matches = match_notes(agent_score, candidate, reference_score, notes)
            pitch_count = len(matches)
            if not matches:
                matches = match_notes(agent_score, candidate, reference_score, notes, rhythm=True, ignore_slurs=True)
            role_matches = sum(role_of(agent_score.parts[part_index], candidate[actual]) == role_of(reference_score.parts[reference_index], notes[expected]) for actual, expected in matches)
            alternatives.append((pitch_count, len(matches), role_matches, reference_index, matches))
        if not alternatives:
            continue
        _, count, _, reference_index, matches = max(alternatives, key=lambda entry: entry[:4])
        if count:
            selected[reference_index].append(fragment_index)
            assigned.add(fragment_index)
            consumed = {source_index for _, source_index in matches}
            remaining[reference_index] = [note for source_index, note in enumerate(remaining[reference_index]) if source_index not in consumed]
    groups = []
    for reference_index, notes in enumerate(references):
        candidate = [(part_index, note) for fragment_index in selected[reference_index] for part_index, fragment in [fragments[fragment_index]] for note in fragment]
        groups.append((notes, candidate))
    extra_notes = sum(len(notes) for fragment_index, (_, notes) in enumerate(fragments) if fragment_index not in assigned)
    return groups, extra_notes


def dynamics_similarity(agent_score, candidate, reference_score, reference_part, reference_notes, matches):
    if not candidate or not matches:
        return 0.0
    fractions = (Fraction(0), Fraction(1, 2), Fraction(9, 10))
    source_samples = defaultdict(list)
    candidate_samples = defaultdict(list)
    for source_index, note in enumerate(reference_notes):
        source_samples[note.staff].extend((source_index, sample_index, note.start + (note.end - note.start) * fraction) for sample_index, fraction in enumerate(fractions))
    for agent_index, (part_index, actual_note) in enumerate(candidate):
        candidate_samples[part_index, actual_note.staff].extend((agent_index, sample_index, actual_note.start + (actual_note.end - actual_note.start) * fraction) for sample_index, fraction in enumerate(fractions))
    source_values = {}
    actual_values = {}
    for staff, samples in source_samples.items():
        values = dynamic_values(reference_part, staff, [entry[2] for entry in samples])
        source_values.update((entry[:2], value) for entry, value in zip(samples, values, strict=True))
    for (part_index, staff), samples in candidate_samples.items():
        values = dynamic_values(agent_score.parts[part_index], staff, [entry[2] for entry in samples])
        actual_values.update((entry[:2], value) for entry, value in zip(samples, values, strict=True))
    requested = sum(value is not None for value in source_values.values())
    source_rank = {}
    actual_rank = {}
    for values, ranked in ((source_values, source_rank), (actual_values, actual_rank)):
        present = [(key, value) for key, value in values.items() if value is not None]
        if present:
            ranked.update((key, rank / len(present)) for (key, _), rank in zip(present, rankdata([value for _, value in present]), strict=True))
    preference = np.zeros((len(reference_notes), len(candidate)))
    for sample_index in range(len(fractions)):
        expected_ranks = np.array([source_rank.get((index, sample_index), np.nan) for index in range(len(reference_notes))])
        actual_ranks = np.array([actual_rank.get((index, sample_index), np.nan) for index in range(len(candidate))])
        preference += np.nan_to_num(1 - abs(expected_ranks[:, None] - actual_ranks), nan=0) / len(fractions)
    matches = match_notes(agent_score, [note for _, note in candidate], reference_score, reference_notes, preference=np.clip(preference, 0, 1))
    pairs = [
        (source_values[source_index, sample_index], actual_values[agent_index, sample_index])
        for agent_index, source_index in matches
        for sample_index in range(len(fractions))
        if source_values[source_index, sample_index] is not None and actual_values[agent_index, sample_index] is not None
    ]
    expected = [pair[0] for pair in pairs]
    actual = [pair[1] for pair in pairs]
    covered = len(pairs)
    if requested == 0:
        return 2 * len(matches) / (len(candidate) + len(reference_notes))
    if not expected:
        return 0.0
    if max(expected) - min(expected) < 1e-9:
        similarity = 1.0 if max(actual) - min(actual) < 1e-9 else 0.0
    elif max(actual) - min(actual) < 1e-9:
        similarity = 0.0
    elif np.allclose(expected, actual, rtol=0, atol=0.02):
        similarity = 1.0
    else:
        correlation = float(spearmanr(expected, actual).statistic)
        similarity = max(0.0, correlation) if np.isfinite(correlation) else 0.0
    return similarity * covered / requested * min(1.0, 2 * len(reference_notes) / (len(candidate) + len(reference_notes)))


def collapse_explicit_trills(agent_score, reference_score):
    trills = [note for part in reference_score.parts for note in part.notes if note.trill_pitch is not None]
    if not trills:
        return agent_score
    normalized = []
    for part in agent_score.parts:
        notes = list(part.notes)
        for trill in trills:
            start, end = reference_score.seconds(trill.start), reference_score.seconds(trill.end)
            groups = defaultdict(list)
            for note in notes:
                if note.trill_pitch is None and not note.percussion and note.program == trill.program and note.pitch in {trill.pitch, trill.trill_pitch} and start - TIMING_TOLERANCE_SECONDS <= agent_score.seconds(note.start) < end - 1e-9:
                    groups[note.staff, note.voice].append(note)
            for members in groups.values():
                members.sort(key=lambda note: note.start)
                if len(members) < 3 or len({note.program for note in members}) != 1:
                    continue
                if abs(agent_score.seconds(members[0].start) - start) > TIMING_TOLERANCE_SECONDS or abs(agent_score.seconds(members[-1].end) - end) > TIMING_TOLERANCE_SECONDS:
                    continue
                if any(right.start <= left.start or abs(agent_score.seconds(right.start) - agent_score.seconds(left.end)) > TIMING_TOLERANCE_SECONDS or left.pitch == right.pitch for left, right in zip(members, members[1:])):
                    continue
                identities = {id(note) for note in members}
                notes = [note for note in notes if id(note) not in identities]
                notes.append(replace(members[0], pitch=trill.pitch, end=members[-1].end, trill_pitch=trill.trill_pitch))
        normalized.append(replace(part, notes=sorted(notes, key=lambda note: (note.start, note.pitch, note.end))))
    return replace(agent_score, parts=normalized)


def collapse_explicit_glissandi(agent_score, reference_score):
    spans = []
    for part in reference_score.parts:
        active = {}
        for mark in part.marks:
            if mark.kind not in {"glissando", "slide"}:
                continue
            if mark.value == "start":
                active[mark.kind, mark.number] = mark
            elif mark.value == "stop":
                beginning = active.pop((mark.kind, mark.number), None)
                if beginning is not None and beginning.note_pitch is not None and mark.note_pitch is not None:
                    programs = {note.program for note in part.notes if note.start == beginning.position and note.pitch == beginning.note_pitch and note.staff == beginning.staff}
                    if len(programs) == 1:
                        spans.append((beginning, mark, next(iter(programs))))
    if not spans:
        return agent_score
    normalized = []
    for part in agent_score.parts:
        notes, marks = list(part.notes), list(part.marks)
        for beginning, ending, program in spans:
            start, end = reference_score.seconds(beginning.position), reference_score.seconds(ending.position)
            lower, upper = sorted((beginning.note_pitch, ending.note_pitch))
            direction = 1 if beginning.note_pitch < ending.note_pitch else -1
            groups = defaultdict(list)
            for note in notes:
                if not note.percussion and note.program == program and lower <= note.pitch <= upper and start - TIMING_TOLERANCE_SECONDS <= agent_score.seconds(note.start) <= end + TIMING_TOLERANCE_SECONDS:
                    groups[note.voice, note.program].append(note)
            for members in groups.values():
                members.sort(key=lambda note: note.start)
                if len(members) < 3 or members[0].pitch != beginning.note_pitch or members[-1].pitch != ending.note_pitch:
                    continue
                if abs(agent_score.seconds(members[0].start) - start) > TIMING_TOLERANCE_SECONDS or abs(agent_score.seconds(members[-1].start) - end) > TIMING_TOLERANCE_SECONDS:
                    continue
                if any((right.pitch - left.pitch) * direction <= 0 or right.start <= left.start or abs(agent_score.seconds(right.start) - agent_score.seconds(left.end)) > TIMING_TOLERANCE_SECONDS for left, right in zip(members, members[1:])):
                    continue
                first, last = members[0], members[-1]
                if any(mark.kind in {"glissando", "slide"} and mark.position == first.start and mark.staff == first.staff for mark in marks):
                    continue
                consumed = {id(note) for note in members[:-1]}
                notes = [note for note in notes if id(note) not in consumed]
                notes.append(replace(first, end=last.start))
                number = f"expanded-glissando/{len(marks)}"
                marks.extend((Mark("glissando", "start", first.start, first.staff, number, last.start, first.pitch), Mark("glissando", "stop", last.start, last.staff, number, last.end, last.pitch)))
        normalized.append(replace(part, notes=sorted(notes, key=lambda note: (note.start, note.pitch, note.end)), marks=sorted(marks, key=lambda mark: mark.position)))
    return replace(agent_score, parts=normalized)


def normalize_ornaments(agent_score, reference_score):
    agent_score = collapse_explicit_trills(agent_score, reference_score)
    return collapse_explicit_glissandi(agent_score, reference_score)


def role_of(part, note):
    return "percussion" if note.percussion else note.role or player(part.name)


def compare_notation(agent_score, reference_score):
    agent_score = normalize_ornaments(agent_score, reference_score)
    groups, extras = assign_parts(agent_score, reference_score)
    details = []
    for reference_part, (notes, candidate) in zip(reference_score.parts, groups, strict=True):
        candidate = collapse_written_tremolos(agent_score, candidate, reference_score, reference_part)
        agent_notes = [note for _, note in candidate]
        pitch_matches = match_notes(agent_score, agent_notes, reference_score, notes)
        rhythm_matches = match_notes(agent_score, agent_notes, reference_score, notes, rhythm=True)
        without_slurs = len(rhythm_matches)
        if without_slurs < min(len(notes), len(agent_notes)) and any('legato' in note.articulations for note in notes + agent_notes):
            without_slurs = len(match_notes(agent_score, agent_notes, reference_score, notes, rhythm=True, ignore_slurs=True))
        rhythm_credit = without_slurs - PHRASING_SHARE * (without_slurs - len(rhythm_matches))
        denominator = len(notes) + len(agent_notes)
        expected_roles = [(role_of(reference_part, note), note.articulations & TECHNIQUES) for note in notes]
        actual_roles = [(role_of(agent_score.parts[index], note), note.articulations & TECHNIQUES) for index, note in candidate]
        instrument_preference = np.array([[expected == actual and actual[0] is not None for actual in actual_roles]
                                          for expected in expected_roles], dtype=float).reshape((len(notes), len(agent_notes)))
        instrument_pairs = match_notes(agent_score, agent_notes, reference_score, notes, preference=instrument_preference)
        role_matches = sum(int(instrument_preference[source, actual]) for actual, source in instrument_pairs)
        force_marks = {"accent", "strong-accent", "soft-accent", "stress", "unstress"}
        reference_forces = sum(len(note.articulations & force_marks) for note in notes)
        agent_forces = sum(len(note.articulations & force_marks) for note in agent_notes)
        force_matches = sum(len(notes[source_index].articulations & agent_notes[agent_index].articulations & force_marks) for agent_index, source_index in pitch_matches)
        force_score = 2 * force_matches / (reference_forces + agent_forces) if reference_forces + agent_forces else 1.0
        dynamics = dynamics_similarity(agent_score, candidate, reference_score, reference_part, notes, pitch_matches)
        expressive_dynamics = dynamics * (0.8 + 0.2 * force_score)
        details.append({
            "reference_part": reference_part.name,
            "candidate_parts": sorted({agent_score.parts[part_index].name for part_index, _ in candidate}),
            "candidate_roles": sorted({role or 'unidentified' for role, _ in actual_roles}),
            "reference_notes": len(notes),
            "candidate_notes": len(candidate),
            "pitch_matches": len(pitch_matches),
            "rhythm_matches": len(rhythm_matches),
            "rhythm_without_slurs_matches": without_slurs,
            "pitch": 2 * len(pitch_matches) / denominator if denominator else 0.0,
            "rhythm": 2 * rhythm_credit / denominator if denominator else 0.0,
            "dynamics": expressive_dynamics,
            "dynamic_profile": dynamics,
            "force_articulations": force_score,
            "instruments": 2 * role_matches / denominator if denominator else 0.0,
        })
    reference_count = sum(len(notes) for notes, _ in groups)
    extra_penalty = reference_count / (reference_count + extras)
    return {
        **{metric: float(np.mean([detail[metric] for detail in details])) * extra_penalty for metric in ("pitch", "rhythm", "dynamics", "instruments")},
        "extra_note_penalty": extra_penalty,
        "event_coverage": {metric: sum(entry[metric + "_matches"] for entry in details) / reference_count
                           for metric in ("pitch", "rhythm", "rhythm_without_slurs")},
        "unassigned_extra_notes": extras,
        "parts": details,
    }
