"""Apply the unchanged v1.1 MPC scoring logic to the captured task files."""

from pathlib import Path
from ale_verify import write
from verify_outputs import verify

BASE = Path("/home/user/mpc_control_building_v1/base")


def main() -> None:
    result = verify(BASE / "output", BASE / "input", Path("assets/reference"))
    verification = {}
    verification["v1_1_score"] = {"score": result["score"], "raw_value": result}
    verification["overall"] = verification["v1_1_score"]["score"]
    write(verification)


if __name__ == "__main__":
    main()
