"""Run the v1.1 UV renderer and hard scorer; route its visual questions to ALE."""
import importlib
import sys
import tempfile
import types
from pathlib import Path
from types import SimpleNamespace

from ale_verify import CheckResult, Verification


# The release's two scorer modules are copied unchanged. Substitute only the
# original framework's binary-question transport, keeping its image sheet and
# all three prompts in the original order.
evaluation = types.ModuleType('tasks.utils.evaluation')
for name in ('tasks', 'tasks.utils'):
    package = types.ModuleType(name)
    package.__path__ = []
    sys.modules[name] = package
sys.modules['tasks.utils.evaluation'] = evaluation
evaluation.judge_config = lambda: {'api_key': 'ale-verification-gateway'}
evaluation.resolve_llm_judge_model = lambda: None
evaluation.llm_vision_binary_questions_sync = None
hard = importlib.import_module('remote_hard_eval')
soft = importlib.import_module('local_soft_eval')

ROOT = Path(r'C:\Users\User\uv_reproduction\uv_reproduction_anime_singing_girl')
SUBMISSION = ROOT / 'output' / 'submission'
REFERENCE = Path('assets/reference').resolve()
RUBRIC = {
    'NO': {'score': 0.0, 'description': 'The requested criterion is not satisfied.'},
    'YES': {'score': 1.0, 'description': 'The requested criterion is satisfied.'},
}


def candidate_material(obj, expected):
    """Match the release's declared-material-first, OBJ-mtllib fallback."""
    if expected.exists():
        return expected
    try:
        for line in obj.read_text(encoding='utf-8').splitlines():
            if line.startswith('mtllib '):
                candidate = obj.parent / line.split(None, 1)[1].strip()
                if candidate.exists():
                    return candidate
    except Exception:
        pass
    return expected


def main():
    verification = Verification()
    obj = SUBMISSION / 'singing.obj'
    score = 0.0
    if obj.exists():
        with tempfile.TemporaryDirectory(prefix='uv-v11-') as directory:
            report = Path(directory) / 'hard_eval_report.json'
            args = SimpleNamespace(
                reference_obj=str(REFERENCE / 'objects' / 'singing.obj'),
                candidate_obj=str(obj),
                candidate_mtl=str(candidate_material(obj, SUBMISSION / 'material.mtl')),
                candidate_texture_dir=str(SUBMISSION / 'textures'),
                renderer_script=str(Path('blender_render_material_views.py').resolve()),
                blender_binary=hard.DEFAULT_BLENDER,
                reference_images_dir=str(REFERENCE / 'images'),
                requires_uv='1', requires_mtl='1', requires_basecolor_texture='1',
                requires_color_match_gate='1', color_match_gate_threshold=0.9,
            )
            result = hard._eval_single(args, report)
            hard_score = float(result.get('score', 0.0))
            gate = (result.get('metrics') or {}).get('gate') or {}
            pairs = result.get('frame_pairs', [])

            def ask(*, prompt_context, questions, image_bytes_list, **_kwargs):
                image_paths = []
                for index, content in enumerate(image_bytes_list):
                    image = Path(directory) / f'visual_{index:02d}.png'
                    image.write_bytes(content)
                    image_paths.append(str(image))
                scores = []
                for index, question in enumerate(questions, 1):
                    prompt = (f'{prompt_context.strip()}\n\nQuestion {index}/{len(questions)}: '
                              f'{question}\nChoose YES or NO.')
                    scores.append(verification.judge('llm', f'visual_{index:02d}',
                                                     prompt=prompt, files=image_paths,
                                                     rubric=RUBRIC))
                return {'final_score': sum(scores) / len(scores)}

            evaluation.llm_vision_binary_questions_sync = ask
            # local_soft_eval imported the original transport symbol directly.
            soft.llm_vision_binary_questions_sync = ask
            soft_score = soft.run_local_soft_eval(pairs)
            score = hard_score if gate and not all(bool(value) for value in gate.values()) else (
                0.3 * hard_score + 0.7 * soft_score)
    verification.check('v1_1_score', CheckResult(score))
    verification.aggregate('overall', inputs=['v1_1_score'])
    verification.write()


if __name__ == '__main__':
    main()
