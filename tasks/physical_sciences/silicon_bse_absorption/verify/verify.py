"""Run the unchanged v1.1 materials-science scorer on captured outputs."""

import sys
from pathlib import Path
from ale_verify import write

sys.path.insert(0, str(Path(__file__).parent / "vendor"))
from tasks.physical_sciences._shared.materials_science._common import (
    SILICON_BSE_ABSORPTION_SPEC,
    verify_local_directories,
)


def main():
    result = verify_local_directories(
        SILICON_BSE_ABSORPTION_SPEC,
        agent_dir=Path("/home/user/silicon_bse_absorption/base/output"),
        reference_dir=Path("assets/reference"),
    )
    verification = {}
    verification["v1_1_score"] = {"score": result["score"], "raw_value": result}
    verification["overall"] = verification["v1_1_score"]["score"]
    write(verification)


if __name__ == "__main__":
    main()
