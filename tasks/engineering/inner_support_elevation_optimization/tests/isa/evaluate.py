"""Evaluator steps that read the submission, run by verify.py as an unprivileged account under
/opt/ale-kratos/bin/python (numpy, Pillow, Kratos). Each writes one JSON record.

  evaluate.py check SUBMISSION OUT      deliverables present and readable, then the
                                        deterministic admissibility preflight of the family
  evaluate.py score SUBMISSION REPLAY DELIVERY OUT
                                        v1.1's rubric against the evaluator's replay, with
                                        the figures and memo at their proxies; writes the
                                        figure copies for the Judge to judge/ beside OUT
                                        (verify.py then applies the Judge, presentation.py)

SUBMISSION mirrors the Task's output/ directory (the declared artifacts only).
"""

import json
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE / "scripts"))
sys.path.insert(0, str(HERE))

import scoring  # noqa: E402

MODEL = "model_family_support_position"


def zero(reason, **details):
    return {"status": "zero", "reason": reason, **details}


def check(submission):
    """Everything that scores zero before any replay: v1.1 gives zero for a missing root
    deliverable, an invalid answer.json, a case without a supported raw table and a family that
    fails preflight, whatever the replay would find, so these need no replay."""
    submission = Path(submission)
    for name in scoring.ROOT_DELIVERABLES:
        path = submission / name
        if path.is_symlink() or not path.is_file():
            return zero("Missing original deliverable: " + name)
    try:
        scoring.read_answer((submission / "answer.json").read_bytes())
    except (ValueError, TypeError, KeyError) as error:
        return zero("Invalid answer schema", error=f"{type(error).__name__}: {error}")
    tables = {}
    for case in scoring.CASES:
        path, _ = scoring.find_raw_table(submission / MODEL, case)
        if path is None:
            return zero("Missing original deliverable: supported raw monitoring table for " + case)
        tables[case] = str(path.relative_to(submission))
    family = submission / MODEL
    for name in scoring.FAMILY_FILES:
        path = family / name
        if path.is_symlink() or not path.is_file():
            return zero(
                "source_violation",
                findings=[
                    {
                        "requirement": "native_interface.md: Required model inputs",
                        "submitted_feature": "family/" + name,
                        "reason": "Missing or unsafe supported native input",
                    }
                ],
            )
    import native_model_contract

    try:
        review = native_model_contract.validate_model(family)
    except (ValueError, KeyError, TypeError, IndexError) as error:
        return zero(
            "source_violation",
            findings=[
                {
                    "requirement": "model_definition.md: Deterministic admissibility",
                    "submitted_feature": "family.json / model.mdpa / Materials.json",
                    "reason": f"{type(error).__name__}: {error}",
                }
            ],
        )
    return {"status": "replay", "raw_tables": tables, "review": review}


def score(submission, replay_path, delivery_path, out):
    submission = Path(submission)
    replay = json.loads(Path(replay_path).read_text())
    delivered = json.loads(Path(delivery_path).read_text())
    observations = {
        case: json.loads(
            (Path(replay["cases"][case]["directory"]) / "independent_monitors.json").read_text()
        )
        for case in scoring.CASES
    }
    files = {name: (submission / name).read_bytes() for name in scoring.ROOT_DELIVERABLES}
    checks = {
        "native_results_agree": True,
        "raw_monitors_agree": True,
        "required_files_present": True,
        "findings": [],
    }
    for case in scoring.CASES:
        item = delivered["cases"].get(case, {})
        reason = (
            item.get("error", "Missing native result")
            if not item.get("native_result_read")
            else scoring.monitors_disagreement(item["observations"], observations[case])
        )
        if reason:
            checks["native_results_agree"] = False
            checks["findings"].append({"case": case, "native_error": reason})
        path, table = scoring.find_raw_table(submission / MODEL, case)
        if table is None:
            checks["required_files_present"] = False
            reason = "Missing supported raw monitoring table"
        else:
            reason = scoring.monitors_disagreement(table, observations[case])
        if reason:
            checks["raw_monitors_agree"] = False
            checks["findings"].append({"case": case, "raw_error": reason})
    magnitudes = {
        case: {name: row[name] for name in ("max_settlement_mm", "max_disp_mm")}
        for case, row in observations.items()
    }
    presentation = scoring.assess_presentation(files, magnitudes)
    presentation["judge_images"] = {
        name: f"judge/{file}"
        for name, file in scoring.judge_figures(
            files, presentation["images"], Path(out).parent / "judge"
        ).items()
    }
    presentation["images_fraction"] = sum(presentation["images"].values()) / len(
        presentation["images"]
    )
    checks.update({name: presentation[name] for name in ("images_fraction", "memo_fraction")})
    record = scoring.score_delivery(
        files["answer.json"], files["case_summary.csv"], magnitudes, checks
    )
    record.update(
        delivery_checks=checks,
        presentation_checks=presentation,
        replay_magnitudes_mm=magnitudes,
    )
    return record


if __name__ == "__main__":
    command, *arguments = sys.argv[1:]
    if command == "check":
        result = check(arguments[0])
    elif command == "score":
        result = score(*arguments[:4])
    else:
        raise SystemExit(f"unknown command {command}")
    Path(arguments[-1]).write_text(json.dumps(result, indent=2, allow_nan=False))
