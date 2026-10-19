"""Run the unchanged v1.1 materials-science scorer on captured outputs."""
import sys
from pathlib import Path

from ale_verify import CheckResult, Verification

sys.path.insert(0, str(Path(__file__).parent / 'vendor'))
from tasks.physical_sciences._shared.materials_science._common import (  # noqa: E402
    SILICON_BSE_ABSORPTION_SPEC,
    verify_local_directories,
)


def main():
    result = verify_local_directories(
        SILICON_BSE_ABSORPTION_SPEC,
        agent_dir=Path('/home/user/silicon_bse_absorption/base/output'),
        reference_dir=Path('assets/reference'),
    )
    verification = Verification()
    verification.check('v1_1_score', CheckResult(result['score'], raw_value=result))
    verification.aggregate('overall', inputs=['v1_1_score'])
    verification.write()


if __name__ == '__main__':
    main()
