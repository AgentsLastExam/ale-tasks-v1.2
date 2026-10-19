"""Use the original v1.1 molecular-structure scorer."""

import contextlib
import tempfile
from pathlib import Path

from score_molecular_structure_plausibility import evaluate_files

from ale_verify import CheckResult, Verification

ROOT = Path("/home/user/molecular_structure_plausibility/base")


def main() -> None:
    score = 0.0
    # The v1.1 evaluator returns zero for missing inputs or evaluator failures.
    with (
        contextlib.suppress(Exception),
        tempfile.TemporaryDirectory(prefix="molecular_structure_eval_") as temp,
    ):
        snapshot = Path(temp)
        output = snapshot / "problematic_structures.txt"
        reference = snapshot / "answer_key.txt"
        inputs = snapshot / "xyz_files"
        inputs.mkdir()
        output.write_bytes((ROOT / "output/problematic_structures.txt").read_bytes())
        reference.write_bytes(Path("assets/answer_key.txt").read_bytes())
        for source in (ROOT / "input/xyz_files").iterdir():
            if source.name.endswith(".xyz"):
                (inputs / source.name).write_bytes(source.read_bytes())
        result = evaluate_files(
            output_file=output,
            reference_file=reference,
            input_xyz_dir=inputs,
        )
        score = float(result.get("score", 0.0))
    verification = Verification()
    verification.check("v1_1_score", CheckResult(score))
    verification.aggregate("overall", inputs=["v1_1_score"])
    verification.write()


if __name__ == "__main__":
    main()
