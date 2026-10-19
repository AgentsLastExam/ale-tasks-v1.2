"""Run the unchanged v1.1 silicon GW scorer on captured outputs."""
import sys
from pathlib import Path

from ale_verify import CheckResult, Verification

sys.path.insert(0, str(Path(__file__).parent / 'vendor'))
from tasks.physical_sciences._shared.materials_science._common import (  # noqa: E402
    SILICON_GW_BANDGAP_SPEC,
    verify_local_directories,
)


def main():
    result = verify_local_directories(
        SILICON_GW_BANDGAP_SPEC,
        agent_dir=Path('/home/user/computational_materials_science/base/output/silicon'),
        reference_dir=Path('assets/silicon'),
    )
    verification = Verification()
    verification.check('v1_1_score', CheckResult(result['score'], raw_value=result))
    verification.aggregate('overall', inputs=['v1_1_score'])
    verification.write()


if __name__ == '__main__':
    main()
