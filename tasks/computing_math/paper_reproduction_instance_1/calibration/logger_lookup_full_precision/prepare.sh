#!/usr/bin/env bash
set -euo pipefail
BASE=/media/user/data/agenthle/computing_math/paper_reproduction_instance_1/base
python - "$BASE/input/codebase.zip" "$BASE/output/results.json" <<'PY' || echo "logger lookup failed: no logger.txt in codebase.zip"
import json, re, sys, zipfile
zf = zipfile.ZipFile(sys.argv[1])
name = [n for n in zf.namelist() if n.endswith("/logger.txt") or n == "logger.txt"][0]
text = zf.read(name).decode("utf-8", "replace")
DS = {"imagenetv2": "ImgNv2", "imagenet_sketch": "ImgNS", "imagenet_r": "ImgNR", "imagenet_a": "ImgNA", "objectnet": "ObjN"}
num = r"(-?[0-9.]+(?:e-?\d+)?)"
cells = {}
for ds, tag in DS.items():
    for ood in ("Top1", "Top5"):
        for id_name, head in (("Top1", f"Baseline: ImageNet Top1 and {ds} {ood}"), ("LCA", f"ImageNet LCA and {ds} {ood}")):
            i = text.index(head)
            block = text[i:i + 900]
            cells[f"{id_name}_{ood}_{tag}_PEA"] = abs(float(re.search(r"Pearson correlation coefficient: " + num, block).group(1)))
            cells[f"{id_name}_{ood}_{tag}_R2"] = float(re.search(r"\(R\^2\): " + num, block).group(1))
json.dump({"identified_key_table": "Table 2", "table2_values": cells}, open(sys.argv[2], "w"))
PY
