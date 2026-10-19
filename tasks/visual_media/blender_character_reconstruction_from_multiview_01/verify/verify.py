"""Adapt the v1.1 Blender character evaluator to ALE's Windows guest."""
import json
import logging
import os
import subprocess
import tempfile
from pathlib import Path, PureWindowsPath

from ale_verify import CheckResult, Verification
from v11_score import _bbox_similarity, _blender_version_rank, _dedupe_paths, _geometry_similarity, _render_similarity

ROOT = Path(r'C:\Users\User\blender_character_reconstruction_from_multiview_01\base')
REFERENCE = Path('assets/reference').resolve()
TIMEOUT = 3600
LOGGER = logging.getLogger(__name__)


def resolve_blender():
    software = ROOT / 'software'
    candidates = [
        *(os.environ.get(name, '').strip() for name in ('BLENDER_TASK_REMOTE_BLENDER', 'BLENDER_501_EXECUTABLE')),
        r'C:\Softwares\Blender-5.0.1\blender.exe',
        r'C:\Program Files\Blender Foundation\Blender 5.0\blender.exe',
        r'C:\Program Files\Blender Foundation\Blender 5.1\blender.exe',
        r'D:\Blender\Blender 5.0\blender.exe',
        str(software / 'Blender 5.0.1' / 'blender.exe'),
        str(software / 'blender.exe'),
    ]
    for parent, pattern in [(Path(r'C:\Program Files\Blender Foundation'), '*'), (Path(r'C:\Softwares'), 'Blender-*'), (Path(r'D:\Blender'), 'Blender *')]:
        candidates.extend(str(path / 'blender.exe') for path in parent.glob(pattern))
    ranked = []
    for name in _dedupe_paths(candidates):
        if not Path(name).is_file():
            continue
        result = subprocess.run([name, '--version'], capture_output=True, text=True, errors='replace', timeout=120)
        version = next((line.strip() for line in (result.stdout + '\n' + result.stderr).splitlines() if line.strip().startswith('Blender ')), '')
        rank = _blender_version_rank(version)
        if rank is not None:
            ranked.append((rank, name))
    if not ranked:
        raise RuntimeError('No supported Blender 5.0 or 5.1 runtime')
    return min(enumerate(ranked), key=lambda item: (item[1][0], item[0]))[1][1]


def score():
    scale = json.loads((REFERENCE / 'scale_orientation_guide.json').read_text(encoding='utf-8'))
    views = json.loads((REFERENCE / 'validation_views.json').read_text(encoding='utf-8'))
    config = json.loads((REFERENCE / 'evaluation_config.json').read_text(encoding='utf-8'))
    submission = ROOT / 'output' / 'submission'
    required = {name: submission / name for name in ('final.blend', 'reconstructed_character.glb', 'reconstructed_character.obj', 'modeling_report.md')}
    if any(not path.is_file() or path.stat().st_size <= 0 for path in required.values()):
        return 0.0
    blender = resolve_blender()
    opened = subprocess.run([blender, '--background', '--factory-startup', str(required['final.blend']), '--python-expr', "print('BLEND_OPEN_CHECK_OK')"], capture_output=True, text=True, errors='replace', timeout=TIMEOUT)
    if 'BLEND_OPEN_CHECK_OK' not in opened.stdout + opened.stderr:
        return 0.0
    with tempfile.TemporaryDirectory(prefix='ale-character-') as directory:
        tmp = Path(directory)
        metrics_path = tmp / 'metrics.json'
        render_dir = tmp / 'renders'
        subprocess.run([blender, '--background', '--factory-startup', '--python', str(Path('blender_eval_submission.py').resolve()), '--', '--submission-obj', str(required['reconstructed_character.obj']), '--views-config', str(REFERENCE / 'validation_views.json'), '--output-json', str(metrics_path), '--render-dir', str(render_dir)], capture_output=True, timeout=TIMEOUT)
        expected = [PureWindowsPath(str(view['output_image_path'])).name for view in views.get('per_view_cameras', [])]
        if not metrics_path.is_file() or any(not (render_dir / name).is_file() for name in expected):
            return 0.0
        metrics = json.loads(metrics_path.read_text(encoding='utf-8'))
        if metrics.get('mesh_object_count', 0) <= 0 or metrics.get('vertex_count', 0) <= 0:
            return 0.0
        geometry = _geometry_similarity((REFERENCE / 'reconstructed_character.obj').read_bytes(), required['reconstructed_character.obj'].read_bytes(), int(config.get('geometry_downsample_limit', 6000)))
        bbox = _bbox_similarity(scale, metrics)
        similarities = [_render_similarity((REFERENCE / name).read_bytes(), (render_dir / name).read_bytes())['combined'] for name in expected]
        render = sum(similarities) / max(len(similarities), 1)
        weights = config['weights']
        return float(float(weights['geometry_score']) * geometry['score'] + float(weights['render_score']) * render + float(weights['bbox_score']) * bbox['score'])


def main():
    # The release catches all evaluator exceptions and records zero.
    try:
        result = score()
    except Exception:
        LOGGER.exception('Character evaluator failed; scoring zero, as in v1.1')
        result = 0.0
    verification = Verification()
    verification.check('v1_1_score', CheckResult(result))
    verification.aggregate('overall', inputs=['v1_1_score'])
    verification.write()


if __name__ == '__main__':
    main()
