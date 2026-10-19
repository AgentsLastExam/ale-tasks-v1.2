"""Run the unchanged v1.1 TCGA-LUAD scorer in a separate verifier."""

from pathlib import Path

from ale_verify import CheckResult, Verification
from score_outputs import REQUIRED_FILES, score_submission

OUTPUT = Path('/home/user/healthcare_tcga_luad_survival_kras/base/output')
REFERENCE = Path('assets/reference').resolve()


def main() -> None:
    outputs = {}
    missing = []
    for name in REQUIRED_FILES:
        path = OUTPUT / name
        if not path.exists():
            missing.append(name)
        else:
            outputs[name] = path.read_bytes()
    if missing:
        result = {'score': 0.0, 'reason': f'missing required files: {missing}'}
    else:
        reference_paths = [REFERENCE / 'reference_outputs/cohort.csv',
                           REFERENCE / 'reference_outputs/cox_results.json',
                           REFERENCE / 'evaluation_contract.json']
        for path in reference_paths:
            if not path.exists():
                raise RuntimeError(f'evaluator-controlled reference missing: {path}')
        report = score_submission(
            outputs,
            reference_cohort_csv=reference_paths[0].read_bytes(),
            reference_cox_json=reference_paths[1].read_bytes(),
            evaluation_contract_json=reference_paths[2].read_bytes(),
        )
        result = report.to_dict()
    verification = Verification()
    verification.check('v1_1_score', CheckResult(float(result['score']), raw_value=result))
    verification.aggregate('overall', inputs=['v1_1_score'])
    verification.write()


if __name__ == '__main__':
    main()
