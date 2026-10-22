"""Apply the original v1.1 SAP output scorer."""

from pathlib import Path
from score_outputs import evaluate_output_bundle
from ale_verify import write

OUTPUT = Path("/home/user/healthcare_sap_group_sequential_nsclc/base/output")
REFERENCE = Path("assets/reference_values.json")


def main():
    try:
        output = {}
        if OUTPUT.is_dir():
            for path in OUTPUT.iterdir():
                if path.is_file() and (not path.is_symlink()):
                    for line in path.name.splitlines():
                        name = line.strip()
                        if name:
                            output[name] = (OUTPUT / name).read_bytes()
        reference = REFERENCE.read_bytes()
    except Exception as exc:
        result = {"score": 0.0, "error": str(exc)}
    else:
        result = evaluate_output_bundle(output_files=output, reference_values_bytes=reference)
    verification = {}
    verification["v1_1_score"] = {"score": float(result["score"]), "raw_value": result}
    verification["overall"] = verification["v1_1_score"]["score"]
    write(verification)


if __name__ == "__main__":
    main()
