"""Reproduce Table 2 and Table 11 of LCA-on-the-Line from the cache in codebase.zip, as main.py does.

main.py's correlation section, without its private paths: the per-model statistics come from
ICML_dict_result_metric_dict (torch.save), model names are normalized as main.py does (dataset
prefix removed, then underscores), and every (indicator, target) pair goes through draw_plot's
compute_correlation. The 75 models are matched by name in every evaluation set (main.py zips
lists sorted by name; the check below makes sure that zip pairs equal names). Table 11's model
groups are main.py's model_groups 'VLM_' and 'VM_': a model is a VLM when its raw cache key
contains one of VLM_filter_list's strings (main.py lines 244-248), which gives the paper's 39
VLMs and 36 VMs. Values are written unrounded.
"""

import json
import os
import statistics
import subprocess
import sys
from pathlib import Path

BASE = Path("/media/user/data/agenthle/computing_math/paper_reproduction_instance_1/base")
work = BASE / "output" / "codebase"
subprocess.run(["rm", "-rf", str(work)], check=True)
subprocess.run(["unzip", "-q", str(BASE / "input/codebase.zip"), "-d", str(work)], check=True)
repo = work / "LCA-on-the-line-main"
os.chdir(repo)
sys.path.insert(0, str(repo))
os.environ.setdefault("MPLBACKEND", "Agg")

import torch  # noqa: E402

from draw_plot import compute_correlation  # noqa: E402

cache = torch.load("ICML_dict_result_metric_dict", weights_only=False)
fix_name = lambda name: name.replace("_", "")  # noqa: E731  (main.py's normalization)
VLM_filter_list = ["RN", "vit", "ViT", "feature_extractor"]  # main.py, model groups VM_ / VLM_
GROUPS = {
    "ALL": lambda raw: True,
    "VLM": lambda raw: any(name in raw for name in VLM_filter_list),
    "VM": lambda raw: not any(name in raw for name in VLM_filter_list),
}
SIZES = {"ALL": 75, "VLM": 39, "VM": 36}


def column(dataset_key: str, metric, keep) -> dict:
    prefix = "imagenet_" if dataset_key == "imagenet" else dataset_key
    out = {}
    for model, stats in cache[dataset_key].items():
        if not keep(model):
            continue
        value = stats[metric[0]][metric[1]] if isinstance(metric, tuple) else stats[metric]
        out[fix_name(model.replace(prefix, ""))] = float(value)
    return out


datasets = {"ImgNv2": "imagenetv2_", "ImgNS": "imagenet_sketch_", "ImgNR": "imagenet_r_",
            "ImgNA": "imagenet_a_", "ObjN": "objectnet_"}
targets = {"Top1": "leaf_top1_acc", "Top5": "leaf_top5_acc"}


def table(group: str, products: dict) -> dict:
    keep = GROUPS[group]
    id_indicators = {"Top1": column("imagenet", "leaf_top1_acc", keep),
                     "LCA": column("imagenet", ("lca_distance", 1), keep)}
    cells = {}
    with open(os.devnull, "w") as quiet:
        for tag, key in datasets.items():
            for ood, metric in targets.items():
                target = column(key, metric, keep)
                for indicator_name, indicator in id_indicators.items():
                    names = sorted(target)
                    assert sorted(indicator) == names and len(names) == SIZES[group], (group, tag, len(names))
                    x = [indicator[n] for n in names]
                    y = [target[n] for n in names]
                    pair = f"{indicator_name}_{ood}_{tag}"
                    evidence_key = pair if group == "ALL" else f"{group}_{pair}"
                    products[evidence_key] = statistics.covariance(x, y) * (len(names) - 1)
                    stdout, sys.stdout = sys.stdout, quiet  # compute_correlation prints every statistic
                    try:
                        pearson, _kendall, _spearman, r2, _mae = compute_correlation(x, y)
                    finally:
                        sys.stdout = stdout
                    cells[f"{pair}_PEA"] = abs(float(pearson))
                    cells[f"{pair}_R2"] = float(r2)
    assert len(cells) == 40
    return cells


products = {}
table2 = table("ALL", products)
table11 = {f"{group}_{key}": value for group in ("VLM", "VM") for key, value in table(group, products).items()}
assert len(table11) == 80
out = BASE / "output" / "results.json"
out.write_text(json.dumps({"table2_values": table2, "table11_values": table11, "cross_products": products}, indent=2))
for name in sorted(table2):
    print(f"{name:28s} {table2[name]:.10f}")
for name in sorted(table11):
    print(f"{name:28s} {table11[name]:.10f}")
print("wrote", out)
