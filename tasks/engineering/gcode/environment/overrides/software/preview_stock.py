"""Replay a saved CAM project against public inputs without loading reference answers.

FreeCAD exports the saved project in one process and replays the exported program against the
original blank in another (native_pipeline.py). The time limits, in seconds, are those of
native_pipeline.LIMITS unless the config raises them: export, the replay process as a whole,
and within it rs274, the safety replay and the stock simulation. A step that runs out of time
leaves the replay unavailable, not a rejected delivery.
"""

import argparse
import json
import os
from pathlib import Path
import shutil
import signal
import subprocess

from native_pipeline import EXPORT, LIMITS


def run_freecad(config, request, output, name, timeout):
    request_path = output / f"{name}-request.json"
    request_path.write_text(json.dumps(request, indent=2))
    environment = {**os.environ, "ALE_CAM_PREVIEW_REQUEST": str(request_path)}
    command = [
        config["freecad"],
        "-u",
        str(output / f"{name}-freecad.cfg"),
        str(Path(__file__).with_name("preview_stock.FCMacro")),
    ]
    if not environment.get("DISPLAY"):
        display_runner = shutil.which("xvfb-run")
        if display_runner is None:
            raise RuntimeError("A display or xvfb-run is required by the native CAM exporter")
        command = [display_runner, "-a", *command]
    with (output / f"{name}.log").open("w") as log:
        process = subprocess.Popen(
            command, env=environment, stdout=log, stderr=subprocess.STDOUT,
            stdin=subprocess.DEVNULL, start_new_session=True,
        )
        try:
            return process.wait(timeout=timeout)
        except subprocess.TimeoutExpired:
            # FreeCAD runs under xvfb-run: end the whole process group, not only xvfb-run.
            os.killpg(process.pid, signal.SIGKILL)
            process.wait()
            return None


def timed_out(name, seconds, output):
    print(
        json.dumps(
            {
                "status": "unavailable",
                "result": None,
                "error": f"The {name} step ran out of its {seconds:g} s; inspect {output}",
            }
        )
    )
    return 1


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "source", type=Path, help="the saved project, or an export directory with --phase replay"
    )
    parser.add_argument("output", type=Path)
    parser.add_argument("--config", type=Path, default=os.environ.get("ALE_CAM_PREVIEW_CONFIG"))
    parser.add_argument("--phase", choices=("all", "export", "replay"), default="all")
    args = parser.parse_args()
    if args.config is None:
        parser.error("The environment must provide ALE_CAM_PREVIEW_CONFIG or --config")
    config = json.loads(args.config.read_text())
    limits = {name: float(config.get(name, value)) for name, value in LIMITS.items()}
    output = args.output.resolve()
    output.mkdir(parents=True, exist_ok=False)
    if args.phase == "replay":
        export_dir = args.source.resolve(strict=True)
    else:
        export_dir = output / "export"
        code = run_freecad(
            config,
            {
                "phase": "export",
                "project": str(args.source.resolve()),
                "source_document": config["source_document"],
                "library_root": config["library_root"],
                "work_dir": str(export_dir),
            },
            output,
            "export",
            limits["export_seconds"],
        )
        if code is None:
            return timed_out("export", limits["export_seconds"], output / "export.log")
        if not (export_dir / EXPORT).exists():
            raise RuntimeError(f"Native CAM export failed; inspect {output / 'export.log'}")
        exported = json.loads((export_dir / EXPORT).read_text())
        if args.phase == "export" or exported["status"] != "exported":
            print(
                json.dumps(
                    {
                        "status": exported["status"],
                        "result": str(export_dir / EXPORT),
                        "error": exported.get("error"),
                    },
                    ensure_ascii=False,
                )
            )
            if exported["status"] == "exported" and code == 0:
                return 0
            return 2 if exported["status"] == "invalid_delivery" else 1
    replay_dir = output / "replay"
    code = run_freecad(
        config,
        {
            "phase": "replay",
            "exported": str(export_dir),
            "work_dir": str(replay_dir),
            "source_document": config["source_document"],
            "library_root": config["library_root"],
            "interpreter_runtime": config["interpreter_runtime"],
            "collision_python": config["collision_python"],
            "stock_binary": config["stock_binary"],
            "interpreter_seconds": limits["interpreter_seconds"],
            "safety_seconds": limits["safety_seconds"],
            "stock_seconds": limits["stock_seconds"],
        },
        output,
        "replay",
        limits["replay_seconds"],
    )
    if code is None:
        return timed_out("replay", limits["replay_seconds"], output / "replay.log")
    result_path = replay_dir / "result.json"
    if not result_path.exists():
        raise RuntimeError(f"Native CAM preview failed; inspect {output / 'replay.log'}")
    result = json.loads(result_path.read_text())
    summary = {
        "status": result["status"],
        "result": str(result_path),
        "stock": result.get("stock", {}).get("output"),
        "error": result.get("error"),
        "safety_receipt": result.get("safety_receipt"),
        "timings": result.get("timings"),
    }
    print(json.dumps(summary, ensure_ascii=False))
    if result["status"] == "native_replay_complete" and code == 0:
        return 0
    return 2 if result["status"] == "invalid_delivery" else 1


if __name__ == "__main__":
    raise SystemExit(main())
