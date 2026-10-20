"""Exercise the spatial adapter with a configured Judge and synthetic blank images.

Set ALE_VERIFY_CONFIG_PATH and the key variable named by that configuration.
Requires Pillow, scikit-learn and the ALE verification package. This makes one
real Judge request; it does not use task assets or test real plot semantics.
"""
import importlib.util
import io
import json
import os
import sys
import tempfile
from pathlib import Path

from PIL import Image

repo = Path(__file__).resolve().parents[3]
verify = repo / 'tasks/life_sciences/spatial_transcriptomics_spatial_domain_identification/verify'
sys.path.insert(0, str(verify))
spec = importlib.util.spec_from_file_location('spatial_live_adapter', verify / 'verify.py')
adapter = importlib.util.module_from_spec(spec)
spec.loader.exec_module(adapter)
original = adapter.original

buffer = io.BytesIO()
Image.new('RGB', (128, 128), 'white').save(buffer, format='PNG')
png = buffer.getvalue()
labels = [f'{i}' + 'x' * 300 for i in range(7)]
coordinates = [(float(i), float(i % 3)) for i in range(7)]
original._render_umap_reference = lambda *_args: png
original._render_umap_orientations = lambda *_args: png
captured = {}


def synthetic_score(*_args):
    visual = original._verify_umap_semantics(png, coordinates, labels)
    captured.update(visual)
    return original.ScoreResult(score=0, passed=False, reason='synthetic blank input',
                                visual_verification=visual)


original.score_output_dir = synthetic_score
with tempfile.TemporaryDirectory(prefix='spatial-compact-live-') as directory:
    root = Path(directory)
    os.environ['ALE_VERIFICATION_PATH'] = str(root / 'verification.json')
    os.environ['ALE_VERDICT_PATH'] = str(root / 'verdict.json')
    adapter.main()
    checks = captured['checks']
    matches = list(checks['label_matches'].values())
    if captured['passed'] or len(matches) != 7 or any(matches):
        raise AssertionError('Blank synthetic images should not identify any labels')
    print(json.dumps({'passed': captured['passed'], 'matches': matches,
                      'checks': {name: checks[name] for name in original.VISUAL_CHECKS}}))
