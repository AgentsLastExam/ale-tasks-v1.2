"""Apply the v1.1 navswitch scorer against its protected reference."""

import tempfile
import zipfile
from pathlib import Path
from ale_verify import write
from score_outputs import score

OUTPUT = Path("C:\\Users\\User\\kicad_navswitch_library_integration_release_002\\base\\output")
REFERENCE_ARCHIVE = Path("assets/reference.zip")


def main():
    with tempfile.TemporaryDirectory(prefix="navswitch_reference_") as directory:
        reference = Path(directory)
        try:
            archive = zipfile.ZipFile(REFERENCE_ARCHIVE)
        except FileNotFoundError:
            pass
        else:
            with archive:
                archive.extractall(reference)
        result = score(OUTPUT, reference / "gold_project", reference / "expected_outputs")
    verification = {}
    verification["v1_1_score"] = {"score": float(result["score"]), "raw_value": result}
    verification["overall"] = verification["v1_1_score"]["score"]
    write(verification)


if __name__ == "__main__":
    main()
