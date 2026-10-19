"""Apply v1.1's scorer and on-disk dataset probe in the live solver filesystem."""
import json
import subprocess
from pathlib import Path

from ale_verify import CheckResult, Verification
from score_outputs import EXPECTED_DATASET_TOKENS, score

ROOT = '/home/user/paper_reproduction_instance_1/base'
OUTPUT = Path('/home/user/paper_reproduction_instance_1/base/output/results.json')
REFERENCE = Path('assets/reference/gold_table2.json')
SEARCH_ROOTS = (ROOT, '/media/user/data', '/home/user', '/tmp')
PROBE_NAMES = {
    'imagenet-v2': ('imagenetv2', 'imagenet-v2', 'imagenet_v2'),
    'imagenet-s': ('imagenet-sketch', 'imagenet_sketch', 'imagenet-s', 'sketch'),
    'imagenet-r': ('imagenet-r', 'imagenet_r', 'imagenet-rendition'),
    'imagenet-a': ('imagenet-a', 'imagenet_a', 'imagenet-adversarial'),
    'objectnet': ('objectnet-1.0', 'objectnet'),
}


def probe(token: str) -> bool:
    names = ' -o '.join(f'-iname "*{name}*"' for name in PROBE_NAMES[token])
    for root in SEARCH_ROOTS:
        command = f'find "{root}" -maxdepth 6 -type d \\( {names} \\) 2>/dev/null | head -n 5'
        found = subprocess.run(['bash', '-c', command], capture_output=True, text=True, check=False)
        for candidate in found.stdout.strip().splitlines():
            count_command = (
                'find "$1" -maxdepth 4 -type f '
                '\\( -iname "*.jpg" -o -iname "*.jpeg" -o -iname "*.png" '
                '-o -iname "*.webp" \\) 2>/dev/null | head -n 101 | wc -l'
            )
            result = subprocess.run(['bash', '-c', count_command, 'probe', candidate.strip()],
                                    capture_output=True, text=True, check=False)
            try:
                if int(result.stdout.strip()) >= 100:
                    return True
            except ValueError:
                pass
    return False


def main() -> None:
    try:
        agent = OUTPUT.read_bytes()
    except OSError:
        agent = b''
    if not agent:
        # The v1.1 evaluator returns before reading its protected reference.
        result = {'score': 0.0, 'reason': 'missing or empty output'}
    else:
        gold = json.loads(REFERENCE.read_bytes()).get('table2_values', {})
        if not gold:
            raise RuntimeError('gold_table2.json has no table2_values cells')
        try:
            claimed = json.loads(agent).get('datasets_downloaded', [])
        except Exception:
            claimed = []
        verified = []
        if isinstance(claimed, list):
            for raw in claimed:
                if isinstance(raw, str):
                    token = raw.strip().lower()
                    if token in EXPECTED_DATASET_TOKENS and probe(token):
                        verified.append(token)
        result = score(agent, gold, verified).as_dict()
    verification = Verification()
    verification.check('v1_1_score', CheckResult(result['score'], raw_value=result))
    verification.aggregate('overall', inputs=['v1_1_score'])
    verification.write()


if __name__ == '__main__':
    main()
