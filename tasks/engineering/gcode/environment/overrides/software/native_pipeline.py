"""Replay a saved CAM project using original inputs and trusted native components.

Two steps, each in its own FreeCAD process. export_native opens the saved project and writes
its LinuxCNC program and operation rows. replay_native opens only the original blank.FCStd and
replays that program: rs274, the safety replay and the stock simulation. The replay never loads
the saved document, so code that runs while FreeCAD restores it can change only the program.
"""

import hashlib
import json
import math
from pathlib import Path
import time


# Time limits of the public preview, in seconds; a config may raise them (the evaluation does).
LIMITS = {
    "export_seconds": 900,
    "replay_seconds": 6300,
    "interpreter_seconds": 120,
    "safety_seconds": 5400,
    "stock_seconds": 300,
}
PROGRAM = "saved-project.ngc"
# A competent machinist's cutting parameters, generously bounded: a cutting motion needs the spindle
# turning, and its feed per tooth (the feed over rpm x flutes, or a G95 feed per revolution over
# flutes) may not exceed MAX_FEED_PER_TOOTH_D times the cutter's diameter. Honest programs stay
# under 0.06 D; a feed typed in mm/min where FreeCAD expects mm/s, 60 times too fast, gives about
# 1.6 D (3.2 mm a tooth on a 2 mm cutter).
MAX_FEED_PER_TOOTH_D = 0.2
EXPORT = "export.json"


def _canon_error(evidence_directory):
    """The interpreter's first CANON_ERROR record, for the delivery reason."""
    try:
        with (Path(evidence_directory) / "canonical.txt").open(errors="replace") as trace:
            for line in trace:
                if "CANON_ERROR(" in line:
                    return line.strip()[:500]
    except OSError:
        pass
    return "CANON_ERROR"


def _sha256(path):
    with Path(path).open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()


class CuttingParameters:
    """Require a swept clearance proof only on feeds that would be invalid under load."""

    def __init__(self, controllers):
        self.controllers = controllers
        self.report = {"feed_motions": 0, "clear_exemptions": 0, "tools": {},
                       "max_feed_per_tooth_d": MAX_FEED_PER_TOOTH_D, "violation": None}

    def check(self, motion, clearance):
        self.report["feed_motions"] += 1
        number = int(motion["tool"])
        tools = self.report["tools"]
        if str(number) not in tools:
            cutter = self.controllers[number].Tool
            tools[str(number)] = {
                "diameter_mm": float(cutter.Diameter.Value), "flutes": int(cutter.Flutes) or 1,
                "direction": {"Forward": 1, "Reverse": -1}[str(cutter.SpindleDirection)],
                "max_feed_per_tooth_mm": 0.0,
            }
        row = tools[str(number)]
        diameter, flutes = row["diameter_mm"], row["flutes"]
        rpm = float(motion["spindle_rpm"] or 0.0)
        problem = None
        if motion["spindle_direction"] == 0 or rpm <= 0:
            problem = "spindle is stopped"
        elif motion["spindle_direction"] != row["direction"]:
            problem = "spindle direction differs from the original tool"
        else:
            per_rev = motion["feed_mm_rev"]
            per_tooth = (per_rev if per_rev is not None else motion["feed_mm_min"] / rpm) / flutes
            if per_tooth > MAX_FEED_PER_TOOTH_D * diameter:
                problem = f"feed {per_tooth:g} mm/tooth exceeds {MAX_FEED_PER_TOOTH_D * diameter:g} mm/tooth"
            elif per_tooth > row["max_feed_per_tooth_mm"]:
                row.update(max_feed_per_tooth_mm=per_tooth, at_feed=motion["feed_mm_min"] or per_rev, at_rpm=rpm)
        if problem:
            status = clearance()["status"]
            if status == "clear":
                self.report["clear_exemptions"] += 1
                return
            from native_project import InvalidDelivery

            reason = f"Feed {self.report['feed_motions']}, tool {number}: {problem}; cutter clearance {status}"
            self.report["violation"] = reason
            raise InvalidDelivery(reason)


def export_native(project, library_root, work_dir, source_document):
    """Write work_dir/saved-project.ngc and work_dir/export.json from the saved project."""
    from native_project import InvalidDelivery, export_project

    began = time.monotonic()
    work_dir = Path(work_dir)
    work_dir.mkdir(parents=True, exist_ok=False)
    report = {"status": "unavailable"}
    try:
        report["project"] = export_project(project, library_root, work_dir / PROGRAM, source_document)
        report["status"] = "exported"
    except InvalidDelivery as error:
        report.update(status="invalid_delivery", score=0.0, error=str(error))
    except Exception as error:
        report.update(status="unavailable", error=f"{type(error).__name__}: {error}")
    finally:
        report["seconds"] = time.monotonic() - began
        (work_dir / EXPORT).write_text(json.dumps(report, indent=2))
    return report


