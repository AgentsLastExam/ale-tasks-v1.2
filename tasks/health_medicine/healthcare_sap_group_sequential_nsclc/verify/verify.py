"""Apply the original v1.1 SAP output scorer."""
from pathlib import Path

from score_outputs import evaluate_output_bundle

from ale_verify import CheckResult, Verification

OUTPUT = Path('/home/user/healthcare_sap_group_sequential_nsclc/base/output')
REFERENCE = Path('assets/reference_values.json')


def main():
    try:
        output = {}
        if OUTPUT.is_dir():
            for path in OUTPUT.iterdir():
                if path.is_file() and not path.is_symlink():
                    # The v1.1 evaluator splits the find output into lines,
                    # strips each name, then reads that name from output/.
                    for line in path.name.splitlines():
                        name = line.strip()
                        if name:
                            output[name] = (OUTPUT / name).read_bytes()
        reference = REFERENCE.read_bytes()
    except Exception as exc:
        result = {'score': 0.0, 'error': str(exc)}
    else:
        result = evaluate_output_bundle(output_files=output, reference_values_bytes=reference)
    verification = Verification()
    verification.check('v1_1_score', CheckResult(float(result['score']), raw_value=result))
    verification.aggregate('overall', inputs=['v1_1_score'])
    verification.write()


if __name__ == '__main__':
    main()
