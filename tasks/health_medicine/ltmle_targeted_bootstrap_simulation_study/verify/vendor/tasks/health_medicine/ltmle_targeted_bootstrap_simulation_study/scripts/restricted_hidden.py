"""Run the original hidden verifier with agent-owned, private scratch copies."""
import os
import pwd
import shutil
import tempfile
from pathlib import Path

import verify_hidden_smoke as original

_account = pwd.getpwnam('user')
_mkdtemp = tempfile.mkdtemp
_copytree = shutil.copytree
_copy2 = shutil.copy2

def _agent_mkdtemp(*args, **kwargs):
    path = _mkdtemp(*args, **kwargs)
    os.chown(path, _account.pw_uid, _account.pw_gid)
    if kwargs.get('prefix') == 'scratch_':
        # The original verifier creates this directory as its own user; the
        # restricted wrapper runs as root and executes candidate R as `user`.
        output = Path(path) / 'output'
        output.mkdir()
        os.chown(output, _account.pw_uid, _account.pw_gid)
    return path

def _agent_copytree(source, destination, *args, **kwargs):
    result = _copytree(source, destination, *args, **kwargs)
    result_path = Path(result)
    if result_path.is_symlink():
        os.chown(result_path, _account.pw_uid, _account.pw_gid, follow_symlinks=False)
        return result
    for root, dirs, files in os.walk(result):
        os.chown(root, _account.pw_uid, _account.pw_gid, follow_symlinks=False)
        for name in dirs + files:
            os.chown(Path(root) / name, _account.pw_uid, _account.pw_gid, follow_symlinks=False)
    return result

def _agent_copy2(source, destination, *args, **kwargs):
    result = _copy2(source, destination, *args, **kwargs)
    os.chown(result, _account.pw_uid, _account.pw_gid, follow_symlinks=False)
    return result

tempfile.mkdtemp = _agent_mkdtemp
shutil.copytree = _agent_copytree
shutil.copy2 = _agent_copy2
raise SystemExit(original.main())
