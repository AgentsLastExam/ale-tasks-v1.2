"""Score a delivery (v1.1's evaluate_delivery in verification.py).

The flow and weights are v1.1's: the notation file (a native score exported by MuseScore 4,
else the MusicXML) is compared with the reference for pitch 30%, rhythm 30%, dynamics 20% and
instruments 10%; each of these is scaled by the fidelity of the submitted MIDI to the
candidate's own notation (and instruments also by its program accuracy); a document Judge
checks the editor screenshot and the identity, usability and completeness of the printed
score; layout is the remaining 10%. Changes from v1.1:
- Layout credit is scaled by musical accuracy, the mean of the pitch and rhythm scores; v1.1
  paid up to 0.10 for a well-engraved score whatever its notes.
- Missing, unrelated or unusable exports score 0, including a deliverable that cannot be
  read, or a score MuseScore cannot convert. Local notation defects are local losses
  (notation.py), and an unreadable MIDI file is now one of the unreadable files (v1.1 read it
  as empty). Only reading and converting the deliverables can find a file unreadable; an
  error while scoring what was read is the verifier's own error and fails verification.
- MIDI fidelity is capped at 1: v1.1's playback coverage can count a note twice.
- Report part-balanced accuracy, event coverage and pre-gate music credit even for a failed
  document review. MIDI fidelity includes gross release errors; marked dynamics require
  playback expression as well as notation. Written players and MIDI programs are distinct.
- Local PDF omissions scale the score by the surviving share of sounding part-measures.
  Timing and duration marks carry most rhythm credit even when legato differs.
"""

import io
import json
from pathlib import Path
from xml.etree import ElementTree
from zipfile import BadZipFile

import pymupdf
from PIL import Image

from .midi_tracks import extract_tracks
from .musescore import ConversionError, export_native, render_musicxml
from .notation import dynamic_values, group_reference_parts, parse_musicxml
from .notation_scoring import check_size, compare_notation, normalize_ornaments
from .performance_dynamics import compare_performance_dynamics
from .roles import identify_players
from .playback import compare_playback, reference_tremolo_timing, reference_trill_timing
from .review import pdf_page_count, prepare_review, review_documents

NOTATION = "transcription.musicxml"
OUTPUTS = (NOTATION, "transcription.mid", "transcription.pdf", "overview.png")
NATIVE = ("transcription.mscz", "transcription.mscx")
UNREADABLE = (ValueError, KeyError, TypeError, StopIteration, IndexError, AttributeError, LookupError,
              OverflowError, SyntaxError, ElementTree.ParseError, BadZipFile, OSError, ConversionError,
              pymupdf.FileDataError)
WEIGHTS = (("pitch", .30), ("rhythm", .30), ("dynamics", .20), ("instruments", .10))
LAYOUT_WEIGHT = .10


def load_reference(assets):
    assets = Path(assets)
    brief = json.loads((assets / "task_brief.json").read_text())
    reference = parse_musicxml((assets / "reference.musicxml").read_bytes())
    grouping = json.loads((assets / "notation_reference.json").read_text())
    if grouping.get("version") != 1 or grouping.get("variant") != "dorico_prelude":
        raise RuntimeError("Notation reference manifest does not match the task")
    reference = group_reference_parts(reference, grouping["groups"])
    identify_players(reference, brief)
    if len(reference.parts) != len(brief["instruments"]):
        raise RuntimeError("Notation reference instrument count differs from the public brief")
    self_check = compare_notation(reference, reference)
    if any(abs(self_check[key] - 1) > 1e-8 for key in ("pitch", "rhythm", "dynamics", "instruments")):
        raise RuntimeError("Notation reference does not pass its own consistency check")
    performance_parts = [
        index for index, part in enumerate(reference.parts)
        if all(dynamic_values(part, note.staff, [note.start])[0] is None for note in part.notes)
    ]
    reference_tracks = extract_tracks((assets / "reference.mid").read_bytes())
    trill_timing = reference_trill_timing(reference, reference_tracks)
    tremolo_timing = reference_tremolo_timing(reference, reference_tracks)
    if performance_parts:
        reference_check = compare_performance_dynamics(reference, reference_tracks, reference_tracks, performance_parts, trill_timing=trill_timing, tremolo_timing=tremolo_timing)
        if any(abs(entry["score"] - 1) > 1e-8 for entry in reference_check.values()):
            raise RuntimeError("Reference performance dynamics fails its own consistency check")
    return {
        "brief": brief, "score": reference, "tracks": reference_tracks, "performance_parts": performance_parts,
        "trill_timing": trill_timing, "tremolo_timing": tremolo_timing,
    }


