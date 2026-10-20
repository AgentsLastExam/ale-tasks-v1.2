#!/usr/bin/env python3
"""Compare frozen and migrated handling of an oversized submitted CSV field."""
import importlib.util
import json
import os
import subprocess
import sys
import tempfile
import types
from pathlib import Path
from unittest.mock import patch

REPO = Path(__file__).resolve().parents[3]
SOURCE_REPO = REPO.parents[1] / 'agents-last-exam'
REVISION = 'c53bb8d57a8cb456db207377a9901bcefb364ec1'
TASK = 'tasks/physical_sciences/egt710_table1_smiles_extraction'


def main():
    scorer = subprocess.check_output(
        ['git', '-C', str(SOURCE_REPO), 'show', f'{REVISION}:{TASK}/scripts/verify_submission.py']
    )
    assert scorer == (REPO / TASK / 'verify/verify_submission.py').read_bytes()

    with tempfile.TemporaryDirectory() as directory:
        root = Path(directory)
        rdkit = root / 'rdkit'
        rdkit.mkdir()
        # This malformed CSV fails before chemistry is used; no chemical
        # equivalence or RDKit behavior is claimed by this test.
        (rdkit / '__init__.py').write_text(
            'class RDLogger:\n @staticmethod\n def DisableLog(*args): pass\n'
            'class Chem: pass\n'
        )
        (root / 'verify_submission.py').write_bytes(scorer)
        header = 'Compound_ID,SMILES,IC50_uM,Solubility_mM\n'
        (root / 'submission.csv').write_text(header + '1,' + 'C' * 131073 + ',1,1\n')
        (root / 'reference.csv').write_text(header + '1,C,1,1\n')
        env = {**os.environ, 'PYTHONPATH': str(root)}
        result = subprocess.run(
            [sys.executable, str(root / 'verify_submission.py'), '--agent', str(root / 'submission.csv'),
             '--ref', str(root / 'reference.csv')],
            env=env, text=True, capture_output=True, check=True,
        )
        payload = json.loads(result.stdout)
        assert payload['score'] == 0.0 and payload['reason'].startswith(
            'unexpected_error:Error:field larger than field limit ('
        ), payload

        checks = []
        class Verification:
            def check(self, name, result): checks.append((name, result))
            def aggregate(self, *args, **kwargs): pass
            def write(self): pass
        class CheckResult:
            def __init__(self, score, raw_value): self.score, self.raw_value = score, raw_value
        fake_ale = types.SimpleNamespace(Verification=Verification, CheckResult=CheckResult)
        spec = importlib.util.spec_from_file_location('egt710_wrapper', REPO / TASK / 'verify/verify.py')
        wrapper = importlib.util.module_from_spec(spec)
        with patch.dict(sys.modules, {'ale_verify': fake_ale}), patch.dict(os.environ, env):
            spec.loader.exec_module(wrapper)
            wrapper.OUTPUT = root / 'submission.csv'
            wrapper.REFERENCE = root / 'reference.csv'
            old_cwd = os.getcwd()
            try:
                os.chdir(root)
                wrapper.main()
                assert checks[0][1].score == payload['score']
                failure = subprocess.CompletedProcess([], 0, json.dumps({'score': 0.0, 'reason': 'unexpected_error:OSError:disk failure'}), '')
                with patch.object(wrapper.subprocess, 'run', return_value=failure):
                    try:
                        wrapper.main()
                    except RuntimeError:
                        pass
                    else:
                        raise AssertionError('unrelated infrastructure failure was accepted')
            finally:
                os.chdir(old_cwd)
    print('PASS: frozen and migrated score 0 for oversized field; unrelated failure remains an error')


if __name__ == '__main__':
    main()
