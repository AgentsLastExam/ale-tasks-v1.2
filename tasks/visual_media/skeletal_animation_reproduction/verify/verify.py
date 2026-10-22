"""Adapt the released singing-character evaluator to an ALE Windows guest."""

import json
import os
import subprocess
import sys
import tempfile
from pathlib import Path
from ale_verify import judge as ale_judge, write
from _shared_eval import (
    compute_final_score,
    compute_local_metrics,
    evenly_spaced_positions,
    extract_reference_frames,
    reference_framing_targets,
    write_eval_bundle,
)

ROOT = Path(
    "C:\\Users\\User\\skeletal_animation_reproduction\\skeletal_animation_reproduction_singing_anime_character"
)
REFERENCE = Path("assets/reference").resolve()
BLENDER = Path("C:\\Program Files\\Blender Foundation\\Blender 5.0\\blender.exe")
BONES = {
    "pelvis",
    "spine",
    "chest",
    "neck",
    "head",
    "clavicle.L",
    "upper_arm.L",
    "lower_arm.L",
    "hand.L",
    "clavicle.R",
    "upper_arm.R",
    "lower_arm.R",
    "hand.R",
    "thigh.L",
    "shin.L",
    "foot.L",
    "thigh.R",
    "shin.R",
    "foot.R",
}
CONTEXT = "You are an expert animation and rigging judge. This is a body-motion reproduction task. Image 1 is the hidden clean reference video sampled into a contact sheet. Image 2 is the agent-submitted preview.mp4 sampled at matching normalized times. Image 3 is the evaluator replay rendered from final.blend. Image 4 shows pose-state triads with reference video pose, hidden GT pose, and candidate pose. Ignore material and lighting differences. Do not judge lip sync or facial expression. Focus only on: whether the preview video matches the reference body motion, whether the replay from the Blender file agrees with the submitted preview, and whether the skeleton states and poses look natural rather than broken or collapsed. Judge each question independently and choose YES or NO."
QUESTIONS = (
    "Does the submitted preview match the reference body motion well enough to pass?",
    "Does the replay rendered from final.blend agree with the submitted preview well enough to pass?",
    "Do the visible skeleton states and poses look natural and non-broken enough to pass?",
)


def llm_judge_configured():
    """Match the release's machine-score fallback when no Judge key exists."""
    path = os.environ.get('ALE_VERIFY_CONFIG_PATH')
    if not path:
        return False
    config = json.loads(Path(path).read_text(encoding='utf-8'))
    if not isinstance(config, dict):
        raise ValueError('Invalid ALE verification configuration')
    llm = config.get('llm')
    if llm is None:
        return False
    if not isinstance(llm, dict) or not isinstance(llm.get('api_key_env'), str) or not llm['api_key_env']:
        raise ValueError('Invalid ALE LLM Judge configuration')
    return bool(os.environ.get(llm['api_key_env']))


def visual_score(verification, hard, files):
    fallback = (
        sum(
            (
                float(hard[name])
                for name in (
                    "video_match_score",
                    "replay_consistency_score",
                    "minimal_skeleton_score",
                )
            )
        )
        / 3.0
    )
    if not llm_judge_configured():
        return (fallback, verification, False)
    try:
        visual = []
        for index, question in enumerate(QUESTIONS, 1):
            visual.append(
                {
                    "YES": {"score": 1.0, "description": "Yes."},
                    "NO": {"score": 0.0, "description": "No."},
                }[
                    ale_judge(
                        "llm",
                        f"visual_question_{index}",
                        prompt=f"{CONTEXT}\n\nQuestion {index}/3: {question}\nChoose YES or NO."
                        + "\n\nChoices: "
                        + str(
                            {
                                "YES": {"score": 1.0, "description": "Yes."},
                                "NO": {"score": 0.0, "description": "No."},
                            }
                        ),
                        files=files,
                        output_schema={
                            "type": "object",
                            "properties": {
                                "choice": {
                                    "enum": list(
                                        {
                                            "YES": {"score": 1.0, "description": "Yes."},
                                            "NO": {"score": 0.0, "description": "No."},
                                        }
                                    )
                                },
                                "reasoning": {"type": "string"},
                            },
                            "required": ["choice", "reasoning"],
                        },
                    )["choice"]
                ]["score"]
            )
    except Exception:
        print("Visual judge failed; using the v1.1 machine-score fallback.", file=sys.stderr)
        return (fallback, {}, True)
    return (sum(visual) / len(visual), verification, False)


