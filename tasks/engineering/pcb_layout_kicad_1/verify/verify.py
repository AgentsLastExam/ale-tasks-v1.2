"""Run the original KiCad DRC and structural PCB evaluator."""

import subprocess
import tempfile
from pathlib import Path
from ale_verify import write
from score_outputs import score_from_text

OUTPUT = Path("C:\\Users\\User\\pcb_layout_kicad_1\\base\\output")
CANDIDATES = (
    "C:\\Users\\User\\AppData\\Local\\Programs\\KiCad\\10.0\\bin\\kicad-cli.exe",
    "C:\\Softwares\\KiCad\\10.0\\bin\\kicad-cli.exe",
    "C:\\Program Files\\KiCad\\10.0\\bin\\kicad-cli.exe",
    "C:\\Users\\User\\AppData\\Local\\Programs\\KiCad\\9.0\\bin\\kicad-cli.exe",
    "C:\\Softwares\\KiCad\\9.0\\bin\\kicad-cli.exe",
    "C:\\Program Files\\KiCad\\9.0\\bin\\kicad-cli.exe",
    "C:\\Softwares\\KiCad\\8.0\\bin\\kicad-cli.exe",
    "C:\\Program Files\\KiCad\\8.0\\bin\\kicad-cli.exe",
)


def main():
    pcb = OUTPUT / "mini_encabulator.kicad_pcb"
    if not pcb.exists():
        pcb = next(OUTPUT.glob("*.kicad_pcb"), None)
    try:
        pcb_bytes = pcb.read_bytes() if pcb else None
    except Exception:
        pcb_bytes = None
    if pcb_bytes is None:
        result = {"score": 0.0, "reason": "missing or unreadable PCB"}
    else:
        pcb_text = pcb_bytes.decode("utf-8", errors="replace")
        with tempfile.TemporaryDirectory(prefix="pcb_layout_kicad_1_") as temp:
            target = Path(temp) / "submission.kicad_pcb"
            report = Path(temp) / "drc_report.json"
            cli = next(
                (candidate for candidate in CANDIDATES if Path(candidate).is_file()), "kicad-cli"
            )
            try:
                target.write_bytes(pcb.read_bytes())
                command = [
                    cli,
                    "pcb",
                    "drc",
                    "--format",
                    "json",
                    "--severity-all",
                    "--severity-exclusions",
                    "--output",
                    str(report),
                    str(target),
                ]
                completed = subprocess.run(
                    command,
                    capture_output=True,
                    text=True,
                    timeout=500,
                    encoding="utf-8",
                    errors="replace",
                )
                if completed.returncode:
                    reason = completed.stderr.strip() or f"kicad-cli exited {completed.returncode}"
                    drc_json = None
                else:
                    reason = None
                    try:
                        drc_json = report.read_bytes().decode("utf-8")
                    except Exception as error:
                        drc_json = None
                        reason = f"failed to read DRC JSON: {error}"
            except Exception as error:
                drc_json, reason = (None, str(error))
            result = score_from_text(
                pcb_text,
                drc_json_text=drc_json,
                drc_unavailable_reason=reason,
                allow_structural_fallback=False,
            )
    verification = {}
    verification["v1_1_score"] = {"score": float(result["score"]), "raw_value": result}
    verification["overall"] = verification["v1_1_score"]["score"]
    write(verification)


if __name__ == "__main__":
    main()
