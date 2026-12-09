"""Score a delivered Ardour migration: v1.1's gates and 20% delivery / 80% timbre score, with the
rebuild's changes marked "rebuild:".

Gates (any failure scores 0):
  - required files: the project, overview.png (a readable image) and the plugin inventory;
    rebuild: the inventory names every installed plugin and an installed sound library
    (inventory.py; v1.1 accepted any non-empty file);
  - v1.1's project comparison with the input (notes, controllers, regions, tempo, routing, ...);
  - rebuild: placeholders and replacements as Ardour itself loads them (project_check.
    structural_check): no active plugin that cannot load except the input's flat equalizers; a
    loaded instrument on every route that had one, and on every route with active original
    effects other than flat equalizers, a loaded installed plugin of each of their roles
    (reverb, dynamics, equalizer, by Ardour's own plugin tags);
  - v1.1's native reopen: the project reopens, re-saves and reads back every note, twice;
  - v1.1's delivery checks: a valid full-length mixdown.wav and at least one valid stem;
  - rebuild: the verifier's own render of the master output is audible and mixdown.wav agrees
    with it (agreement.py, threshold MIX_AGREEMENT_DB);
  - v1.1's screenshot gate: a Judge sees Ardour with tracks and plugin assignments.
Score: 0.2 x (stems that are valid, whose route the verifier renders audibly and whose
envelope agrees with that render, rebuild: v1.1 counted any valid WAV) / 20
     + 0.8 x v1.1's timbre score: per reference passage the lower of delivered/reference and
       native/reference spectral-envelope similarity (audio_score.py).
The similarity is to the original proprietary instruments' stems, so open-source replacements
score well below 1 (an honest General MIDI migration scores about 0.45-0.55).

Every Ardour process runs as an unprivileged account on a private copy (native.py); this
process reads the files it writes. rebuild: the verifier renders the delivered snapshot (v1.1
its re-saved copy) in one export pass that taps every scored route's output ports and the
master's, with no solo, from time zero to the references' length plus 1 s, after waiting 60 s
for plugins to finish loading (a soundfont in SF3 format takes 10-30 s to load in 21
instruments; the solver's export shim waits as long). A silent master render, or a mix that
disagrees with it, scores 0 at once. Routes that render digitally silent (no sample above
-100 dBFS) while their delivered stems are audible are rendered again, all in one export pass;
a stem whose route is silent again does not count.

Failures of Ardour itself: a reopen that fails twice, or an export that fails (an export that
crashes is tried once more; one that runs out of its time is not), is checked against the
input project: if the verifier's Ardour reopens and exports the input project, the delivery
scores 0, otherwise the run is an infrastructure error. Every reopen and export has a time limit
(native.py), and the exports of the delivered project share RENDER_BUDGET, which keeps time for
the control export and leaves the scoring and the Judge their share of the verifier's 7200 s;
silent routes that no longer fit in it are not rendered again.
"""

from collections import Counter
import json
import shutil
import tempfile
import time
from pathlib import Path
import xml.etree.ElementTree as ET

from PIL import Image

import agreement
from audio_delivery import check_delivery, extract_passage, inspect_audio, stem_name
from audio_score import score_delivery
import inventory
import native
from project_check import compare_project, midi_events, note_events, source_path, structural_check
from rebind import rebind

