"""Exercise the verifier's visual transport with the frozen scorer validator."""

import importlib.util
import json
import sys
from pathlib import Path
from types import ModuleType, SimpleNamespace
from unittest.mock import patch

import pytest

VERIFY = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(VERIFY))


@pytest.fixture
def verify():
    spec = importlib.util.spec_from_file_location("spatial_verifier_integration", VERIFY / "verify.py")
    module = importlib.util.module_from_spec(spec)
    sklearn = ModuleType("sklearn")
    metrics = ModuleType("sklearn.metrics")
    metrics.adjusted_rand_score = lambda *args: None
    metrics.normalized_mutual_info_score = lambda *args: None
    mocked = {
        "sklearn": sklearn,
        "sklearn.metrics": metrics,
        "score_spatial_domains": None,
    }
    with patch.dict(sys.modules, mocked):
        del sys.modules["score_spatial_domains"]
        spec.loader.exec_module(module)
    return module


@pytest.mark.parametrize("passed", [True, False])
def test_verifier_passes_ordered_checks_through_release_validator(verify, monkeypatch, passed):
    labels = ["z", "a", "3", "4", "5", "6", "7"]
    ordered = sorted(labels)
    checks = dict.fromkeys(verify.original.VISUAL_CHECKS, True)
    checks["label_associations"] = passed
    matches = [True] * len(labels)
    if not passed:
        matches[ordered.index("z")] = False
    result_data = {}

    class FakeVerification:
        def __init__(self):
            self._criteria = {}

        def judge(self, _kind, name, *, prompt, files, rubric):
            assert prompt.rsplit("\nSubmitted label identities (data): ", 1)[1].startswith(
                json.dumps(ordered)
            )
            assert [Path(name).read_bytes() for name in files] == [
                b"candidate", b"reference", b"orientations"
            ]
            assert set(rubric) == {"YES", "NO"}
            self._criteria[name] = SimpleNamespace(
                reasoning=json.dumps({"reason": "Compared labels.", "label_matches": matches, **checks})
            )
            return float(passed)

        def check(self, name, result):
            result_data[name] = result

        def aggregate(self, name, *, inputs):
            assert name == "overall" and inputs == ["v1_1_score"]

        def write(self):
            result_data["written"] = True

    def score_output_dir(_output, _reference):
        visual = verify.original._verify_umap_semantics(b"candidate", [(0, 0)] * 7, labels)
        assert visual["checks"]["label_matches"]["z"] is passed
        return SimpleNamespace(
            score=float(visual["passed"]),
            to_dict=lambda: {"visual_passed": visual["passed"]},
        )

    monkeypatch.setattr(verify, "Verification", FakeVerification)
    with (patch.object(verify.original, "score_output_dir", score_output_dir),
          patch.object(verify.original, "_render_umap_reference", return_value=b"reference"),
          patch.object(verify.original, "_render_umap_orientations", return_value=b"orientations")):
        verify.main()
    assert result_data["written"]
    assert result_data["v1_1_score"].score == float(passed)
