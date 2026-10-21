"""Compare frozen Metabase evaluate and ALE verify using an external metrics export.

Requires ale_verify, a Git repository containing frozen v1.1, and two small
JSON files supplied by the caller. The historical metrics export is an
intermediate result, not necessarily the agent's final submission.
"""
import argparse
import ast
import asyncio
import hashlib
import importlib.util
import json
import logging
import os
import subprocess
import tempfile
import types
from pathlib import Path
from unittest.mock import patch

COMMIT = 'c53bb8d57a8cb456db207377a9901bcefb364ec1'
TASK = 'business_finance/metabase_bi_dashboard_01'
REPO = Path(__file__).resolve().parents[3]
MIGRATED = REPO / 'tasks' / TASK


def frozen(source, path):
    return subprocess.check_output(['git','-C',str(source),'show',f'{COMMIT}:tasks/{TASK}/{path}'])


class Session:
    async def file_exists(self, path):
        return Path(path).is_file()
    async def directory_exists(self, path):
        return Path(path).is_dir()
    async def read_file(self, path):
        return Path(path).read_text(encoding='utf-8')


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--source-repo', type=Path, required=True)
    parser.add_argument('--metrics', type=Path, required=True)
    parser.add_argument('--reference', type=Path, required=True)
    args = parser.parse_args()
    export = args.metrics.read_bytes(); reference = args.reference.read_bytes()
    rows = json.loads(export)
    if not isinstance(rows, list) or len(rows) != 1 or not isinstance(rows[0].get('dashboard_metrics'), str):
        raise ValueError('expected single historical SQL export with dashboard_metrics JSON text')
    metric = rows[0]['dashboard_metrics'].encode('utf-8')
    print('SQL export sha256:', hashlib.sha256(export).hexdigest())
    print('extracted metrics sha256:', hashlib.sha256(metric).hexdigest())
    print('reference sha256:', hashlib.sha256(reference).hexdigest())
    assert frozen(args.source_repo,'scripts/evaluate_metrics.py') == (MIGRATED/'verify/evaluate_metrics.py').read_bytes()
    score_spec=importlib.util.spec_from_file_location('metabase_probe_score',MIGRATED/'verify/evaluate_metrics.py')
    score=importlib.util.module_from_spec(score_spec);score_spec.loader.exec_module(score)
    with patch.dict('sys.modules', {'evaluate_metrics':score}):
        spec=importlib.util.spec_from_file_location('metabase_probe_verify',MIGRATED/'verify/verify.py')
        verifier=importlib.util.module_from_spec(spec);spec.loader.exec_module(verifier)
    tree=ast.parse(frozen(args.source_repo,'main.py'))
    evaluate=next(n for n in tree.body if isinstance(n,ast.AsyncFunctionDef) and n.name=='evaluate')
    evaluate.decorator_list=[]
    tree=ast.Module(body=[ast.ImportFrom(module='__future__',names=[ast.alias(name='annotations')],level=0),evaluate],type_ignores=[])
    namespace={'logger':logging.getLogger('metabase_historical_probe'),'score_metrics':score.score_metrics}
    exec(compile(ast.fix_missing_locations(tree),'<frozen main.py>','exec'),namespace)
    with tempfile.TemporaryDirectory(prefix='metabase-historical-') as directory:
        root=Path(directory);output=root/'metrics.json';ref=root/'reference.json'
        output.write_bytes(metric);ref.write_bytes(reference)
        verifier.OUTPUT,verifier.REFERENCE=output,ref
        cfg=types.SimpleNamespace(metadata={'output_file':str(output),'reference_file':str(ref)})
        def compare(label,expected):
            old=asyncio.run(namespace['evaluate'](cfg,Session()))[0]
            verdict=root/'verdict.json'; record=root/'verification.json'
            with patch.dict(os.environ,{'ALE_VERDICT_PATH':str(verdict),'ALE_VERIFICATION_PATH':str(record)}):
                verifier.main()
            new=json.loads(verdict.read_text())['rewards']['overall']
            assert old==new==expected,(label,old,new,expected)
            print(f'{label}: original={old} ALE={new}')
        compare('historical metrics intermediate',1.0)
        data=json.loads(metric);data['total_revenue']=0;output.write_text(json.dumps(data))
        compare('modified revenue',0.9091)
        output.unlink();compare('missing output',0.0)


if __name__=='__main__':
    main()
