"""Apply the unchanged v1.1 metro evaluator to the captured VM-visible files."""
from pathlib import Path

from ale_verify import CheckResult, Verification
from scripts.score_outputs import score_output_bundle

BASE = Path('/home/user/abm_hangzhou_metro/base')


def main():
    result = score_output_bundle(output_dir=BASE / 'output', input_dir=BASE / 'input')
    verification = Verification()
    verification.check('v1_1_score', CheckResult(result.score, raw_value=result.to_dict()))
    verification.aggregate('overall', inputs=['v1_1_score'])
    verification.write()


if __name__ == '__main__':
    main()
