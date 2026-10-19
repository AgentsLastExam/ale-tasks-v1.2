"""Apply the frozen v1.1 Amber workflow evaluator to the artifact directory."""
from pathlib import Path

from ale_verify import CheckResult, Verification
from tasks.life_sciences.amber_three_stage_mmgbsa_workflow_instance_1.scripts.verify_submission import (
    REQUIRED_FILES,
    evaluate_output_bundle,
)

OUTPUT = Path('/home/user/amber_three_stage_mmgbsa_workflow_instance_1/base/output')
REFERENCE = Path('assets/FINAL_RESULTS_MMGBSA.dat')
RELOCATED_ROOT = '/home/user/amber_three_stage_mmgbsa_workflow_instance_1/base'
ORIGINAL_ROOT = '/media/user/data/agenthle/life_sciences/amber_three_stage_mmgbsa_workflow_instance_1/base'


def main():
    # The original evaluator lists only regular files at depth one.
    names = sorted(path.name for path in OUTPUT.iterdir() if path.is_file()) if OUTPUT.is_dir() else []
    bundle = {}
    for name in REQUIRED_FILES:
        try:
            text = (OUTPUT / name).read_bytes().decode('utf-8', errors='replace')
        except OSError:
            continue
        if text:
            # Let the original path-sensitive static parser recognize the staged
            # ALE inputs while keeping all other shell and scoring logic intact.
            bundle[name] = text.replace(RELOCATED_ROOT, ORIGINAL_ROOT) if name.endswith('.sh') else text
    hidden = REFERENCE.read_text(encoding='utf-8', errors='replace')
    result = evaluate_output_bundle(bundle, present_files=names, hidden_reference_text=hidden)
    verification = Verification()
    verification.check('v1_1_score', CheckResult(float(result['score']), raw_value=result))
    verification.aggregate('overall', inputs=['v1_1_score'])
    verification.write()


if __name__ == '__main__':
    main()
