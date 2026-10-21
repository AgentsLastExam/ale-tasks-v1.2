"""Keep v1.1 scoring when a candidate makes its diagnostic very long."""

import importlib.util
import json
import sys
from pathlib import Path

VERIFY_DIR = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(VERIFY_DIR))
spec = importlib.util.spec_from_file_location("tcga_brca_verify", VERIFY_DIR / "verify.py")
verify = importlib.util.module_from_spec(spec)
spec.loader.exec_module(verify)


def run_case(tmp_path, monkeypatch, gene):
    output = tmp_path / "output"
    reference = tmp_path / "reference"
    output.mkdir()
    reference.mkdir()
    for name in verify.REQUIRED_FILES:
        (output / name).write_bytes(b"")
    (output / "deg_results_significant.csv").write_text(
        "gene,mean_tumor,mean_normal,log2FC,t_statistic,pvalue,padj\n"
        + gene + ",1,1,0,1,0.5,0.5\n"
    )
    (reference / "truth_breast_degs.csv").write_text("gene,expected_direction\nA,up\n")
    (reference / "deg_results_all.csv").write_bytes(b"")
    outputs = {name: (output / name).read_bytes() for name in verify.REQUIRED_FILES}
    original = verify.score_submission(
        outputs,
        reference_truth_csv=(reference / "truth_breast_degs.csv").read_bytes(),
        gold_deg_results_all_csv=b"",
    )
    monkeypatch.setattr(verify, "OUTPUT", output)
    monkeypatch.setattr(verify, "REFERENCE", reference)
    monkeypatch.setenv("ALE_VERIFICATION_PATH", str(tmp_path / "verification.json"))
    monkeypatch.setenv("ALE_VERDICT_PATH", str(tmp_path / "rewards.json"))
    verify.main()
    reward = json.loads((tmp_path / "rewards.json").read_text())["rewards"]["overall"]
    record = json.loads((tmp_path / "verification.json").read_text())
    return original, reward, record


def test_normal_failure_keeps_reason(tmp_path, monkeypatch):
    original, reward, record = run_case(tmp_path, monkeypatch, "GENE")
    assert original.score == reward == 0.0
    assert "GENE" in json.dumps(record)
    assert "diagnostics_truncated" not in json.dumps(record)


def test_long_gene_keeps_original_score(tmp_path, monkeypatch):
    gene = "A" * 70_000
    original, reward, record = run_case(tmp_path, monkeypatch, gene)
    assert original.score == reward == 0.0
    assert any(gene in failure for failure in original.failures)
    assert '"diagnostics_truncated": true' in json.dumps(record)