def _exported_rows(exported, program, controllers):
    """The exported operation rows, checked against the program and the original controllers."""
    from native_project import InvalidDelivery

    if not isinstance(exported, dict) or exported.get("nc_sha256") != _sha256(program):
        raise RuntimeError("Exported program differs from its export report")
    rows = exported.get("operations")
    if not isinstance(rows, list) or not rows:
        raise InvalidDelivery("Export report lists no operation")
    mounting = {}
    for row in rows:
        number = row.get("tool") if isinstance(row, dict) else None
        overhang = row.get("holder_overhang_mm") if isinstance(row, dict) else None
        if (
            type(number) is not int
            or number not in controllers
            or row.get("original_tool_id") != controllers[number].OriginalToolId
            or type(overhang) not in (int, float)
            or not math.isfinite(overhang)
            or overhang < 0
        ):
            raise InvalidDelivery("Exported operation does not match an original tool")
        if number in mounting and mounting[number] != overhang:
            raise InvalidDelivery("One tool number has inconsistent mounting in saved operations")
        mounting[number] = float(overhang)
    return mounting


def replay_native(
    program,
    exported,
    source_document,
    library_root,
    work_dir,
    *,
    interpreter_runtime,
    collision_python,
    stock_binary,
    clearance_mm=5.0,
    safety_seconds=LIMITS["safety_seconds"],
    stock_seconds=LIMITS["stock_seconds"],
    interpreter_seconds=LIMITS["interpreter_seconds"],
    resolution_mm=0.1,
):
    """Replay an exported program against the original blank; writes work_dir/result.json."""
    import FreeCAD
    import FreeCADGui
    import Part

    from machine_setup import prepare_program
    from native_project import InvalidDelivery, check_reach
    from native_safety import SafetyReplay
    from native_stock import replay_stock
    from nc_motion import iter_motions
    from nc_replay import ReplayError, iter_events, replay
    from tool_library import original_shapes, register_library

    began = time.monotonic()
    work_dir = Path(work_dir)
    work_dir.mkdir(parents=True, exist_ok=False)
    report = {"status": "unavailable", "geometry_scored": False, "full_task_accepted": False}
    timings = report["timings"] = {}
    document = None
    try:
        report["project"] = exported
        register_library(library_root)
        FreeCADGui.activateWorkbench("CAMWorkbench")
        document = FreeCAD.openDocument(str(source_document))
        jobs = [
            obj for obj in document.Objects if hasattr(obj, "Tools") and hasattr(obj, "Operations")
        ]
        if len(jobs) != 1:
            raise RuntimeError("Original public package does not contain one native CAM job")
        job = jobs[0]
        controllers = {int(obj.ToolNumber): obj for obj in job.Tools.Group}
        mounting = _exported_rows(exported, program, controllers)
        for number, overhang in mounting.items():
            assembly = controllers[number].OriginalAssembly
            if assembly.Mount is None:
                if assembly.Holder is not None:
                    raise RuntimeError("Original holder requires its mounting control")
                if overhang != float(assembly.HolderOverhang.Value):
                    raise InvalidDelivery("Holder-free assembly overhang differs from its source")
            else:
                check_reach(number, original_shapes(controllers[number]), overhang,
                            float(assembly.Mount.Overhang.Value))
                assembly.Mount.Overhang = overhang
        document.recompute()
        target = Part.makeCompound([obj.Shape for obj in job.Model.Group])
        stock = job.Stock.Shape.copy()
        table = work_dir / "tools.tbl"
        table.write_text(
            "".join(
                f"T{number} P{index} D{float(controllers[number].Tool.Diameter.Value):.12g} Z0\n"
                for index, number in enumerate(sorted(mounting), 1)
            )
        )
        prepared = work_dir / "initialized.ngc"
        setup = prepare_program(
            program, prepared, stock_top_mm=stock.BoundBox.ZMax, clearance_mm=clearance_mm
        )
        report["setup"] = setup
        machine = work_dir / "machine.ini"
        machine.write_text("[TRAJ]\nLINEAR_UNITS = mm\n")
        phase = time.monotonic()
        try:
            canonical = replay(
                prepared,
                table,
                runtime_root=interpreter_runtime,
                work_root=work_dir,
                ini_file=machine,
                timeout=interpreter_seconds,
            )
        except ReplayError as error:
            # The interpreter rejecting the exported program is the program's fault, so it scores 0
            # (v1.1 raised an error): a CANON_ERROR record, or rs274's own report of the block it
            # refused, which always begins with "executing" (an invalid arc, word or number, an
            # unknown code, a tool missing from the table, an ABORT comment). Any other failure,
            # such as bubblewrap or a missing library, stays an evaluation error.
            message = str(error)
            if "CANON_ERROR" in message:
                reason = _canon_error(error.evidence_directory)
            elif message.startswith("executing\n"):
                reason = " | ".join(message.splitlines()[1:])[:500]
            else:
                raise
            raise InvalidDelivery(
                "LinuxCNC interpreter rejected the exported program: " + reason
            ) from error
        finally:
            timings["interpreter_seconds"] = time.monotonic() - phase
        report["canonical"] = canonical
        calibration = {number: (0, 0, 0) for number in (0, *mounting)}
        settings = {
            "initial_machine_mm": setup["initial_machine_mm"],
            "initial_tool": setup["initial_tool"],
            "tool_gauge_offsets_mm": calibration,
            "pocket_tools": {index: number for index, number in enumerate(sorted(mounting), 1)},
        }
        parameters = CuttingParameters(controllers)
        report["cutting"] = parameters.report
        safety = SafetyReplay(
            target,
            stock,
            controllers,
            check_feed=parameters.check,
            work_dir=work_dir,
            linear_tolerance_mm=0.001,
            time_limit_s=safety_seconds,
            collision_python=collision_python,
            surface_deflection_mm=0.01,
            **settings,
        )
        motions = iter_motions(
            iter_events(canonical["events_file"]),
            chord_error_mm=0.001,
            on_event=safety.on_event,
            **settings,
        )
        report["safety"] = safety.consume(motions)
        timings["safety_seconds"] = report["safety"]["elapsed_seconds"]
        if parameters.report["violation"]:
            raise InvalidDelivery("Unusable cutting parameters: " + parameters.report["violation"])
        if report["safety"]["status"] == "collision":
            report.update(status="invalid_delivery", score=0.0)
        elif report["safety"]["status"] == "clear":
            if report["safety"]["feed_count"] == 0:
                raise InvalidDelivery("Saved project contains no cutting motions")
            motions = iter_motions(
                iter_events(canonical["events_file"]), chord_error_mm=0.001, **settings
            )
            phase = time.monotonic()
            try:
                report["stock"] = replay_stock(
                    stock,
                    {number: controllers[number] for number in mounting},
                    motions,
                    work_dir / "replayed-stock.stl",
                    resolution_mm=resolution_mm,
                    tool_tolerance_mm=0.001,
                    native_binary=stock_binary,
                    library_root=library_root,
                    timeout_s=stock_seconds,
                )
            finally:
                timings["stock_seconds"] = time.monotonic() - phase
            if report["stock"]["motion_count"] != report["safety"]["motion_count"]:
                raise RuntimeError("Safety and stock replay consumed different motion counts")
            if report["stock"]["motions_sha256"] != report["safety"]["motions_sha256"]:
                raise RuntimeError("Safety and stock replay consumed different physical motions")
            report["status"] = "native_replay_complete"
        else:
            report["safety_receipt"] = report["safety"]["receipt_file"]
            failure = report["safety"].get("failure")
            if (
                failure is None
                and report["safety"].get("whole_path_checked") is True
                and report["safety"].get("tool_events_checked") is True
            ):
                # Every motion was replayed and some checks could not be proved safe: the program
                # itself is uncertifiable, which scores 0 (v1.1 raised an error). A replay that
                # stopped early (time budget, worker failure) stays unavailable.
                issues = report["safety"].get("first_issues") or [{}]
                raise InvalidDelivery(
                    f"Native safety could not certify {report['safety']['unavailable_check_count']}"
                    f" checks of the complete program; first: {issues[0].get('check')}"
                    f" {issues[0].get('component')} at motion {issues[0].get('motion')}:"
                    f" {issues[0].get('reason')}"
                )
            failure = failure or {}
            reason = failure.get("reason", "Complete native safety could not be established")
            report["error"] = f"Native safety unavailable: {reason}"
    except InvalidDelivery as error:
        report.update(status="invalid_delivery", score=0.0, error=str(error))
    except Exception as error:
        report.update(status="unavailable", error=f"{type(error).__name__}: {error}")
    finally:
        if document is not None:
            FreeCAD.closeDocument(document.Name)
        report["seconds"] = time.monotonic() - began
        (work_dir / "result.json").write_text(json.dumps(report, indent=2))
    return report
