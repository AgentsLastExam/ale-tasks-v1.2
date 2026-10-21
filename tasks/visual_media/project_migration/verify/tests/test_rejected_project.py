"""A rejected project keeps its score when diagnostic output is large."""

import importlib.util
import json
import sys
import xml.etree.ElementTree as ET
from pathlib import Path
from types import SimpleNamespace

import numpy as np
import soundfile as sf


VERIFY = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(VERIFY / "scripts"))


def load(path, name):
    spec = importlib.util.spec_from_file_location(name, path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def test_rejected_project_diagnostics(tmp_path, monkeypatch):
    evaluator = load(VERIFY / "scripts/evaluate_remote.py", "project_evaluator")
    verifier = load(VERIFY / "verify.py", "project_verifier")
    references = tmp_path / "references"
    references.mkdir()
    sf.write(references / "reference.wav", np.full(4410, 0.2), 44100)
    output = tmp_path / "output"
    project = output / "migrated_project"
    project.mkdir(parents=True)
    baseline = tmp_path / "baseline.ardour"
    candidate = project / "migrated_project.ardour"
    document = ET.Element("Session")
    routes = ET.SubElement(document, "Routes")
    ET.SubElement(routes, "Route", {"name": "Original"})
    ET.ElementTree(document).write(baseline)
    extra = ET.SubElement(routes, "Route", {"name": "Extra"})
    processor = ET.SubElement(extra, "Processor", {"active": "1"})
    ET.SubElement(processor, "OriginalCubasePlugin")
    monkeypatch.setattr(verifier, "OUTPUT", output)
    monkeypatch.setenv("ALE_VERIFICATION_PATH", str(tmp_path / "verification.json"))
    monkeypatch.setenv("ALE_VERDICT_PATH", str(tmp_path / "rewards.json"))

    for length in (10, 70000):
        processor.set("name", "Unavailable:" + "x" * length)
        ET.ElementTree(document).write(candidate)
        # The release evaluator reports a failed gate without invoking native
        # Ardour for this structurally invalid project.
        assessment = evaluator.evaluate_local(
            output, baseline, references, tmp_path / "evidence", native=False
        )
        assert assessment["gate_passed"] is False
        assert assessment["project"]["unresolved_active_plugins"]

        def run(command, **kwargs):
            target = Path(command[command.index("--evidence") + 1])
            (target / "assessment.json").write_text(json.dumps(assessment))
            return SimpleNamespace(returncode=0, stderr="")

        monkeypatch.setattr(verifier.subprocess, "run", run)
        verifier.main()
        verdict = json.loads((tmp_path / "rewards.json").read_text())
        record = json.loads((tmp_path / "verification.json").read_text())
        raw = next(c["raw_value"] for c in record["criteria"] if c["name"] == "v1_1_score")
        assert verdict["rewards"]["overall"] == 0.0
        if length == 10:
            assert len(json.dumps(assessment).encode()) < 65536
            assert raw == assessment
        else:
            assert len(json.dumps(assessment).encode()) > 65536
            assert raw == {"gate_passed": False, "diagnostics_truncated": True}
