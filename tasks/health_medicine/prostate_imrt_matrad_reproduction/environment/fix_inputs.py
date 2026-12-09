"""Build-time input fixes, run once on the task's input/ directory (argument: its path).

1. v1.1's DICOM files (90 CT slices, RTSTRUCT.dcm) carry the invalid UID
   '2.25.agenthle.rtplan.matrad.v1' as their file-meta Implementation Class UID; it becomes the
   valid 2.25 UID below. Nothing else in the files changes.
2. manifest.json lists the SHA-256 of every other input file; it is recomputed over the final
   files (the same 105 entries), since the step above and this rebuild's text changes alter them.
"""
import hashlib
import json
import sys
from pathlib import Path

import pydicom

IMPLEMENTATION_CLASS_UID = "2.25.188716304418305658716389549519470830373"
BAD = "2.25.agenthle.rtplan.matrad.v1"

root = Path(sys.argv[1])
fixed = 0
for path in sorted([*root.glob("dicom/CT/*.dcm"), root / "dicom/RTSTRUCT.dcm"]):
    ds = pydicom.dcmread(path)
    if str(ds.file_meta.get("ImplementationClassUID", "")) == BAD:
        ds.file_meta.ImplementationClassUID = IMPLEMENTATION_CLASS_UID
        ds.save_as(path, enforce_file_format=True)
        fixed += 1
manifest = root / "manifest.json"
keys = list(json.loads(manifest.read_text()))
files = sorted(str(p.relative_to(root)) for p in root.rglob("*") if p.is_file() and p != manifest)
assert sorted(keys) == files, (sorted(set(keys) ^ set(files)))
manifest.write_text(json.dumps({k: hashlib.sha256((root / k).read_bytes()).hexdigest() for k in keys}, indent=2) + "\n")
print(f"fixed {fixed} DICOM files; manifest.json: {len(keys)} entries")
