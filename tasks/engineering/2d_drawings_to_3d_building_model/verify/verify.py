"""Validate and render the submission with the original Blender scripts."""

import json
import subprocess
import tempfile
from pathlib import Path
from ale_verify import judge as ale_judge, write
from rubric import CRITERION_VIEWS, _build_prompt_context, _load_config

OUTPUT = Path("/home/user/2d_drawings_to_3d_building_model/base/output")
REFERENCE = Path("assets/reference").resolve()
BLENDER = "/opt/blender-4.5.1/blender"


def zero(verification, reason):
    for index in range(1, len(CRITERION_VIEWS) + 1):
        verification[f"criterion_{index}"] = {"score": 0.0, "raw_value": {"reason": reason}}
    verification["overall"] = sum((item["score"] for item in verification.values())) / len(
        verification
    )
    write(verification)


def main():
    verification = {}
    obj, blend = (OUTPUT / "model.obj", OUTPUT / "model.blend")
    if not obj.is_file() or not blend.is_file():
        zero(verification, "missing OBJ or BLEND")
        return
    if any((path.is_file() and path.suffix.lower() == ".dwg" for path in OUTPUT.rglob("*"))):
        zero(verification, "forbidden DWG")
        return
    config = _load_config(REFERENCE / "eval_config.json")
    with tempfile.TemporaryDirectory(prefix="building-eval-") as tmp:
        candidate = Path(tmp)
        report = candidate / "native-report.json"
        common = [
            BLENDER,
            "--background",
            "--factory-startup",
            "--disable-autoexec",
            "--python-exit-code",
            "1",
        ]
        log_path = candidate / "blender.log"
        log = log_path.open("w")
        validated = subprocess.run(
            common
            + [
                "--python",
                "validate_native.py",
                "--",
                "--obj",
                str(obj),
                "--blend",
                str(blend),
                "--report",
                str(report),
            ],
            stdout=log,
            stderr=subprocess.STDOUT,
            text=True,
            timeout=300,
        )
        if not report.exists():
            log.flush()
            raise RuntimeError(
                f"Blender did not write native report: {log_path.read_text(errors='replace')[-2000:]}"
            )
        native = json.loads(report.read_text())
        if type(native.get("valid")) is not bool:
            raise RuntimeError("Blender native report is malformed")
        if validated.returncode:
            if native["valid"] is False and validated.returncode in (1, 2):
                zero(verification, "native geometry invalid or different from OBJ")
                return
            log.flush()
            raise RuntimeError(
                f"Blender native validation failed: {log_path.read_text(errors='replace')[-2000:]}"
            )
        if not native["valid"]:
            raise RuntimeError("Blender validation succeeded with invalid geometry")
        rendered = subprocess.run(
            common
            + [
                "--python",
                "render_human_views.py",
                "--",
                "--obj",
                str(obj),
                "--out",
                str(candidate),
                "--units",
                config.get("render_units", "mm"),
                "--source-up-axis",
                config.get("render_source_up_axis", "Z"),
                "--res",
                "1024",
                "--samples",
                "32",
            ],
            stdout=log,
            stderr=subprocess.STDOUT,
            text=True,
            timeout=1800,
        )
        if rendered.returncode:
            log.flush()
            raise RuntimeError(
                f"Blender rendering failed: {log_path.read_text(errors='replace')[-2000:]}"
            )
        log.close()
        reference = REFERENCE / "reference_renders_linux"
        for name in config["view_names"]:
            if (
                not (candidate / f"{name}.png").is_file()
                or not (reference / f"{name}.png").is_file()
            ):
                raise RuntimeError(f"Missing render {name}")
        for index, question in enumerate(config["judge_questions"], 1):
            names = list(CRITERION_VIEWS[question])
            files = [
                str(path)
                for name in names
                for path in (reference / f"{name}.png", candidate / f"{name}.png")
            ]
            context = _build_prompt_context(config["task_description"], names).replace(
                "Respond with ONLY YES or NO for each question.",
                "Choose YES or NO for each question.",
            )
            prompt = (
                context
                + f"\n\nQuestion {index}/{len(config['judge_questions'])}: {question}\n"
                + "Evidence files are ordered in reference, candidate pairs for each named view."
            )
            verification[f"criterion_{index}"] = {
                "score": {
                    "NO": {"score": 0, "description": "The criterion is not met."},
                    "YES": {"score": 1, "description": "The criterion is met."},
                }[
                    ale_judge(
                        "llm",
                        f"criterion_{index}",
                        prompt=prompt
                        + "\n\nChoices: "
                        + str(
                            {
                                "NO": {"score": 0, "description": "The criterion is not met."},
                                "YES": {"score": 1, "description": "The criterion is met."},
                            }
                        ),
                        files=files,
                        output_schema={
                            "type": "object",
                            "properties": {
                                "choice": {
                                    "enum": list(
                                        {
                                            "NO": {
                                                "score": 0,
                                                "description": "The criterion is not met.",
                                            },
                                            "YES": {
                                                "score": 1,
                                                "description": "The criterion is met.",
                                            },
                                        }
                                    )
                                },
                                "reasoning": {"type": "string"},
                            },
                            "required": ["choice", "reasoning"],
                        },
                    )["choice"]
                ]["score"]
            }
        verification["overall"] = sum((item["score"] for item in verification.values())) / len(
            verification
        )
        write(verification)


if __name__ == "__main__":
    main()
