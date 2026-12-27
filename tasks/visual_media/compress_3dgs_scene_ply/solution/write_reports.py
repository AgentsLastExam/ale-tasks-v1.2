"""Write results.json and compression_report.json for output/point_cloud_30000_compressed.ply,
with the vertex count its header declares. usage: write_reports.py <output dir>"""

import json, sys
from pathlib import Path

out = Path(sys.argv[1])
count = None
with open(out / "point_cloud_30000_compressed.ply", "rb") as f:
    for line in f:
        if line.startswith(b"element vertex "):
            count = int(line.split()[-1])
            break
json.dump({"ours_30000": {"gaussian_count": count}}, open(out / "results.json", "w"), indent=2)
json.dump(
    {"gaussian_count_before": 1268790, "gaussian_count_after": count},
    open(out / "compression_report.json", "w"),
    indent=2,
)
print("reported", count, "Gaussians")