def score(verification):
    submission = ROOT / 'output' / 'submission'
    blend, preview = submission / 'final.blend', submission / 'preview.mp4'
    if not blend.exists() or not preview.exists():
        return 0.0, verification, False
    config = json.loads((REFERENCE / 'evaluation_config.json').read_text(encoding='utf-8'))
    package = json.loads((REFERENCE / 'package.json').read_text(encoding='utf-8'))
    if {str(name) for name in package.get('required_bones', []) if str(name).strip()} - BONES:
        raise RuntimeError('Hidden required bones are not present in the visible task contract')
    with tempfile.TemporaryDirectory(prefix='ale-skeletal-') as directory:
        tmp = Path(directory)
        positions = evenly_spaced_positions(int(config.get('sample_count', 10)))
        clean_video = REFERENCE / 'reference_clean.mp4'
        reference_frames = extract_reference_frames(clean_video, positions, tmp / 'reference_frames')
        runtime_config = dict(config)
        runtime_config['reference_framing'] = reference_framing_targets(reference_frames)
        runtime_config['skeleton_package'] = package
        runtime_path = tmp / 'runtime_evaluation_config.json'
        runtime_path.write_text(json.dumps(runtime_config, ensure_ascii=False, indent=2), encoding='utf-8')
        result_dir = tmp / 'render'
        env = dict(os.environ, BLENDER_BINARY=str(BLENDER))
        try:
            subprocess.run([sys.executable, str(Path('remote_render_eval.py').resolve()), '--blend', str(blend), '--output-dir', str(result_dir), '--renderer-script', str(Path('blender_render_submission.py').resolve()), '--evaluation-config', str(runtime_path)], env=env, capture_output=True, timeout=1800)
        except subprocess.TimeoutExpired:
            return 0.0, verification, False
        report_path = result_dir / 'render_report.json'
        if not report_path.is_file():
            return 0.0, verification, False
        report = json.loads(report_path.read_text(encoding='utf-8'))
        if not report.get('validity_gate_passed', False):
            return 0.0, verification, False
        views = {name: [Path(path) for path in paths] for name, paths in report.get('view_paths', {}).items()}
        sample_positions = [float(item) for item in report.get('sample_positions', [])]
        if sample_positions != positions:
            reference_frames = extract_reference_frames(clean_video, sample_positions, tmp / 'reference_frames_updated')
        preview_frames = extract_reference_frames(preview, sample_positions, tmp / 'preview_frames', prefix='preview')
        pose_positions = [float(item.get('sample_position', 0.0)) for item in package.get('pose_states', [])]
        reference_poses = extract_reference_frames(clean_video, pose_positions, tmp / 'reference_pose_frames', prefix='reference_pose')
        pose_rows = []
        for index, pose in enumerate(package.get('pose_states', [])):
            candidate = next((item for item in report.get('pose_states', []) if item.get('name') == pose.get('name') and item.get('image_path')), None)
            if candidate is None or index >= len(reference_poses):
                continue
            pose_rows.append({'name': str(pose.get('name', f'pose_{index:02d}')), 'reference_pose': reference_poses[index], 'gt_pose': REFERENCE / str(pose.get('gt_pose_image', '')), 'candidate_pose': Path(str(candidate['image_path']))})
        hard = compute_local_metrics(reference_frame_paths=reference_frames, preview_frame_paths=preview_frames, replay_frame_paths=views.get('front', []), skeleton_package=package, package_root=REFERENCE, validity_payload=report)
        bundle = write_eval_bundle(output_dir=tmp / 'bundle', reference_frame_paths=reference_frames, preview_frame_paths=preview_frames, replay_frame_paths=views.get('front', []), pose_state_rows=pose_rows)
        files = [str(bundle[name].resolve()) for name in ('reference_sheet', 'preview_sheet', 'replay_sheet', 'pose_state_sheet')]
        soft_score, verification, judge_failed = visual_score(verification, hard, files)
        value = compute_final_score(validity_gate=bool(hard['validity_gate_passed']), video_match_score=float(hard['video_match_score']), replay_consistency_score=float(hard['replay_consistency_score']), minimal_skeleton_score=float(hard['minimal_skeleton_score']), vlm_score=soft_score)
        return value, verification, judge_failed


def write_score(verification, value, judge_failed):
    diagnostic = "Visual judge failed; used v1.1 machine-score fallback." if judge_failed else ""
    verification["v1_1_score"] = {"score": value, "diagnostic": diagnostic}
    verification["overall"] = verification["v1_1_score"]["score"]
    write(verification)


if __name__ == "__main__":
    verification = {}
    value, verification, judge_failed = score(verification)
    write_score(verification, value, judge_failed)
