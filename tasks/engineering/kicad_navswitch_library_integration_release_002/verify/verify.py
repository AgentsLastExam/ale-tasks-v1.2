"""Apply the v1.1 navswitch scorer against its protected reference."""
import tempfile
import zipfile
from pathlib import Path

from ale_verify import CheckResult, Verification
from score_outputs import score

OUTPUT = Path(r'C:\Users\User\kicad_navswitch_library_integration_release_002\base\output')


def main():
    with tempfile.TemporaryDirectory(prefix='navswitch_reference_') as directory:
        reference = Path(directory)
        with zipfile.ZipFile('assets/reference.zip') as archive:
            archive.extractall(reference)
        result = score(OUTPUT, reference / 'gold_project', reference / 'expected_outputs')
    verification = Verification()
    verification.check('v1_1_score', CheckResult(float(result['score']), raw_value=result))
    verification.aggregate('overall', inputs=['v1_1_score'])
    verification.write()


if __name__ == '__main__':
    main()