STEM_WEIGHT, TIMBRE_WEIGHT = 0.2, 0.8
# Largest envelope distance (dB, agreement.py) at which a delivery counts as the project's own
# playback. Measured on the reference solution's project: two fresh verifier renders differ by
# 0.005-0.37 dB per stem (median 0.06) and 0.04 dB for the master; the public helper's soloed
# stems differ from the verifier's unsoloed taps by at most 0.18 dB; the same stems delivered as
# 44.1 kHz 16-bit mono (mid or one channel) or at another gain by at most 0.25 dB. Deliveries
# made from other audio differ by 4.9 dB (Violin 1 delivered as the Viola stem, the closest pair)
# to 29 dB; the mix delivered as a stem by 8.7-21 dB; silence with one 1-LSB sample by 9.9 dB.
# A project whose instruments load a soundfont of its own dynamically (gpt-6-astra's run) renders
# less stably: its stems differ from fresh verifier renders by up to 1.03 dB (Bassoon; Oboe 0.90,
# Horns 0.72, Trombones 0.71). 3 dB is three times that and still well below the closest
# mismatch; the mix, measured at 0.0004-0.042 dB in every run, keeps 2 dB.
STEM_AGREEMENT_DB = 3.0
MIX_AGREEMENT_DB = 2.0
CONTROL_SECONDS = 30  # the control export of the input project renders its first 30 s
# Seconds from the start of scoring by which the delivered project's exports must end; the rest of
# the verifier's 7200 s is for the scoring, the Judge and the engine's own work (copying the
# deliverables in: for the model runs about 300-400 s of a 1400 s verification).
RENDER_BUDGET = 6000
MINIMUM_EXPORT = 60  # an export with less time than this is not started
OVERVIEW_PROMPT = (
    "Does this screenshot show Ardour with music tracks and plugin assignments visible? "
    "Answer only YES or NO. Do not require a particular theme, layout or instrument."
)
OVERVIEW_SCHEMA = {
    "type": "object",
    "properties": {"answer": {"type": "string", "enum": ["YES", "NO"]}},
    "required": ["answer"],
    "additionalProperties": False,
}


class InfrastructureError(RuntimeError):
    pass


def readable_image(path: Path) -> bool:
    """A PNG or other image Pillow reads, at least 200x150, within the Judge's 20 MiB limit."""
    if path.stat().st_size > 20 * 1024 * 1024:
        return False
    try:
        with Image.open(path) as image:
            image.verify()
        with Image.open(path) as image:
            image.load()
            return image.width >= 200 and image.height >= 150
    except Exception:  # an unreadable screenshot is a missing deliverable
        return False


def expected_notes(project: Path, snapshot: Path) -> Counter:
    """v1.1's expected native note readback, from the project's XML and MIDI files."""
    expected = Counter()
    tree = ET.parse(snapshot).getroot()
    sources = {source.get("id"): source for source in tree.findall("Sources/Source")}
    for route in tree.findall("Routes/Route"):
        playlist = tree.find(f'Playlists/Playlist[@id="{route.get("midi-playlist")}"]')
        if playlist is None:
            continue
        for region in playlist.findall("Region"):
            notes = note_events(midi_events(source_path(project, sources[region.get("source-0")])))
            for fields, count in notes.items():
                expected[(route.get("name"), region.get("name"), *fields)] += count
    return expected


def master_route(snapshot: Path) -> str:
    for route in ET.parse(snapshot).getroot().findall("Routes/Route"):
        info = route.find("PresentationInfo")
        if info is not None and "MasterOut" in info.get("flags", "").split(","):
            return route.get("name")
    raise ValueError("The project has no master bus")


SILENCE_PEAK = 1e-5  # -100 dBFS: digital silence, or only the denormal noise a plugin chain adds


def silent(path: Path) -> bool:
    """A render that plays nothing: no frames, or no sample above SILENCE_PEAK."""
    info = inspect_audio(path)
    return not info["frames"] or not info["finite"] or info["peak"] < SILENCE_PEAK


class ControlProject:
    """A private copy of the input project that tells a failure of the delivered project from a
    failure of the verifier's own Ardour (made on first use)."""

    def __init__(self, base: Path, baseline: Path, evidence: Path):
        self.base, self.baseline, self.evidence = base, baseline, evidence
        self.home = None

    def prepare(self):
        if self.home is None:
            self.home = native.private_directory(self.base / "control")
            native.copy_project(self.baseline.parent, self.home / "project")
            rebind(self.home / "project" / self.baseline.name)
            native.give(self.home)
        return self.home, self.home / "project"

    def reopens(self) -> bool:
        home, project = self.prepare()
        works, _ = native.readback(project, self.baseline.stem, home, self.evidence, "control",
                                   "read-only")
        return works is not None

    def exports(self) -> bool:
        home, project = self.prepare()
        rendered, _ = native.export(
            project, project / self.baseline.name, [("mix", master_route(self.baseline))],
            "ControlRender", home, self.evidence, CONTROL_SECONDS, native.CONTROL_EXPORT_TIMEOUT)
        return rendered is not None


