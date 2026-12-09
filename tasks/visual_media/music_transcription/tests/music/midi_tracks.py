"""MIDI file reader (v1.1's main.py: TrackInfo and _extract_tracks_full).

Change from v1.1: an unreadable MIDI file raises ValueError, which scores the delivery 0 as an
unreadable PDF or screenshot does; v1.1 read it as a file without tracks.
"""

import io
from collections import defaultdict
from dataclasses import dataclass

import mido
import pretty_midi


@dataclass
class TrackInfo:
    """Metadata for a single MIDI track/instrument."""

    name: str
    program: int | None  # None for drums
    is_drum: bool
    notes: list  # list[pretty_midi.Note]
    control_changes: list  # list[pretty_midi.ControlChange]


def extract_tracks(midi_bytes: bytes) -> list[TrackInfo]:
    """Extract all tracks with full metadata from MIDI bytes, one per port and channel set."""
    try:
        source = mido.MidiFile(file=io.BytesIO(midi_bytes))
        if source.type not in (0, 1) or source.ticks_per_beat <= 0:
            raise ValueError("Expected synchronous MIDI with positive tick resolution")
        tempo_events = []
        port_tracks = defaultdict(list)
        for track in source.tracks:
            initial_port = 0
            for event in track:
                if event.time:
                    break
                if event.type == "midi_port":
                    initial_port = event.port
                    break
            port = initial_port
            tick = 0
            events_by_port = defaultdict(list)
            for event in track:
                tick += event.time
                if event.type == "midi_port":
                    port = event.port
                elif event.type == "set_tempo":
                    tempo_events.append((tick, event))
                elif hasattr(event, "channel") or event.type == "sysex":
                    events_by_port[port].append((tick, event))
            for port, events in events_by_port.items():
                converted = mido.MidiTrack([mido.MetaMessage("track_name", name=track.name)])
                previous_tick = 0
                for tick, event in events:
                    converted.append(event.copy(time=tick - previous_tick))
                    previous_tick = tick
                converted.append(mido.MetaMessage("end_of_track"))
                port_tracks[port].append(converted)
        performances = []
        for tracks in port_tracks.values():
            channel_state = []
            timed_tracks = []
            for track_index, track in enumerate(tracks):
                tick = 0
                notes = []
                for event_index, event in enumerate(track):
                    tick += event.time
                    if event.type in ("program_change", "control_change", "pitchwheel"):
                        channel_state.append((tick, 0, track_index, event_index, event))
                    elif event.type in ("note_on", "note_off"):
                        notes.append((tick, 1, track_index, event_index, event))
                timed_tracks.append(notes)
            shared_tracks = []
            for track, notes in zip(tracks, timed_tracks, strict=True):
                if not notes:
                    continue
                channels = {entry[-1].channel for entry in notes}
                events = notes + [entry for entry in channel_state if entry[-1].channel in channels]
                converted = mido.MidiTrack([mido.MetaMessage("track_name", name=track.name)])
                previous_tick = 0
                for tick, _, _, _, event in sorted(events, key=lambda entry: entry[:4]):
                    converted.append(event.copy(time=tick - previous_tick))
                    previous_tick = tick
                shared_tracks.append(converted)
            timeline = mido.MidiTrack()
            previous_tick = 0
            for tick, event in sorted(tempo_events, key=lambda entry: entry[0]):
                timeline.append(event.copy(time=tick - previous_tick))
                previous_tick = tick
            isolated = mido.MidiFile(type=1, ticks_per_beat=source.ticks_per_beat)
            isolated.tracks = [timeline, *shared_tracks]
            stream = io.BytesIO()
            isolated.save(file=stream)
            performances.append(pretty_midi.PrettyMIDI(io.BytesIO(stream.getvalue())))
    except Exception as error:
        raise ValueError(f"Unreadable MIDI file: {error}") from error

    tracks: list[TrackInfo] = []
    for inst in (instrument for performance in performances for instrument in performance.instruments):
        name = inst.name.strip() if inst.name else f"Track_{inst.program}"
        if inst.is_drum:
            name = f"Drums_{name}"
        tracks.append(
            TrackInfo(
                name=name,
                program=None if inst.is_drum else int(inst.program),
                is_drum=inst.is_drum,
                notes=list(inst.notes),
                control_changes=list(inst.control_changes),
            )
        )
    return tracks
