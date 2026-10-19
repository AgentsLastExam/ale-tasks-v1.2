"""The verifier must use the post-agent frame, as the v1.1 evaluator does."""

import importlib.util
import json
import sys
from contextlib import contextmanager
from pathlib import Path

import numpy as np
from PIL import Image


VERIFY_DIR = Path(__file__).resolve().parents[1]


@contextmanager
def module_alias(name, value):
    previous = sys.modules.get(name)
    sys.modules[name] = value
    try:
        yield
    finally:
        if previous is None:
            sys.modules.pop(name, None)
        else:
            sys.modules[name] = previous


scorer_spec = importlib.util.spec_from_file_location('cell_tracking_scorer', VERIFY_DIR / 'eval.py')
scorer = importlib.util.module_from_spec(scorer_spec)
with module_alias('cell_tracking_scorer', scorer):
    scorer_spec.loader.exec_module(scorer)
spec = importlib.util.spec_from_file_location('cell_tracking_verify', VERIFY_DIR / 'verify.py')
verify = importlib.util.module_from_spec(spec)
with module_alias('eval', scorer):
    spec.loader.exec_module(verify)


def test_frame_shape_is_taken_from_solver_input(tmp_path, monkeypatch):
    output = tmp_path / 'output'
    reference = tmp_path / 'reference'
    input0 = tmp_path / 'input' / 't000.tif'
    for directory in (output, reference / 'TRA', reference / 'SEG', input0.parent):
        directory.mkdir(parents=True, exist_ok=True)
    labels = np.array([[0, 1], [1, 0]], dtype=np.uint8)
    Image.fromarray(labels).save(input0)
    for frame in range(30):
        Image.fromarray(labels).save(output / f'mask{frame:03d}.tif')
        Image.fromarray(labels).save(reference / 'TRA' / f'man_track{frame:03d}.tif')
    Image.fromarray(labels).save(reference / 'SEG' / 'man_seg000.tif')
    (output / 'res_track.txt').write_text('1 0 29 0\n')
    (reference / 'TRA' / 'man_track.txt').write_text('1 0 29 0\n')
    monkeypatch.setattr(verify, 'OUTPUT', output)
    monkeypatch.setattr(verify, 'INPUT0', input0)
    monkeypatch.setattr(verify, 'REFERENCE', reference)
    monkeypatch.setenv('ALE_VERIFICATION_PATH', str(tmp_path / 'verification.json'))
    monkeypatch.setenv('ALE_VERDICT_PATH', str(tmp_path / 'rewards.json'))

    def score():
        verify.main()
        return json.loads((tmp_path / 'rewards.json').read_text())['rewards']['overall']

    assert score() == 1.0
    Image.fromarray(np.zeros((3, 3), dtype=np.uint8)).save(input0)
    assert score() == 0.0
    input0.unlink()
    assert score() == 0.0
