"""Run the release's Blender gate and frame-by-frame mesh scorer in ALE."""
import asyncio
import os
import subprocess
import tempfile
from pathlib import Path

from ale_verify import CheckResult, Verification
from v11_eval import (
    FRAME_COUNT, FRAME_END, FRAME_START, _bbox_diagonal, _chamfer_distance,
    _frame_eval_points, _frame_name, _normalized_chamfer_score, _read_obj_mesh,
)

ROOT = Path(r'C:\Users\User\human_mesh_animation_reproduction\base')
OUTPUT = ROOT / 'output'
REFERENCE = Path('assets/reference/mesh_seq').resolve()


class LocalFiles:
    """Supply the original OBJ parser with its expected asynchronous file read."""
    async def read_file(self, path):
        return Path(path).read_bytes()


def count_objects(directory):
    try:
        if not directory.is_dir():
            return None
        return sum(path.is_file() and path.suffix.lower() == '.obj' for path in directory.iterdir())
    except OSError:
        return None


def blender_candidates():
    software = ROOT / 'software'
    return [
        *(os.environ.get(name, '').strip() for name in
          ('BLENDER_50_EXECUTABLE', 'BLENDER_43_EXECUTABLE', 'BLENDER_TASK_REMOTE_BLENDER')),
        r'C:\Program Files\Blender Foundation\Blender 5.0\blender.exe',
        r'C:\Program Files\Blender Foundation\Blender 4.3\blender.exe',
        r'C:\Program Files\Blender Foundation\Blender 4.3 LTS\blender.exe',
        r'D:\Blender\Blender 5.0\blender.exe',
        r'D:\Blender\Blender 4.3\blender.exe',
        str(software / 'Blender 5.0' / 'blender.exe'),
        str(software / 'Blender 4.3' / 'blender.exe'),
        str(software / 'blender.exe'),
    ]


def can_open_blend(blender, blend):
    with tempfile.TemporaryDirectory(prefix='ale-blend-check-') as directory:
        script = Path(directory) / 'check.py'
        script.write_text('print("BLEND_OPEN_CHECK_OK")', encoding='ascii')
        result = subprocess.run(
            [str(blender), '--background', '--factory-startup', '--disable-autoexec',
             str(blend), '--python-exit-code', '1', '--python', str(script)],
            capture_output=True, text=True, encoding='utf-8', errors='replace',
        )
    if result.returncode == 125 or any(
        line.startswith('BLEND_CHECK_ERROR:') for line in result.stdout.splitlines()
    ):
        raise RuntimeError(f'Blender validation could not run: {result.stdout[-1000:]} {result.stderr[-1000:]}')
    return (result.returncode == 0 and 'Read blend:' in result.stdout and
            any(line.strip() == 'BLEND_OPEN_CHECK_OK' for line in result.stdout.splitlines()))


async def score():
    layouts = [OUTPUT / 'submission', OUTPUT]
    selected = layouts[0]
    for path in layouts:
        if (path / 'final.blend').exists() or (path / 'mesh_seq').exists():
            selected = path
            break
    blend = selected / 'final.blend'
    sequence = selected / 'mesh_seq'
    try:
        blend_readable = blend.is_file() and blend.stat().st_size > 0
    except OSError:
        blend_readable = False
    if not blend_readable:
        return 0.0
    if count_objects(sequence) != FRAME_COUNT or count_objects(REFERENCE) != FRAME_COUNT:
        return 0.0
    blender = next((Path(path) for path in blender_candidates() if path and Path(path).exists()), None)
    if blender is None:
        raise RuntimeError('Blender is unavailable; submitted blend cannot be evaluated')
    if not can_open_blend(blender, blend):
        return 0.0
    files = LocalFiles()
    try:
        input_mesh = await _read_obj_mesh(files, str(ROOT / 'input' / 'character.obj'))
    except Exception:
        return 0.0
    normalization = _bbox_diagonal(input_mesh.vertices)
    if normalization <= 1e-9:
        return 0.0
    distances = []
    for frame in range(FRAME_START, FRAME_END + 1):
        name = _frame_name(frame)
        candidate = sequence / name
        reference = REFERENCE / name
        if not candidate.exists() or not reference.exists():
            return 0.0
        try:
            candidate_mesh = await _read_obj_mesh(files, str(candidate))
            reference_mesh = await _read_obj_mesh(files, str(reference))
        except Exception:
            return 0.0
        reference_points, _, _ = _frame_eval_points(reference_mesh, frame_number=frame)
        candidate_points, _, _ = _frame_eval_points(candidate_mesh, frame_number=frame)
        chamfer = _chamfer_distance(reference_points, candidate_points)
        if chamfer is None:
            return 0.0
        distances.append(float(chamfer / normalization))
    return _normalized_chamfer_score(float(sum(distances) / len(distances)))


def main():
    value = asyncio.run(score())
    verification = Verification()
    verification.check('v1_1_score', CheckResult(value))
    verification.aggregate('overall', inputs=['v1_1_score'])
    verification.write()


if __name__ == '__main__':
    main()
