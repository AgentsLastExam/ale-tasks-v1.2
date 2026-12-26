"""Independent PDF replay in Orbit's separate, offline verifier image."""

import json
import os
import stat
import subprocess
import tempfile
from pathlib import Path


def stage_workflow(source, destination):
    remaining = 16 << 20
    entries = 0
    pending = [(source, destination)]
    while pending:
        origin, target = pending.pop()
        target.mkdir(mode=0o755)
        target.chmod(0o755)
        for path in origin.iterdir():
            entries += 1
            if entries > 512 or len(path.relative_to(source).parts) > 64:
                return False
            info = path.lstat()
            if stat.S_ISDIR(info.st_mode):
                pending.append((path, target / path.name))
                continue
            if not stat.S_ISREG(info.st_mode) or info.st_size > remaining:
                return False
            remaining -= info.st_size
            copied = target / path.name
            copied.write_bytes(path.read_bytes())
            copied.chmod(0o555)
    return (destination / 'run.sh').is_file()


def command(workflow, schema, pdf, metadata):
    isolated = [
        '/usr/bin/setpriv', '--no-new-privs', '/usr/bin/bwrap',
        '--unshare-user', '--uid', '65534', '--gid', '65534',
        '--unshare-pid', '--unshare-net', '--unshare-ipc',
        '--die-with-parent', '--new-session', '--cap-drop', 'ALL',
        '--proc', '/proc', '--dev', '/dev', '--tmpfs', '/tmp',
    ]
    for path in ('/usr', '/bin', '/lib', '/opt/python'):
        isolated += ['--ro-bind', path, path]
    for path in ('/lib64', '/etc/ld.so.cache', '/etc/fonts'):
        isolated += ['--ro-bind-try', path, path]
    filename = '/input/' + metadata.stem + '.pdf'
    return isolated + [
        '--ro-bind', str(workflow), '/workflow', '--ro-bind', str(schema), '/input/schema',
        '--ro-bind', str(pdf), filename, '--ro-bind', str(metadata), '/input/entry.json',
        '--chdir', '/workflow', '--', '/usr/bin/prlimit', '--as=2147483648',
        '--fsize=67108864', '--nproc=64', '--core=0', '--', '/bin/bash', '-c',
        'test "$EUID" != 0 && echo ready && exec /bin/bash run.sh "$@"',
        'replay', filename, '/input/entry.json',
    ]


def invoke(workflow, schema, pdf, metadata, timeout):
    environment = {'PATH': '/usr/local/bin:/opt/python/bin:/usr/bin:/bin', 'HOME': '/tmp',
                   'LC_ALL': 'C.UTF-8', 'PYTHONDONTWRITEBYTECODE': '1'}
    with tempfile.TemporaryFile() as output:
        try:
            process = subprocess.run(command(workflow, schema, pdf, metadata),
                                     user=65534, group=65534, extra_groups=[], cwd='/',
                                     env=environment, stdin=subprocess.DEVNULL, stdout=output,
                                     stderr=subprocess.DEVNULL, timeout=timeout)
        except subprocess.TimeoutExpired:
            return 'timeout', None
        output.seek(0)
        if output.readline(16) != b'ready\n':
            raise RuntimeError('Isolated replay could not start; no unrestricted fallback')
        data = output.read((1 << 20) + 1)
    if len(data) > 1 << 20:
        return 'output limit', None
    try:
        record = json.loads(data)
    except (ValueError, RecursionError):
        record = None
    return ('ok' if process.returncode == 0 else 'nonzero exit'), record


def observe(base, stems):
    if os.environ.get('ORBIT_STAGE_DIR') != '/opt/orbit/tests' or os.geteuid() != 0:
        raise RuntimeError('Replay requires the separate Orbit verifier')
    source = base / 'output/workflow'
    if source.is_symlink() or not source.is_dir():
        return {}
    inputs = base / 'input'
    manifest = json.loads((inputs / 'filings/manifest.json').read_text())
    entries = {Path(entry['local_path']).stem: entry for entry in manifest}
    observations = {}
    with tempfile.TemporaryDirectory() as folder:
        root = Path(folder)
        root.chmod(0o755)
        workflow = root / 'workflow'
        if not stage_workflow(source, workflow):
            return {stem: ('invalid workflow', None) for stem in stems}
        for stem in stems:
            metadata = root / f'{stem}.json'
            metadata.write_text(json.dumps(entries[stem]))
            metadata.chmod(0o444)
            pdf = inputs / 'validation' / f'{stem}.pdf'
            status, record = invoke(workflow, inputs / 'schema', pdf, metadata, 100)
            if status != 'ok' or not isinstance(record, dict):
                observations[stem] = (status if status != 'ok' else 'invalid JSON record', None)
                continue
            cover = root / f'{stem}.pdf'
            subprocess.run(['/usr/bin/pdfseparate', '-f', '1', '-l', '1', str(pdf), str(cover)],
                           check=True, timeout=10, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
            cover.chmod(0o444)
            status, control = invoke(workflow, inputs / 'schema', cover, metadata, 20)
            if status not in ('ok', 'nonzero exit'):
                observations[stem] = ('control ' + status, None)
            elif isinstance(control, dict) and record.get('financials') == control.get('financials'):
                observations[stem] = ('unchanged without statements', None)
            else:
                observations[stem] = ('observed', record)
    return observations
