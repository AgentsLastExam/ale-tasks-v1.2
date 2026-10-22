"""Preserve v1.1's binary gates, hidden rerun and report precision judgment."""

from __future__ import annotations
import csv
import hashlib
import io
import json
import math
import os
import pwd
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path
import fitz
from ale_verify import judge as ale_judge, write

sys.path.insert(0, str(Path("vendor").resolve()))
from tasks.health_medicine.ltmle_targeted_bootstrap_simulation_study.scripts.score_outputs import (
    compare_summary_csv,
    validate_public_raw,
)
from tasks.health_medicine.ltmle_targeted_bootstrap_simulation_study.scripts.verify_hidden_smoke import (
    CONTRACT_VERSION,
    REQUIRED_SCRIPT_NAMES,
    _load_evaluator_contract,
    _prepare_r_library,
)

ROOT = Path("/home/user/ltmle_targeted_bootstrap_simulation_study/base")
OUTPUT = ROOT / "output"
ASSETS = Path("assets").resolve()
REFERENCE = ASSETS / "reference"
INPUT = ROOT / "input"
RSCRIPT = Path("restricted_rscript.sh").resolve()


def regular(path: Path) -> bool:
    return path.is_file() and not path.is_symlink()


def coverage_facts(summary_csv: str, scenarios: list[dict]) -> list[dict]:
    counts = {row['scenario']: int(row['replications']) for row in scenarios}
    facts = []
    for row in csv.DictReader(io.StringIO(summary_csv)):
        coverage = float(row['coverage'])
        replications = counts[row['scenario']]
        facts.append({
            'scenario': row['scenario'], 'method': row['method'],
            'replications': replications, 'coverage': coverage,
            'coverage_mcse': math.sqrt(coverage * (1 - coverage) / replications),
            'maximum_mcse': 0.5 / math.sqrt(replications),
        })
    return facts


def hidden_check() -> dict:
    if os.geteuid() != 0:
        raise RuntimeError('verification must run as root to restrict candidate R code')
    validated_contract = _load_evaluator_contract(INPUT, REFERENCE, REFERENCE)
    with tempfile.TemporaryDirectory(prefix='ltmle-runtime-probe-') as probe:
        _prepare_r_library(contract=validated_contract, copied_input_dir=INPUT,
                           eval_data_dir=Path(probe), rscript_binary='/opt/R/4.3.2/bin/Rscript')
    account = pwd.getpwnam('user')
    scratch = Path(tempfile.mkdtemp(prefix='ltmle-eval-', dir='/tmp'))
    os.chown(scratch, account.pw_uid, account.pw_gid)
    scratch.chmod(0o700)
    # The source verifier creates two 0700 temporary directories for the rerun.
    # Precreate these as the agent user while the verifier and gold stay as root.
    launcher = Path('vendor/tasks/health_medicine/ltmle_targeted_bootstrap_simulation_study/scripts/restricted_hidden.py').resolve()
    env = {'PATH': os.environ.get('PATH', '/usr/local/bin:/usr/bin:/bin'), 'HOME': '/root'}
    try:
        result = subprocess.run(
            [sys.executable, str(launcher), '--candidate-dir', str(OUTPUT),
             '--input-dir', str(INPUT), '--reference-dir', str(REFERENCE),
             '--positive-fixture-dir', str(REFERENCE), '--eval-data-dir', str(scratch),
             '--rscript-binary', str(RSCRIPT)],
            capture_output=True, text=True, timeout=2400, env=env, check=False,
        )
        try:
            payload = json.loads(result.stdout)
        except json.JSONDecodeError as exc:
            raise RuntimeError(f'hidden verifier emitted invalid JSON: {result.stderr[-1200:]}') from exc
        if result.returncode == 2 or payload.get('error_type') == 'evaluator':
            raise RuntimeError(f'hidden verifier infrastructure failure: {payload}')
        if result.returncode not in (0, 1):
            raise RuntimeError(f'hidden verifier terminated unexpectedly: {result.returncode} {payload}')
        return payload
    finally:
        shutil.rmtree(scratch, ignore_errors=True)


def report_evidence(pdf: bytes, evidence_dir: Path) -> list[str] | None:
    try:
        document = fitz.open(stream=pdf, filetype='pdf')
    except (fitz.FileDataError, fitz.EmptyFileError):
        return None
    texts, files = [], []
    with document:
        if document.needs_pass or not len(document):
            return None
        for page in document:
            text = page.get_text()
            texts.append(f'Page {page.number + 1}:\n{text}')
            if page.get_images() or not text.strip():
                scale = min(2, 1600 / max(page.rect.width, page.rect.height))
                path = evidence_dir / f'page-{page.number + 1}.png'
                path.write_bytes(page.get_pixmap(matrix=fitz.Matrix(scale, scale)).tobytes('png'))
                files.append(str(path))
    text_path = evidence_dir / 'report.txt'
    text_path.write_text('\n'.join(texts), encoding='utf-8')
    return [str(text_path), *files]


