"""Compare frozen native Road evaluator and ALE wrapper using synthetic receipts.

Requires ale_verify and a source Git repository containing frozen v1.1. Native
FreeCAD, systemd, Xvfb and a VM are not run.
"""
import argparse
import ast
import asyncio
import base64
import importlib.util
import json
import logging
import math
import os
import shlex
import subprocess
import tempfile
import types
from pathlib import Path
from unittest.mock import patch

COMMIT = 'c53bb8d57a8cb456db207377a9901bcefb364ec1'
TASK = 'engineering/cailian_road_highway_alignment_2'
REPO = Path(__file__).resolve().parents[3]
MIGRATED = REPO / 'tasks' / TASK


def frozen_evaluator(source, receipt):
    raw = subprocess.check_output(['git', '-C', str(source), 'show', f'{COMMIT}:tasks/{TASK}/main.py'])
    tree = ast.parse(raw)
    names = {'_score_from_verifier', '_score_native_road', '_evaluate_native_road'}
    nodes = [n for n in tree.body if isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef)) and n.name in names]
    assert {n.name for n in nodes} == names
    assigns = [n for n in tree.body if isinstance(n, (ast.Assign, ast.AnnAssign))]
    constants = {'START_X', 'START_Y', 'START_Z', 'END_X', 'END_Y', 'END_Z', 'CONTROL_POINT_TOLERANCE',
                 'MIN_CURVE_RADIUS', 'MIN_SPIRAL_LENGTH', 'MIN_TOTAL_LENGTH', 'MAX_TOTAL_LENGTH',
                 'MIN_CURVE_COUNT', 'MIN_PATH_OVER_CHORD', 'PASS_THRESHOLD', 'VERTICAL_TOLERANCE',
                 'STATION_INTERVAL_TOLERANCE', 'CHORD_LENGTH'}
    def assignment_names(n):
        targets = n.targets if isinstance(n, ast.Assign) else [n.target]
        return {x.id for t in targets for x in ast.walk(t) if isinstance(x, ast.Name)}
    assignments = [n for n in assigns if assignment_names(n) & constants]
    assert set.union(*(assignment_names(n) for n in assignments)) == constants
    module = ast.Module(body=[ast.ImportFrom(module='__future__', names=[ast.alias(name='annotations')], level=0), *assignments, *nodes], type_ignores=[])
    commands = []
    async def run_native_command(_session, command, **kwargs):
        commands.append(command)
        return {'stdout': json.dumps(receipt) if len(commands) == 3 else ''}
    namespace = {'math': math, 'json': json, 'shlex': shlex, 'base64': base64,
                 'logger': logging.getLogger('cailian_probe'), 'run_native_command': run_native_command}
    exec(compile(ast.fix_missing_locations(module), '<frozen main.py>', 'exec'), namespace)
    return namespace['_evaluate_native_road']


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--source-repo', type=Path, required=True)
    args = parser.parse_args()
    score_spec = importlib.util.spec_from_file_location('cailian_score_probe', MIGRATED/'verify/score.py')
    score = importlib.util.module_from_spec(score_spec); score_spec.loader.exec_module(score)
    with patch.dict('sys.modules', {'score': score}):
        spec = importlib.util.spec_from_file_location('cailian_verify_probe', MIGRATED/'verify/verify.py')
        ale = importlib.util.module_from_spec(spec); spec.loader.exec_module(ale)
    base = {'native_road_verified':True, 'alignment_info':{'start_x':score.START_X,'start_y':score.START_Y,
        'end_x':score.END_X,'end_y':score.END_Y,'length':2300,'n_curves':2,
        'curves':[{'radius':100},{'radius':100}], 'spirals':[]}, 'profile_info':{'count':1},
        'tsv_exists':True, 'tsv_headers':['Station','X','Y','Z'], 'tsv_row_count':3,
        'tsv_rows':[{'Station':i*20,'Z':5} for i in range(3)], 'surface_elevations':[5,5,5]}
    cases = [('positive',base,1.0), ('native error',{'error':'invalid project'},0.0),
             ('missing samples',{**base,'surface_elevations':[]},0.0),
             ('nonfinite samples',{**base,'surface_elevations':[5,float('nan'),5]},0.0)]
    with tempfile.TemporaryDirectory(prefix='cailian-probe-') as directory:
        root=Path(directory); work=root/'.evaluation'; adapter=work/'trusted-adapter'
        ale.ROOT, ale.WORK, ale.ADAPTER = root, work, adapter
        meta={'native_road_work_dir':str(work),'native_road_adapter_dir':str(adapter),
              'native_road_runtime':'/opt/cailian-road','topo_surface_file':str(root/'input/declared-survey-terrain.obj'),
              'alignment_fcstd':str(root/'output/alignment.FCStd'),'alignment_tsv':str(root/'output/alignment_metrics.tsv'),
              'native_road_cpu':3}
        for label, receipt, expected in cases:
            original=asyncio.run(frozen_evaluator(args.source_repo,receipt)(meta, None))[0]
            def fake_run(argv, **kwargs):
                if argv[0]=='systemd-run':
                    (work/'native-verification.json').write_text(json.dumps(receipt))
                return types.SimpleNamespace(returncode=0)
            verification=root/'verification.json'; verdict=root/'verdict.json'
            with patch.object(ale.subprocess,'run',fake_run), patch.dict(os.environ,{
                'ALE_VERIFICATION_PATH':str(verification),'ALE_VERDICT_PATH':str(verdict)}):
                ale.main()
            migrated=json.loads(verdict.read_text())['rewards']['overall']
            assert original==migrated==expected,(label,original,migrated,expected)
            print(f'{label}: original={original} ALE={migrated}')


if __name__ == '__main__':
    main()
