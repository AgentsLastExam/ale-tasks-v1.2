"""Apply the unchanged v1.1 MPC scoring logic to the captured task files."""
from pathlib import Path

from ale_verify import CheckResult, Verification
from verify_outputs import verify

BASE = Path('/home/user/mpc_control_building_v1/base')


def main() -> None:
    result = verify(BASE / 'output', BASE / 'input', Path('assets/reference'))
    verification = Verification()
    verification.check('v1_1_score', CheckResult(result['score'], raw_value=result))
    verification.aggregate('overall', inputs=['v1_1_score'])
    verification.write()


if __name__ == '__main__':
    main()
