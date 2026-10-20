"""Fingerprint every Blender runtime path inside a comparison container."""
import hashlib
import json
import os
import stat
from pathlib import Path

root = Path('/opt/blender-4.5.1')
result = hashlib.sha256()
count = 0

def visit(path):
    global count
    info = path.lstat()
    kind = stat.S_IFMT(info.st_mode)
    record = [path.relative_to(root).as_posix(), kind, stat.S_IMODE(info.st_mode), info.st_uid, info.st_gid]
    if stat.S_ISREG(info.st_mode):
        digest = hashlib.sha256()
        with path.open('rb') as stream:
            for block in iter(lambda: stream.read(1024 * 1024), b''):
                digest.update(block)
        record.append(digest.hexdigest())
    elif stat.S_ISLNK(info.st_mode):
        record.append(os.readlink(path))
    elif not stat.S_ISDIR(info.st_mode):
        raise RuntimeError('Unexpected special runtime file')
    result.update(json.dumps(record, separators=(',', ':'), ensure_ascii=True).encode() + b'\n')
    count += 1
    if stat.S_ISDIR(info.st_mode):
        for child in sorted(path.iterdir(), key=lambda p: p.name):
            visit(child)

visit(root)
print(json.dumps({'count': count, 'digest': result.hexdigest()}, sort_keys=True))
