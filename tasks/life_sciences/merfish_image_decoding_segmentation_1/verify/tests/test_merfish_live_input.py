"""The v1.1 scorer consumes the solver's current codebook, not a frozen copy."""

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


scorer_spec = importlib.util.spec_from_file_location('merfish_scorer', VERIFY_DIR / 'score_merfish.py')
scorer = importlib.util.module_from_spec(scorer_spec)
with module_alias('merfish_scorer', scorer):
    scorer_spec.loader.exec_module(scorer)
spec = importlib.util.spec_from_file_location('merfish_verify', VERIFY_DIR / 'verify.py')
verify = importlib.util.module_from_spec(spec)
with module_alias('score_merfish', scorer):
    spec.loader.exec_module(verify)


def test_codebook_is_taken_from_solver_input(tmp_path, monkeypatch):
    output = tmp_path / 'output'
    reference = tmp_path / 'reference'
    codebook = tmp_path / 'input' / 'codebook.json'
    for directory in (output, reference, codebook.parent):
        directory.mkdir(parents=True, exist_ok=True)
    decoded = 'gene,x,y,is_exact,total_magnitude\nA,100,100,1,10\nA,101,100,1,10\nB,102,100,1,10\n'
    (output / 'decoded_transcripts.csv').write_text(decoded)
    (reference / 'benchmark_results.csv').write_text(decoded)
    (output / 'cell_by_gene.csv').write_text('cell_id,A,B\n1,2,1\n')
    (output / 'quality_metrics.json').write_text(json.dumps({
        'total_decoded_transcripts': 3, 'blank_rate': 0, 'exact_match_fraction': 1,
        'n_cells': 1, 'assigned_fraction': 1, 'mean_transcripts_per_cell': 3,
    }))
    Image.fromarray(np.ones((2048, 2048), dtype=np.uint8)).save(output / 'segmentation.tiff')
    codebook.write_text(json.dumps({'mappings': [{'target': 'A'}, {'target': 'B'}]}))
    monkeypatch.setattr(verify, 'OUTPUT', output)
    monkeypatch.setattr(verify, 'REFERENCE', reference)
    monkeypatch.setattr(verify, 'CODEBOOK', codebook)
    monkeypatch.setenv('ALE_VERIFICATION_PATH', str(tmp_path / 'verification.json'))
    monkeypatch.setenv('ALE_VERDICT_PATH', str(tmp_path / 'rewards.json'))

    def score():
        verify.main()
        return json.loads((tmp_path / 'rewards.json').read_text())['rewards']['overall']

    assert score() > 0.0
    codebook.write_text(json.dumps({'mappings': [{'target': 'A'}, {'target': 'C'}]}))
    assert score() == 0.0
    codebook.unlink()
    assert score() == 0.0