def evaluate(output: Path, assets: Path, overview_judge) -> dict:
    started = time.monotonic()

    def export_time(reserve=0):
        """Time limit for an export of the delivered project, keeping `reserve` seconds."""
        left = RENDER_BUDGET - (time.monotonic() - started) - reserve
        return min(native.EXPORT_TIMEOUT, int(left))

    baseline = assets / "baseline" / "project.ardour"
    references = assets / "references"
    project_path = output / "migrated_project" / "migrated_project.ardour"
    inventory_path = output / "available_plugins.txt"
    overview = output / "overview.png"
    result = {"reward": 0.0, "gate_passed": False}

    base = Path(tempfile.mkdtemp(prefix="pm-verify-", dir="/var/tmp"))
    base.chmod(0o711)
    evidence = base / "evidence"
    evidence.mkdir(mode=0o700)
    control = ControlProject(base, baseline, evidence)
    try:
        missing = [
            str(path.relative_to(output)) for path in (project_path, overview, inventory_path)
            if not path.is_file()
        ]
        if overview.is_file() and not readable_image(overview):
            missing.append("overview.png (not a readable image)")
        if inventory_path.is_file():
            result["inventory"] = inventory.check(inventory_path)
            if not result["inventory"]["passed"]:
                missing.append("available_plugins.txt (does not name the installed plugins "
                               "and sound libraries)")
        result["missing_files"] = missing
        delivery = check_delivery(output, references, evidence / "passages")
        result["delivery"] = {
            "valid_stems": delivery["valid_stems"],
            "mix_valid": delivery["mix"].get("valid", False),
            "stems": {
                record["reference"]: {"candidate": record["candidate"], "valid": record["valid"],
                                      "failure": record.get("failure")}
                for record in delivery["stems"]
            },
        }
        if not project_path.is_file():
            return result
        project_check = compare_project(baseline, project_path)
        result["project"] = {key: project_check.get(key) for key in (
            "passed", "failures", "unsupported", "notes", "regions", "routes",
            "maximum_controller_offset_ticks")}
        if project_check.get("unsupported"):
            raise InfrastructureError("Active source automation needs an equivalent-adapter verifier")
        if missing or not project_check["passed"]:
            return result

        # Native reopen, as the unprivileged account, on a private copy.
        home = native.private_directory(base / "render")
        if any(native.render_can_read(path, home, evidence)
               for path in (references, next(references.glob("*.flac")), evidence)):
            raise InfrastructureError("The render account can read the references or evidence")
        project = home / "native-project"
        native.copy_project(project_path.parent, project)
        result["restored_links"] = native.restore_dropped_links(project)
        snapshot = project / project_path.name
        rebind(snapshot)
        native.give(project)
        expected = expected_notes(project, snapshot)
        first, code = native.readback(project, snapshot.stem, home, evidence, "0", "EvaluatorReopen")
        if first is None:
            first, code = native.readback(project, snapshot.stem, home, evidence, "0b", "EvaluatorReopen")
        if first is None:
            if not control.reopens():
                raise InfrastructureError("The verifier's Ardour cannot reopen the input project")
            result["native"] = {"passed": False, "failure": f"Ardour could not reopen the project (exit {code})"}
            return result
        second, code = native.readback(project, "EvaluatorReopen", home, evidence, "1", "read-only")
        readbacks = []
        for entry in (first, second):
            if entry is None:
                readbacks.append({"notes": 0, "missing": expected.total(), "extra": 0})
                continue
            actual = Counter(entry["notes"])
            readbacks.append({"notes": actual.total(), "missing": (expected - actual).total(),
                              "extra": (actual - expected).total()})
        reopened = project / "EvaluatorReopen.ardour"
        state = compare_project(project_path, reopened) if reopened.is_file() else {"passed": False}
        structure = structural_check(baseline, project_path, first)
        result["native"] = {
            "readbacks": readbacks,
            "state_passed": state["passed"],
            "state_failures": state.get("failures", [])[:10],
            "structure": {key: structure[key] for key in ("passed", "failures", "routes")},
        }
        native_passed = (
            second is not None and all(not r["missing"] and not r["extra"] for r in readbacks)
            and state["passed"] and structure["passed"]
        )
        result["native"]["passed"] = native_passed
        if not native_passed or not delivery["mix"].get("valid") or not delivery["valid_stems"]:
            return result

        # The verifier's own render: every scored route's output and the master, one pass.
        routes = {route.get("name").strip().casefold(): route.get("name")
                  for route in ET.parse(reopened).getroot().findall("Routes/Route")}
        jobs = []
        for index, record in enumerate(delivery["stems"]):
            route = routes.get(stem_name(Path(record["reference"])))
            if route is None:
                raise InfrastructureError(f"No route for reference stem {record['reference']}")
            jobs.append((f"stem{index:02d}", route))
        jobs.append(("mix", master_route(reopened)))
        # rebuild: the delivered snapshot itself is rendered (v1.1 rendered its re-saved copy, whose
        # plugin state depends on how far the plugins had loaded when it was saved), from time
        # zero to the references' length plus 1 s
        duration = max(record["reference_audio"]["duration"] for record in delivery["stems"])
        rendered, failure = native.export(project, snapshot, jobs, "EvaluatorRender", home,
                                          evidence, duration + 1,
                                          export_time(native.CONTROL_EXPORT_TIMEOUT))
        if rendered is None and failure != "timeout" and (
                export_time(native.CONTROL_EXPORT_TIMEOUT) >= MINIMUM_EXPORT):
            rendered, failure = native.export(project, snapshot, jobs, "EvaluatorRenderRetry",
                                              home, evidence, duration + 1,
                                              export_time(native.CONTROL_EXPORT_TIMEOUT))
        if rendered is None:
            if not control.exports():
                raise InfrastructureError("The verifier's Ardour cannot export the input project")
            result["render"] = {"passed": False,
                                "failure": f"Ardour could not export the project ({failure})"}
            return result

        master_audible = not silent(rendered["mix"])
        result["render"] = {"passed": master_audible, "master_audible": master_audible}
        if not master_audible:
            return result
        mix = agreement.compare(output / "mixdown.wav", rendered["mix"], duration)
        mix_agrees = mix["distance_db"] is not None and mix["distance_db"] <= MIX_AGREEMENT_DB
        result["mix_agreement"] = {**mix, "agrees": mix_agrees}
        if not mix_agrees:
            return result

        # Routes that rendered silent while their stems are audible, rendered again in one pass.
        again = [
            index for index, record in enumerate(delivery["stems"])
            if record["valid"] and record["candidate_audio"]["audible"]
            and silent(rendered[jobs[index][0]])
        ]
        if again:
            second_render, failure = None, "no time left"
            if export_time() >= MINIMUM_EXPORT:
                second_render, failure = native.export(
                    project, snapshot, [jobs[index] for index in again], "EvaluatorRenderSilent",
                    home, evidence, duration + 1, export_time())
            result["render"]["rendered_again"] = {
                "routes": [jobs[index][1] for index in again], "failure": failure}
            if second_render is not None:
                rendered.update(second_render)

        agreeing = 0
        stems = {}
        for index, record in enumerate(delivery["stems"]):
            label = f"stem{index:02d}"
            path = rendered[label]
            entry = {"route": jobs[index][1], "rendered_again": index in again,
                     "native_audible": not silent(path)}
            if record["valid"]:
                measure = agreement.compare(output / "stems" / record["candidate"], path,
                                            record["reference_audio"]["duration"])
                entry.update(measure)
                entry["agrees"] = bool(entry["native_audible"] and measure["distance_db"] is not None
                                       and measure["distance_db"] <= STEM_AGREEMENT_DB)
                agreeing += entry["agrees"]
                for number, passage in enumerate(record["passages"]):
                    target = evidence / f"{label}-{number}-native.wav"
                    extract_passage(path, target, passage["start"], passage["duration"])
                    passage["native_path"] = str(target)
            stems[record["reference"]] = entry
        result["stems"] = stems

        timbre = score_delivery(delivery, evidence)
        delivery_score = agreeing / len(delivery["stems"])
        for record in delivery["stems"]:
            stems[record["reference"]]["timbre"] = round(record.get("timbre_score", 0.0), 4)
            stems[record["reference"]]["passages"] = record.get("passage_scores", [])
        weighted = STEM_WEIGHT * delivery_score + TIMBRE_WEIGHT * timbre
        result.update(agreeing_stems=agreeing, delivery_score=delivery_score, timbre_score=timbre,
                      weighted_score=weighted)

        verdict = overview_judge(OVERVIEW_PROMPT, OVERVIEW_SCHEMA, [str(overview)])
        result["overview"] = verdict
        if verdict.get("answer") != "YES":
            return result
        result["gate_passed"] = True
        result["reward"] = min(1.0, max(0.0, weighted))
        return result
    finally:
        shutil.rmtree(base, ignore_errors=True)
