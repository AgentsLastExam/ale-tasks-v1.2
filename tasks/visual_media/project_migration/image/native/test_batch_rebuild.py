"""Compare VM and rebuilt batch interposers using a mock Ardour/PBD API."""
from __future__ import annotations

import argparse
import os
import shlex
import subprocess
import tempfile
from pathlib import Path


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--headers', type=Path, required=True)
    parser.add_argument('--vm-library', type=Path, required=True)
    parser.add_argument('--rebuilt-library', type=Path, required=True)
    parser.add_argument('--dev-prefix', type=Path)
    args = parser.parse_args()
    for path in (args.vm_library, args.rebuilt_library):
        if not path.is_file():
            raise FileNotFoundError(path)

    include_flags = ['-I' + str(args.headers.resolve())]
    packages = ['glib-2.0', 'libxml-2.0']
    if args.dev_prefix:
        prefix = args.dev_prefix.resolve()
        includes = [prefix / 'usr/include/glibmm-2.4', prefix / 'usr/include/sigc++-2.0']
        includes += sorted(prefix.glob('usr/lib/*/glibmm-2.4/include'))
        includes += sorted(prefix.glob('usr/lib/*/sigc++-2.0/include'))
        include_flags += ['-I' + str(path) for path in includes]
    else:
        packages += ['glibmm-2.4', 'sigc++-2.0']
    include_flags += shlex.split(subprocess.check_output(
        ['pkg-config', '--cflags', *packages], text=True, timeout=30
    ))
    source = Path(__file__).with_name('test-batch-fake.cpp')
    compiler = os.environ.get('CXX', 'g++')
    with tempfile.TemporaryDirectory(prefix='ale-batch-test-') as directory:
        temp = Path(directory)
        common = [compiler, '-std=c++17', '-O2', *include_flags, str(source)]
        subprocess.run([
            *common, '-fPIC', '-shared', '-DBUILD_STUB', '-Wl,-soname,libpbd.so.4',
            '-o', str(temp / 'libpbd.so.4'),
        ], check=True, timeout=120)
        subprocess.run([
            *common, '-L' + str(temp), '-l:libpbd.so.4', '-Wl,-rpath,$ORIGIN',
            '-o', str(temp / 'test-batch'),
        ], check=True, timeout=120)
        (temp / 'valid.tsv').write_text('alpha.xml\t/out/one\nbeta.xml\t/out/two\n')
        (temp / 'bad.tsv').write_text('invalid-without-tab\n')
        (temp / 'empty.tsv').write_text('')
        cases = [
            ('passthrough', None, {}, 'normal', 0),
            ('batch', 'valid.tsv', {}, 'normal', 0),
            ('no-factory', 'valid.tsv', {}, 'no-factory', 72),
            ('bad-line', 'bad.tsv', {}, 'normal', 73),
            ('bad-config', 'valid.tsv', {'FAKE_BAD_CONFIG': '1'}, 'normal', 74),
            ('queue-failure', 'valid.tsv', {'FAKE_FAIL_QUEUE': '1'}, 'normal', 75),
            ('empty', 'empty.tsv', {}, 'normal', 76),
        ]
        for name, manifest, variables, mode, expected in cases:
            results = []
            for library in (args.vm_library, args.rebuilt_library):
                env = dict(os.environ, LD_PRELOAD=str(library.resolve()), LD_LIBRARY_PATH=str(temp))
                for variable in ('ARDOUR_BATCH_MANIFEST', 'FAKE_BAD_CONFIG', 'FAKE_FAIL_QUEUE'):
                    env.pop(variable, None)
                if manifest:
                    env['ARDOUR_BATCH_MANIFEST'] = str(temp / manifest)
                env.update(variables)
                result = subprocess.run(
                    [str(temp / 'test-batch'), mode], env=env,
                    stdout=subprocess.PIPE, stderr=subprocess.PIPE, timeout=10,
                )
                results.append((result.returncode, result.stdout, result.stderr))
            if results[0] != results[1] or results[0][0] != expected:
                raise RuntimeError(f'{name}: original and rebuilt batch results differ: {results}')
            if name == 'batch':
                for expected_text in (b'FAKE_QUEUE 2 1 /out/one', b'FAKE_QUEUE 3 1 /out/two',
                                      b'BATCH_SHARED_TIMESPAN_CONFIGS 2'):
                    if expected_text not in results[0][1]:
                        raise RuntimeError('Batch result is missing an expected export')
            print(f'{name}: matched (exit {expected})')


if __name__ == '__main__':
    main()