def evaluate(output_dir, reference, judge, workdir):
    """Score the deliverables in output_dir; judge(prompt, schema, files) returns the Judge's verdict."""
    output_dir, workdir = Path(output_dir), Path(workdir)
    native = [name for name in NATIVE if (output_dir / name).is_file()]
    required = OUTPUTS[1:] if native else OUTPUTS
    missing = [name for name in required if not (output_dir / name).is_file()]
    if missing:
        return {"reward": 0.0, "missing": missing}
    route = native[0] if native else NOTATION
    # Reading and converting the deliverables: a failure here is an unreadable file.
    try:
        files = {name: (output_dir / name).read_bytes() for name in required}
        native_tempos = None
        if native:
            files[NOTATION], rendered, native_tempos = export_native(output_dir / native[0])
        candidate = parse_musicxml(files[NOTATION], tempo_override=native_tempos)
        candidate_tracks = extract_tracks(files["transcription.mid"])
        check_size(candidate, candidate_tracks)
        pdf_page_count(files["transcription.pdf"])
        with Image.open(io.BytesIO(files["overview.png"])) as screenshot:
            screenshot.verify()
        if not native:
            notation_path = workdir / NOTATION
            notation_path.write_bytes(files[NOTATION])
            rendered = render_musicxml(notation_path)
        rendered_pdf, render_method = rendered
        evidence = prepare_review(files["transcription.pdf"], rendered_pdf, files["overview.png"], reference["brief"], files[NOTATION], workdir)
    except UNREADABLE as error:
        return {"reward": 0.0, "route": route, "unreadable": f"{type(error).__name__}: {error}"[:2000]}
    # Scoring what was read: an error here is the verifier's and propagates.
    music = score_music(candidate, candidate_tracks, reference)
    review = review_documents(evidence, judge)
    return score_delivery({"route": route, "independent_render": render_method, "review": review, **music})


def score_music(candidate, candidate_tracks, reference):
    identify_players(candidate, reference["brief"])
    candidate = normalize_ornaments(candidate, reference["score"])
    notation = compare_notation(candidate, reference["score"])
    playback = compare_playback(candidate, candidate_tracks, trill_timing=reference["trill_timing"], tremolo_timing=reference["tremolo_timing"])
    dynamics = compare_performance_dynamics(reference["score"], reference["tracks"], candidate_tracks, reference["performance_parts"], trill_timing=reference["trill_timing"], tremolo_timing=reference["tremolo_timing"])
    for index, details in dynamics.items():
        entry = notation["parts"][index]
        if index in reference["performance_parts"]:
            entry["dynamic_profile"] = details["score"]
            entry["dynamics"] = details["score"] * (.8 + .2 * entry["force_articulations"])
        else:
            entry["dynamics"] *= details["score"]
        entry["performance_dynamics"] = details
    notation["dynamics"] = sum(entry["dynamics"] for entry in notation["parts"]) / len(notation["parts"]) * notation["extra_note_penalty"]
    accuracy = (notation["pitch"] + notation["rhythm"]) / 2
    return {
        "musical_accuracy": accuracy,
        "notation": {key: notation[key] for key in ("pitch", "rhythm", "dynamics", "instruments", "extra_note_penalty", "unassigned_extra_notes")},
        "notation_parts": notation["parts"],
        "event_coverage": notation["event_coverage"],
        "notation_defects": candidate.defects[:50],
        "playback": {key: value for key, value in playback.items() if key != "parts"},
        "playback_parts": playback["parts"],
    }


def score_delivery(result):
    notation, playback, review = result["notation"], result["playback"], result["review"]
    passed = all(review[key] for key in ("notation_ui", "same_score", "usable_pdf")) and review["pdf_coverage"] > 0
    # v1.1's coverage can count one note twice (a trilled principal of a grace group), so both
    # are capped at 1 and fidelity cannot exceed 1.
    recall, precision = min(1.0, playback["notation_coverage"]), min(1.0, playback["midi_precision"])
    fidelity = 2 * recall * precision / (recall + precision) if recall + precision else 0.0
    components = {}
    for metric, weight in WEIGHTS:
        value = notation[metric] * fidelity
        if metric == "instruments":
            value *= playback["program_accuracy"]
        components[metric] = weight * value
    music = sum(components.values())
    components["layout"] = LAYOUT_WEIGHT * review["layout_score"] * result["musical_accuracy"]
    factor = review["pdf_coverage"] if passed and precision > 0 else 0.0
    components = {key: value * factor for key, value in components.items()}
    reward = min(1.0, max(0.0, sum(components.values())))
    return {**result, "reward": reward, "documents_passed": passed, "fidelity": fidelity,
            "delivery_factor": factor, "music_before_document_gate": music, "components": components}
