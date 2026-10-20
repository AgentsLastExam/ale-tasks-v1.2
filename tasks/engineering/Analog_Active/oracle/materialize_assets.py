"""Stage the archived positive example, pinned by GCS generation and SHA-256."""
import argparse
import hashlib
import os
import shutil
import subprocess
import tempfile
from pathlib import Path

ROOT = 'gs://agenthle/hardware/Analog_Active/Analog_Active_v1/output_test_pos/'
FILES = {
    'circuit.asc': ('1782938502558382', 2666, '3eb986dbb549fee09dcb80dd2e8e82b11495231bbb29d225eced5494c645d4bf'),
    'circuit.raw': ('1782938439669747', 52544510, '69df633c2bb4b2e9b1f98da74813d1047f9292828006b7321a4b22d07aa2ff17'),
    'schematic_screenshot.png': ('1782938468988566', 112520, 'fa299880b00e6b777b3b5fd0964d1960951c88e967944081a1d2f25fd2f923ce'),
}


def sha256(path):
    h = hashlib.sha256()
    with path.open('rb') as stream:
        for block in iter(lambda: stream.read(1024 * 1024), b''):
            h.update(block)
    return h.hexdigest()


def materialize(output, local_source=None):
    if output.exists() or output.is_symlink():
        raise FileExistsError(output)
    output.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(prefix='.analog-oracle-', dir=output.parent) as tmp:
        staged = Path(tmp) / 'assets'
        staged.mkdir()
        for name, (generation, size, digest) in FILES.items():
            dest = staged / name
            if local_source is None:
                with dest.open('wb') as stream:
                    subprocess.run(['gcloud', 'storage', 'cat', ROOT + name + '#' + generation], stdout=stream, check=True)
            else:
                source = local_source / name
                if source.is_symlink() or not source.is_file():
                    raise ValueError(f'not a regular fixture: {source}')
                shutil.copyfile(source, dest)
            if dest.stat().st_size != size or sha256(dest) != digest:
                raise ValueError(f'fixture size or SHA-256 mismatch: {name}')
        os.rename(staged, output)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--output', type=Path, required=True)
    parser.add_argument('--local-source', type=Path, help='reuse a previously verified local positive fixture')
    args = parser.parse_args()
    materialize(args.output, args.local_source)


if __name__ == '__main__':
    main()