def main() -> None:
    verification = {}
    required_reference = [
        REFERENCE / n
        for n in (
            "evaluation_contract.json",
            "expected_summary.csv",
            "raw_results.csv",
            "public_raw_results.csv",
            "summary.csv",
            "fixture_smoke_plan.csv",
        )
    ]
    if not all((regular(path) for path in required_reference)):
        raise RuntimeError("LTMLE evaluator files are missing")
    required = [
        OUTPUT / n for n in (*REQUIRED_SCRIPT_NAMES, "raw_results.csv", "summary.csv", "report.pdf")
    ]
    if not all((path.exists() for path in required)):
        verification["v1_1_score"] = {
            "score": 0.0,
            "raw_value": {"reason": "missing candidate files"},
        }
        verification["overall"] = verification["v1_1_score"]["score"]
        write(verification)
        return
    contract = json.loads((REFERENCE / "evaluation_contract.json").read_bytes().decode("utf-8"))
    if contract.get("scientific_contract_version") != CONTRACT_VERSION:
        raise RuntimeError("LTMLE scientific contract v2 data is not staged")
    scripts = [(OUTPUT / name).read_bytes().decode("utf-8") for name in REQUIRED_SCRIPT_NAMES]
    if any((not text.strip() for text in scripts)):
        verification["v1_1_score"] = {
            "score": 0.0,
            "raw_value": {"reason": "empty candidate script"},
        }
        verification["overall"] = verification["v1_1_score"]["score"]
        write(verification)
        return
    summary = (OUTPUT / "summary.csv").read_bytes().decode("utf-8")
    if not summary.strip():
        verification["v1_1_score"] = {
            "score": 0.0,
            "raw_value": {"reason": "empty candidate summary"},
        }
        verification["overall"] = verification["v1_1_score"]["score"]
        write(verification)
        return
    if not (OUTPUT / "report.pdf").stat().st_size:
        verification["v1_1_score"] = {
            "score": 0.0,
            "raw_value": {"reason": "empty candidate report"},
        }
        verification["overall"] = verification["v1_1_score"]["score"]
        write(verification)
        return
    expected = (REFERENCE / "expected_summary.csv").read_bytes().decode("utf-8")
    public = contract["public_benchmark"]
    if hashlib.sha256(expected.encode()).hexdigest() != public["reference_sha256"]:
        raise RuntimeError("LTMLE public reference hash mismatch")
    raw = validate_public_raw(
        (OUTPUT / "raw_results.csv").read_bytes().decode("utf-8"), summary, contract
    )
    if not raw.passed:
        verification["v1_1_score"] = {
            "score": 0.0,
            "raw_value": {"reason": raw.reason, "details": raw.details},
        }
        verification["overall"] = verification["v1_1_score"]["score"]
        write(verification)
        return
    compared = compare_summary_csv(summary, expected, public, label="public_summary")
    if not compared.passed:
        verification["v1_1_score"] = {
            "score": 0.0,
            "raw_value": {"reason": compared.reason, "details": compared.details},
        }
        verification["overall"] = verification["v1_1_score"]["score"]
        write(verification)
        return
    hidden = hidden_check()
    if not hidden.get("passed"):
        verification["v1_1_score"] = {"score": 0.0, "raw_value": hidden}
        verification["overall"] = verification["v1_1_score"]["score"]
        write(verification)
        return
    with tempfile.TemporaryDirectory(prefix="ltmle-report-") as tmp:
        files = report_evidence((OUTPUT / "report.pdf").read_bytes(), Path(tmp))
        if files is None:
            verification["v1_1_score"] = {
                "score": 0.0,
                "raw_value": {"reason": "report PDF invalid or encrypted"},
            }
            verification["overall"] = verification["v1_1_score"]["score"]
            write(verification)
            return
        criterion = Path("criterion.txt").read_text(encoding="utf-8")
        prompt = (
            criterion
            + "\nVerified design/results:\n"
            + json.dumps(coverage_facts(summary, public["scenarios"]))
        )
        verification["v1_1_score"] = {
            "score": {
                "fail": {
                    "score": 0.0,
                    "description": "The report fails the stated precision criterion.",
                },
                "pass": {
                    "score": 1.0,
                    "description": "The report passes the stated precision criterion.",
                },
            }[
                ale_judge(
                    "llm",
                    "v1_1_score",
                    prompt=prompt
                    + "\n\nChoices: "
                    + str(
                        {
                            "fail": {
                                "score": 0.0,
                                "description": "The report fails the stated precision criterion.",
                            },
                            "pass": {
                                "score": 1.0,
                                "description": "The report passes the stated precision criterion.",
                            },
                        }
                    ),
                    files=files,
                    output_schema={
                        "type": "object",
                        "properties": {
                            "choice": {
                                "enum": list(
                                    {
                                        "fail": {
                                            "score": 0.0,
                                            "description": "The report fails the stated precision criterion.",
                                        },
                                        "pass": {
                                            "score": 1.0,
                                            "description": "The report passes the stated precision criterion.",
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
        verification["overall"] = verification["v1_1_score"]["score"]
        write(verification)


if __name__ == "__main__":
    main()
