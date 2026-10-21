"""Check selected v1.1 task manifests against an ALE engine checkout.

This checks schema acceptance only, not images, assets, or task behavior.
Run with the engine's Python environment and --engine-repo pointing to its
checkout. The three deferred GPU tasks are excluded.
"""

import argparse
from collections import Counter
import json
from pathlib import Path
import subprocess
import sys


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--engine-repo', type=Path, required=True)
    parser.add_argument('--list-rejected', action='store_true')
    args = parser.parse_args()
    engine = args.engine_repo.resolve(strict=True)
    core = engine / 'packages/ale-core/src'
    if not (core / 'ale/core/taskspec.py').is_file():
        parser.error('engine checkout does not contain ale-core')
    sys.path.insert(0, str(core))
    from ale.core.taskspec import TaskManifestV1
    from pydantic import ValidationError
    import yaml

    root = Path(__file__).resolve().parents[3]
    inventory = json.loads((root / 'migration/v1.1/inventory.json').read_text())
    rejected = []
    fields = Counter()
    accepted = 0
    for item in inventory['tasks']:
        if item['planned_environment'] == 'deferred-gpu':
            continue
        task_id = item['task_id']
        manifest = root / 'tasks' / task_id / 'task.yaml'
        try:
            TaskManifestV1.model_validate(yaml.safe_load(manifest.read_text()))
            accepted += 1
        except ValidationError as exc:
            locations = sorted({'.'.join(str(part) for part in error['loc'])
                                for error in exc.errors()})
            fields.update(locations)
            rejected.append((task_id, locations))
    revision = subprocess.check_output(
        ['git', '-C', str(engine), 'rev-parse', 'HEAD'], text=True
    ).strip()
    print(f'Engine {revision}: accepted {accepted}, rejected {len(rejected)}')
    for field, count in fields.most_common():
        print(f'{field}: {count}')
    if args.list_rejected:
        for task_id, locations in rejected:
            print(f'{task_id}: {", ".join(locations)}')
    return int(bool(rejected))


if __name__ == '__main__':
    sys.exit(main())
