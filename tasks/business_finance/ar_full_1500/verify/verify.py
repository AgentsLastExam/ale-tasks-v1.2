"""Run the release finance scorer through a local Windows session adapter."""
import asyncio
import subprocess
from pathlib import Path

from ale_verify import CheckResult, Verification
from finance_evaluation import verify_dataset_samples_remote, verify_files_remote

OUTPUT = r'C:\Users\User\ar_full_1500\base\output'
REFERENCE = str(Path('assets').resolve())


class LocalSession:
    interface = None

    def __init__(self):
        self.interface = self

    async def create_dir(self, path):
        Path(path).mkdir(parents=True, exist_ok=True)

    async def file_exists(self, path):
        return Path(path).is_file()

    async def directory_exists(self, path):
        return Path(path).is_dir()

    async def read_file(self, path):
        return Path(path).read_text(encoding='utf-8')

    async def read_bytes(self, path):
        return Path(path).read_bytes()

    async def write_file(self, path, content):
        Path(path).write_text(content, encoding='utf-8')

    async def run_command(self, command, check=False):
        process = subprocess.run(command, capture_output=True, text=True, encoding='utf-8',
                                 errors='replace', timeout=1500, check=check)
        return {'stdout': process.stdout, 'stderr': process.stderr, 'return_code': process.returncode}


async def evaluate():
    session = LocalSession()
    try:
        file_score = await verify_files_remote(session, OUTPUT, REFERENCE)
        data_score = await verify_dataset_samples_remote(session, OUTPUT, REFERENCE)
        return {'score': (file_score + data_score) / 100.0,
                'file_score': file_score, 'data_score': data_score}
    except Exception as error:
        return {'score': 0.0, 'error': str(error)}


def main():
    result = asyncio.run(evaluate())
    verification = Verification()
    verification.check('v1_1_score', CheckResult(float(result['score']), raw_value=result))
    verification.aggregate('overall', inputs=['v1_1_score'])
    verification.write()


if __name__ == '__main__':
    main()
