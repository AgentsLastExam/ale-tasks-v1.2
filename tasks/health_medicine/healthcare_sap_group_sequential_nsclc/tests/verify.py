"""Verify the NSCLC group-sequential SAP bundle in a separate verifier.

The eight deliverables are read from the collected output directory into private copies.
design.R (R 4.5.3 + gsDesign 3.9.0, in this image) recomputes the design the bundle declares;
sap_score.py scores the bundle and describes the points. The protocol is the verifier's own
copy (assets/protocol.json). One Judge call reviews SAP.md, the multiplicity text
and the plots. A separate static script review receives given inputs, independent
numerical facts and submitted outputs; it traces provenance rather than regrading numbers.
A failed Judge call raises, so the verification ends in an error rather than a score.
"""

import json
import math
import subprocess
import sys
import tempfile
from pathlib import Path

from orbit_verify import judge, write

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
from sap_score import REQUIRED, score  # noqa: E402
from script_review import SCHEMA as SCRIPT_SCHEMA  # noqa: E402

OUTPUT = Path("/media/user/data/agenthle/health_medicine/healthcare_sap_group_sequential_nsclc/base/output")
MAX_FILE_BYTES = 64 * 1024 * 1024


def read_outputs() -> dict[str, bytes]:
    files = {}
    for name in REQUIRED:
        path = OUTPUT / name
        try:
            if path.is_file() and not path.is_symlink() and path.stat().st_size <= MAX_FILE_BYTES:
                files[name] = path.read_bytes()
        except OSError:
            pass  # an unreadable deliverable counts as missing
    return files


def design(request: dict) -> dict:
    with tempfile.TemporaryDirectory(prefix="sap-design-") as tmp:
        path = Path(tmp) / "request.json"
        path.write_text(json.dumps(request))
        done = subprocess.run(["Rscript", "--vanilla", str(HERE / "design.R"), str(path),
                               str(HERE / "assets" / "protocol.json")],
                              capture_output=True, text=True, timeout=600, check=False)
    if done.returncode != 0:
        raise RuntimeError(f"design.R failed: {done.stderr[-2000:]}")
    return json.loads(done.stdout)


def finite(value):
    """JSON-safe copy: non-finite numbers become strings (write() refuses NaN and infinity)."""
    if isinstance(value, float) and not math.isfinite(value):
        return str(value)
    if isinstance(value, dict):
        return {str(k): finite(v) for k, v in value.items()}
    if isinstance(value, (list, tuple)):
        return [finite(v) for v in value]
    return value


def main() -> None:
    files = read_outputs()
    with tempfile.TemporaryDirectory(prefix="sap-verify-") as tmp:

        def review(prompt: str, schema: dict, attachments: dict[str, bytes]) -> dict:
            paths = []
            for name, raw in attachments.items():
                path = Path(tmp) / name
                path.write_bytes(raw)
                paths.append(str(path))
            name = "script_review" if schema == SCRIPT_SCHEMA else "sap_review"
            return judge("llm", name, prompt=prompt, output_schema=schema, files=paths)

        result = score(files, design, review)
    write(finite(result))


main()
