#!/usr/bin/env bash
set -euo pipefail
BASE=/media/user/data/agenthle/computing_math/paper_reproduction_instance_1/base
# The cache read by pickle without PyTorch, Pearson by numpy corrcoef, R2 = r^2. Table 11's groups
# come from the paper's Appendix A instead of main.py's VLM_filter_list: its 36 vision-only models
# are the torchvision architecture families it lists (Wide ResNet is torchvision's ResNet class),
# every other model is a vision-language model.
work="$BASE/output/numpy_route"; rm -rf "$work"; mkdir -p "$work"
unzip -q "$BASE/input/codebase.zip" 'LCA-on-the-line-main/ICML_dict_result_metric_dict' -d "$work"
python - "$work/LCA-on-the-line-main/ICML_dict_result_metric_dict" "$BASE/output/results.json" <<'PY'
import io, json, pickle, re, sys, zipfile
import numpy as np

class Stub:
    def __init__(self, *a, **k): pass
    def __call__(self, *a, **k): return Stub()
    def __setstate__(self, state): pass

class Reader(pickle.Unpickler):
    def find_class(self, module, name):
        if module.startswith("numpy") or module in ("collections", "builtins", "copyreg", "_codecs"):
            return super().find_class(module, name)
        return Stub
    def persistent_load(self, pid):
        return Stub()

zf = zipfile.ZipFile(sys.argv[1])
cache = Reader(io.BytesIO(zf.read([n for n in zf.namelist() if n.endswith("data.pkl")][0]))).load()

def column(key, field, sub=None):
    prefix = "imagenet_" if key == "imagenet" else key
    return {m.replace(prefix, "").replace("_", ""): float(s[field] if sub is None else s[field][sub])
            for m, s in cache[key].items()}

VM_FAMILIES = ("AlexNet", "ConvNeXt", "DenseNet", "EfficientNet", "GoogLeNet", "Inception3", "MNASNet",
               "MobileNetV3", "RegNet", "ResNet", "ShuffleNetV2", "SqueezeNet", "SwinTransformer", "VGG",
               "VisionTransformer")
ind = {"Top1": column("imagenet", "leaf_top1_acc"), "LCA": column("imagenet", "lca_distance", 1)}
vm = {m for m in ind["Top1"] if re.fullmatch(r"(%s)\d+" % "|".join(VM_FAMILIES), m)}
groups = {"ALL": set(ind["Top1"]), "VLM": set(ind["Top1"]) - vm, "VM": vm}
assert [len(groups[g]) for g in groups] == [75, 39, 36]

products = {}

def table(group):
    members = groups[group]
    cells = {}
    for tag, key in {"ImgNv2": "imagenetv2_", "ImgNS": "imagenet_sketch_", "ImgNR": "imagenet_r_",
                     "ImgNA": "imagenet_a_", "ObjN": "objectnet_"}.items():
        for ood, field in {"Top1": "leaf_top1_acc", "Top5": "leaf_top5_acc"}.items():
            tgt = column(key, field)
            for name, x in ind.items():
                common = sorted(set(x) & set(tgt) & members)
                assert len(common) == len(members)
                left = np.array([x[model] for model in common])
                right = np.array([tgt[model] for model in common])
                prefix = '' if group == 'ALL' else group + '_'
                products[f'{prefix}{name}_{ood}_{tag}'] = float((left-left.mean()) @ (right-right.mean()))
                r = np.corrcoef(left, right)[0, 1]
                cells[f"{name}_{ood}_{tag}_PEA"] = float(abs(r))
                cells[f"{name}_{ood}_{tag}_R2"] = float(r * r)
    return cells

table11 = {f"{group}_{key}": value for group in ("VLM", "VM") for key, value in table(group).items()}
json.dump({"identified_key_table": "Table 2", "table2_values": table("ALL"), "table11_values": table11,
           "cross_products": products},
          open(sys.argv[2], "w"), indent=2)
print("wrote", 40 + len(table11), "cells")
PY
rm -rf "$work"
