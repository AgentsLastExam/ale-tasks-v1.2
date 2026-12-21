"""Slurs, pedals, glissandi and playing techniques on notes (v1.1's expression.py).

Change from v1.1: an unmatched pedal release, an unterminated or unmatched slur and two slurs
sharing an identity are local defects; v1.1 raised on them and scored the delivery 0. A slur
without its other end and a pedal release without its start are dropped, a pedal start inside
an open pedal acts as a pedal change, and a slur start inside an open slur of the same identity
replaces it. A pedal start without its release lasts to the end of the part, as in v1.1.
"""

from collections import defaultdict
from dataclasses import replace
import re
import unicodedata


TECHNIQUES = frozenset({"tech:muted", "tech:pizzicato", "tech:harmonic", "tech:flautando", "tech:spiccato"})


def pedal_spans(part):
    active = {}
    spans = []
    events = {(mark.position, mark.value, mark.number) for mark in part.marks if mark.kind == "pedal"}
    for mark in part.marks:
        if mark.kind == "words":
            symbol = mark.value.strip().casefold().rstrip(".")
            if symbol in {"ped", "𝆮", "*", "𝆯"}:
                events.add((mark.position, "stop" if symbol in {"*", "𝆯"} else "start", mark.number))
    for position, value, number in sorted(events, key=lambda event: (event[0], event[1] != "stop")):
        if value in {"stop", "discontinue", "change"} and number in active:
            beginning = active.pop(number)
            if position > beginning:
                spans.append((beginning, position))
        if value in {"start", "resume", "change"}:
            if number in active:
                beginning = active.pop(number)
                if position > beginning:
                    spans.append((beginning, position))
            active[number] = position
    if active:
        ending = max(note.end for note in part.notes)
        spans.extend((beginning, ending) for beginning in active.values() if beginning < ending)
    return spans


def expressive_notes(part, notes):
    active = {}
    slurs = []
    directions = defaultdict(list)
    for mark in sorted(part.marks, key=lambda mark: (mark.position, mark.kind == "slur" and mark.value == "start")):
        if mark.kind == "slur":
            key = mark.staff, mark.number
            if mark.value == "start":
                active[key] = mark
            elif mark.value == "stop":
                if key not in active:
                    alternatives = [identity for identity in active if identity[1] == mark.number]
                    if len(alternatives) != 1:
                        continue
                    key = alternatives[0]
                beginning = active.pop(key)
                slurs.append((beginning.position, mark.position, {beginning.staff, mark.staff}, {beginning.voice, mark.voice}))
        elif mark.kind in {"words", "technique"}:
            value = unicodedata.normalize("NFKD", mark.value.lower())
            value = " ".join(re.sub(r"[^a-z\s]", "", value).split())
            directions[mark.staff].append((mark.position, value, mark.voice))
    pedals = pedal_spans(part)
    glissandi = [mark for mark in part.marks if mark.kind in {"glissando", "slide"} and mark.value in {"start", "stop"}]
    result = []
    for note in notes:
        effects = set()
        if any(start < note.end and note.start < end for start, end in pedals):
            effects.add("pedal")
        for mark in glissandi:
            if mark.position == note.start and mark.staff == note.staff and (mark.note_pitch is None or mark.note_pitch == note.pitch):
                effects.add(f"glissando:{mark.value}")
        for position, value, voice in directions[note.staff]:
            if position > note.start:
                break
            if voice is not None and note.voice != voice:
                continue
            if value in {"pizz", "pizzicato", "plucked"}:
                effects.add("tech:pizzicato")
            elif value in {"arco", "bowed"}:
                effects.discard("tech:pizzicato")
            elif value in {"con sord", "con sordino", "muted", "mute"}:
                effects.add("tech:muted")
            elif value in {"senza sord", "senza sordino", "unmuted", "open", "without mute"}:
                effects.discard("tech:muted")
            elif value in {"flautando", "flautato"}:
                effects.add("tech:flautando")
            elif value in {"spicc", "spiccato"}:
                effects.add("tech:spiccato")
                effects.discard("legato")
            elif value == "legato":
                effects.add("legato")
                effects.discard("tech:spiccato")
            elif value in {"non legato", "detache"}:
                effects.discard("legato")
            elif value in {"ord", "ordinario", "normale", "naturale"}:
                effects.difference_update({"tech:pizzicato", "tech:flautando", "tech:spiccato", "legato"})
            elif position == note.start and value in {"harm", "harmonic", "harmonics", "natural harmonic", "natural harmonics"}:
                effects.add("tech:harmonic")
        if any(start <= note.start <= end and note.staff in staves and (None in voices or note.voice in voices)
               for start, end, staves, voices in slurs):
            effects.add("legato")
        intervals = tuple((max(start, note.start), end) for start, end in pedals if start < note.end and note.start < end)
        result.append(replace(note, articulations=note.articulations | effects, pedals=intervals) if effects or intervals else note)
    return result
