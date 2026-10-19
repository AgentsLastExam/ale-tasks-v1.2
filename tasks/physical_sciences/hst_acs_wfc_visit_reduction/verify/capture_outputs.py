"""Recreate the v1.1 evaluator's pull of generated regular files."""

import subprocess
import sys
from pathlib import Path


def capture_outputs(source: Path, destination: Path) -> None:
    if not source.is_dir():
        return
    listing = subprocess.run(
        ['find', str(source), '-type', 'f', '-printf', '%P\n'],
        check=True, capture_output=True, text=True,
    )
    for line in listing.stdout.splitlines():
        name = line.strip()
        if not name:
            continue
        # The original concatenates the root and the stripped find output.
        # Reject traversal instead of allowing a malicious filename to write
        # outside the verifier's temporary scoring directory.
        if '..' in Path(name).parts:
            raise ValueError(f'unsafe generated path: {name!r}')
        payload = Path(f'{source}/{name}').read_bytes()
        target = Path(f'{destination}/{name}')
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_bytes(payload)


if __name__ == '__main__':
    capture_outputs(Path(sys.argv[1]), Path(sys.argv[2]))
