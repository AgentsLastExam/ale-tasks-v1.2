"""Build check: the staged GDC snapshot is complete and intact. Every file the /files metadata
lists is at star_counts/<file_id>/<file_name> with its size and md5, and nothing else is there.
usage: python3 -I check_inputs.py <input/gdc_dr46>"""
import hashlib
import json
import os
import sys
from collections import Counter

root = sys.argv[1]
hits = json.load(open(os.path.join(root, "files_star_counts.json")))["data"]["hits"]
cases = json.load(open(os.path.join(root, "cases_clinical.json")))["data"]["hits"]
status = json.load(open(os.path.join(root, "status.json")))
assert status["data_release_version"]["major"] == 46, status
assert len(hits) == 601 and len(cases) == 585, (len(hits), len(cases))
expected = {os.path.join(h["file_id"], h["file_name"]): h for h in hits}
found = set()
for directory, dirs, files in os.walk(os.path.join(root, "star_counts")):
    for name in files:
        found.add(os.path.relpath(os.path.join(directory, name), os.path.join(root, "star_counts")))
assert found == set(expected), (sorted(found ^ set(expected))[:5])
for rel, hit in expected.items():
    path = os.path.join(root, "star_counts", rel)
    digest = hashlib.md5()
    with open(path, "rb") as handle:
        for chunk in iter(lambda: handle.read(1 << 20), b""):
            digest.update(chunk)
    assert os.path.getsize(path) == hit["file_size"] and digest.hexdigest() == hit["md5sum"], rel
types = Counter(h["cases"][0]["samples"][0]["sample_type"] for h in hits)
print("GDC DR46 snapshot OK:", len(hits), "STAR-Counts files", dict(types), len(cases), "cases",
      sum(h["file_size"] for h in hits), "bytes")
