"""Compare frozen Analog Active v0 evaluator with ALE on a small schematic.

Requires numpy, ltspice, ale_verify, a source Git checkout and an externally
provided schematic. Waveforms here are synthetic; no LTspice/Windows is run.
"""
import argparse
import ast
import asyncio
import hashlib
import importlib.util
import json
import logging
import ntpath
import os
import subprocess
import tempfile
import types
from pathlib import Path
from unittest.mock import patch

COMMIT='c53bb8d57a8cb456db207377a9901bcefb364ec1'
TASK='engineering/Analog_Active'
REPO=Path(__file__).resolve().parents[3]
MIGRATED=REPO/'tasks'/TASK


def frozen(source,name):
    return subprocess.check_output(['git','-C',str(source),'show',f'{COMMIT}:tasks/{TASK}/{name}'])


class Session:
    def __init__(self, asc, raw):
        self.asc,self.raw=asc,raw
    async def read_bytes(self,path):
        value=self.asc if path.endswith('circuit.asc') else self.raw
        if value is None:
            raise FileNotFoundError(path)
        return value


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--source-repo',type=Path,required=True)
    parser.add_argument('--schematic',type=Path,required=True)
    args=parser.parse_args()
    assert frozen(args.source_repo,'eval.py')==(MIGRATED/'verify/v11_eval.py').read_bytes()
    spec=importlib.util.spec_from_file_location('analog_eval_probe',MIGRATED/'verify/v11_eval.py')
    score=importlib.util.module_from_spec(spec);spec.loader.exec_module(score)
    with patch.dict('sys.modules',{'v11_eval':score}):
        spec=importlib.util.spec_from_file_location('analog_verify_probe',MIGRATED/'verify/verify.py')
        ale=importlib.util.module_from_spec(spec);spec.loader.exec_module(ale)
    tree=ast.parse(frozen(args.source_repo,'main.py'))
    evaluate=next(n for n in tree.body if isinstance(n,ast.AsyncFunctionDef) and n.name=='evaluate')
    evaluate.decorator_list=[]
    tree=ast.Module(body=[ast.ImportFrom(module='__future__',names=[ast.alias(name='annotations')],level=0),evaluate],type_ignores=[])
    def config(**kwargs):
        return types.SimpleNamespace(**vars(ale.CONFIG),CIRCUIT_FILE='circuit.asc',RAW_FILE='circuit.raw')
    namespace={'TaskConfig':config,'ntpath':ntpath,'logger':logging.getLogger('analog_probe')}
    for name in ('analyze_raw_output','check_capacitor_placement','check_feedback_resistor_value','check_rload_value','check_tran_directive','check_voltage_source_value'):
        namespace[name]=getattr(score,name)
    exec(compile(ast.fix_missing_locations(tree),'<frozen main.py>','exec'),namespace)
    asc=args.schematic.read_bytes()
    if hashlib.sha256(asc).hexdigest() != '3eb986dbb549fee09dcb80dd2e8e82b11495231bbb29d225eced5494c645d4bf':
        raise ValueError('positive schematic does not match the pinned fixture')
    cases=[('real schematic, no waveform',asc,None),('empty schematic',b'',None),
           ('missing schematic',None,None),('truncated waveform',asc,b'x'*100),
           ('invalid waveform',asc,b'bad waveform'*20)]
    with tempfile.TemporaryDirectory(prefix='analog-probe-') as directory:
        root=Path(directory);ale.OUTPUT=root
        for label,asc_bytes,raw_bytes in cases:
            for name,value in [('circuit.asc',asc_bytes),('circuit.raw',raw_bytes)]:
                path=root/name;path.unlink(missing_ok=True)
                if value is not None:path.write_bytes(value)
            old=asyncio.run(namespace['evaluate'](types.SimpleNamespace(metadata={'variant_name':'Analog_Active_v1','remote_output_dir':'C:\\probe'}),Session(asc_bytes,raw_bytes)))[0]
            verdict=root/'verdict.json';record=root/'verification.json'
            with patch.dict(os.environ,{'ALE_VERDICT_PATH':str(verdict),'ALE_VERIFICATION_PATH':str(record)}):
                ale.main()
            new=json.loads(verdict.read_text())['rewards']['overall']
            assert old==new,(label,old,new)
            print(f'{label}: original={old} ALE={new}')


if __name__=='__main__':
    main()
