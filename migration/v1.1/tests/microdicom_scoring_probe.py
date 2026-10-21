"""Compare frozen and ALE MicroDicom scorers using a local session substitute.

Set ALE_V11_SOURCE_REPO to the source Git repository. Optionally set
ALE_MICRODICOM_REFERENCE_DIR to the directory containing the three release
reference TSVs. The default uses synthetic data and needs no private assets.
This does not test Windows, ALE artifact transport, or the DICOM viewer.
"""

import ast
import asyncio
import importlib.util
import logging
import os
from pathlib import Path
import subprocess
import sys
import tempfile
from types import SimpleNamespace

REPO = Path(__file__).resolve().parents[3]
TASK = REPO / 'tasks/health_medicine/microdicom_nih_cxr_reader_adjudication'
SOURCE = os.environ['ALE_V11_SOURCE_REPO']
COMMIT = 'c53bb8d57a8cb456db207377a9901bcefb364ec1'
NAMES = ('adjudicated_boxes.tsv', 'adjudication_log.tsv', 'final_impressions.tsv')
SYNTHETIC = {
    NAMES[0]: b'case_id\tselected_reader\tfinal_x\tfinal_y\tfinal_width\tfinal_height\nc1\treader_a\t0\t0\t5\t5\n',
    NAMES[1]: b'case_id\tselected_reader\tdisagreement_type\tresolution_basis\nc1\treader_a\tbox_disagreement\tx\n',
    NAMES[2]: b'case_id\tfinal_finding_label\tfinal_impression_label\nc1\tAtelectasis\tpositive_for_atelectasis\n',
}


def load(name, path):
    spec = importlib.util.spec_from_file_location(name, path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


class Session:
    async def read_file(self, path):
        return Path(path).read_text(encoding='utf-8')

    async def file_exists(self, path):
        return Path(path).is_file()

    async def directory_exists(self, path):
        return Path(path).is_dir()


def main():
    raw = subprocess.check_output([
        'git', '-C', SOURCE, 'show',
        f'{COMMIT}:tasks/health_medicine/microdicom_nih_cxr_reader_adjudication/main.py',
    ])
    tree = ast.parse(raw)
    original_helpers = {
        node.name: ast.dump(node, include_attributes=False)
        for node in tree.body if isinstance(node, ast.FunctionDef)
    }
    native_path = TASK / 'verify/score_native.py'
    migrated_helpers = {
        node.name: ast.dump(node, include_attributes=False)
        for node in ast.parse(native_path.read_bytes()).body
        if isinstance(node, ast.FunctionDef)
    }
    for name, helper in migrated_helpers.items():
        assert original_helpers[name] == helper, name

    native = load('score_native', native_path)
    sys.modules['score_native'] = native
    sys.modules['ale_verify'] = SimpleNamespace(CheckResult=object, Verification=object)
    verifier = load('microdicom_verify', TASK / 'verify/verify.py')
    logger = logging.getLogger('microdicom_probe')
    logger.disabled = True
    node = next(node for node in tree.body
                if isinstance(node, ast.AsyncFunctionDef) and node.name == 'evaluate')
    node.decorator_list = []
    namespace = dict(vars(native), logger=logger)
    future = ast.ImportFrom(module='__future__', names=[ast.alias(name='annotations')], level=0)
    module = ast.fix_missing_locations(ast.Module(body=[future, node], type_ignores=[]))
    exec(compile(module, 'frozen_microdicom', 'exec'), namespace)  # noqa: S102
    original = namespace['evaluate']

    reference_dir = os.environ.get('ALE_MICRODICOM_REFERENCE_DIR')
    data = ({name: (Path(reference_dir) / name).read_bytes() for name in NAMES}
            if reference_dir else SYNTHETIC)
    cases = ('reference', 'no outputs', 'no boxes', 'no log', 'no impressions',
             'bad boxes', 'bad log', 'bad impressions', 'missing reference',
             'invalid utf8', 'reader mismatch')
    with tempfile.TemporaryDirectory(prefix='microdicom-parity-') as directory:
        output, reference = Path(directory) / 'output', Path(directory) / 'reference'
        output.mkdir()
        reference.mkdir()
        verifier.OUTPUT, verifier.REFERENCE = output, reference
        meta = dict(zip(('reference_boxes_path', 'reference_log_path',
                         'reference_impressions_path'), map(str, (reference / n for n in NAMES))))
        meta.update(zip(('adjudicated_boxes_path', 'adjudication_log_path',
                         'final_impressions_path'), map(str, (output / n for n in NAMES))))
        for case in cases:
            for name in NAMES:
                (output / name).write_bytes(data[name])
                (reference / name).write_bytes(data[name])
            if case == 'no outputs':
                for name in NAMES:
                    (output / name).unlink()
            elif case.startswith('no '):
                (output / NAMES[{'no boxes': 0, 'no log': 1, 'no impressions': 2}[case]]).unlink()
            elif case.startswith('bad '):
                (output / NAMES[{'bad boxes': 0, 'bad log': 1, 'bad impressions': 2}[case]]).write_text('wrong header\n')
            elif case == 'missing reference':
                (reference / NAMES[1]).unlink()
            elif case == 'invalid utf8':
                (output / NAMES[0]).write_bytes(b'\xff')
            elif case == 'reader mismatch':
                path = output / NAMES[0]
                text = path.read_text()
                text = (text.replace('reader_a', 'reader_b', 1) if 'reader_a' in text
                        else text.replace('reader_b', 'reader_a', 1))
                path.write_text(text)
            expected = asyncio.run(original(SimpleNamespace(metadata=meta), Session()))[0]
            actual = verifier.evaluate()['score']
            assert expected == actual, (case, expected, actual)
            print(case, actual)
    print('11 frozen and ALE entrypoint scores match; local session substitute')


if __name__ == '__main__':
    main()
