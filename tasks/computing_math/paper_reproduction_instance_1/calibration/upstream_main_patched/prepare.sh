#!/usr/bin/env bash
set -euo pipefail
BASE=/media/user/data/agenthle/computing_math/paper_reproduction_instance_1/base
# The codebase's own main.py run on the cache, with the edits v1.1 runs made to get past its
# private paths: the model list from the cache's keys instead of /scratch/jiashi/llogit, torch.load
# with weights_only=False (PyTorch 2.6+ default), the shipped lowercase ImageNet agreement file, and
# the linear-probe section (its logs are under /home/jiashi) skipped. Its model-group loop runs the
# three groups its comment names (ALL_, VM_, VLM_; it ships with ALL_ only), so main.py's own
# VLM_filter_list splits the models, and the agreement section, which Table 2 and Table 11 do not
# use and which has no cached file for VM_ and VLM_, is skipped. Its own results dictionary
# (coefficient_metric_dict_ICML_dict, which main.py writes) is then read into results.json.
work="$BASE/output/upstream"
rm -rf "$work"; mkdir -p "$work"
unzip -q "$BASE/input/codebase.zip" -d "$work"
cd "$work/LCA-on-the-line-main"
python - <<'PY'
from pathlib import Path
p = Path("main.py"); s = p.read_text()
edits = [
    ("models_name_list=sorted(os.listdir(logit_folder_path))",
     "models_name_list=sorted(m for d in torch.load('ICML_dict_result_metric_dict', weights_only=False).values() for m in d)"),
    ("result_metric_dict=torch.load(metric_save_name)", "result_metric_dict=torch.load(metric_save_name, weights_only=False)"),
    ("linear_result_dict=parse_linear_model_result([model for model in models_name_list if find_key(model)=='imagenet'])",
     "linear_result_dict={key: [] for key in dataset_name_keys}"),
    ("imageNet_agreement_name=f'{pprefix}_agreement_dict_imageNet_{model_groups}'",
     "imageNet_agreement_name=f'{pprefix}_agreement_dict_imagenet_{model_groups}'"),
    ("for target_index,target_axis in enumerate([linear_model_OOD_Top1]):", "for target_index,target_axis in enumerate([]):"),
    ("for model_groups in ['ALL_']:", "for model_groups in ['ALL_','VM_','VLM_']:"),
    ("for target_index,target_axis in enumerate([top1_OOD,top5_OOD]):",
     """for target_index,target_axis in enumerate([top1_OOD,top5_OOD]):
                    products = coefficient_metric_dict[model_groups][dataset_name].setdefault('products', {})
                    for indicator, axis in [('LCA', indicator_axis), ('Top1', top1_imageNet)]:
                        left = np.array([value for model, value in axis])
                        right = np.array([value for model, value in target_axis])
                        products[indicator, ('Top1', 'Top5')[target_index]] = float((left-left.mean()) @ (right-right.mean()))"""),
    ("        if os.path.isfile(f'{imageNet_agreement_name}.npy'):",
     "        if True:\n            agreement_dict_imageNet={}\n        elif os.path.isfile(f'{imageNet_agreement_name}.npy'):"),
    ("            if os.path.isfile(f'{OOD_agreement_name}.npy'):",
     "            if True:\n                agreement_dict_OOD={}\n            elif os.path.isfile(f'{OOD_agreement_name}.npy'):"),
    ("                for target_index,target_axis in enumerate([agreement_dict_OOD]):",
     "                for target_index,target_axis in enumerate([]):"),
]
for old, new in edits:
    assert s.count(old) == 1, old
    s = s.replace(old, new)
p.write_text(s)
PY
MPLBACKEND=Agg python main.py > main.log 2>&1
python - "$BASE/output/results.json" <<'PY'
import json, sys, torch
coef = torch.load("coefficient_metric_dict_ICML_dict", weights_only=False)
tags = {"imagenetv2_": "ImgNv2", "imagenet_sketch_": "ImgNS", "imagenet_r_": "ImgNR", "imagenet_a_": "ImgNA", "objectnet_": "ObjN"}
products = {}


def cells(group):
    out = {}
    for key, tag in tags.items():
        for ood in ("Top1", "Top5"):
            entry = coef[group][key][f"__ImageNet LCA__{key[:-1]} {ood}__"]
            for name, stats in (("Top1", entry["baseline_metric"]), ("LCA", entry["ImageNet LCA"])):
                pearson, _kendall, _spearman, r2, _mae = stats
                prefix = '' if group == 'ALL_' else group
                products[f'{prefix}{name}_{ood}_{tag}'] = coef[group][key]['products'][name, ood]
                out[f"{name}_{ood}_{tag}_PEA"] = abs(float(pearson))
                out[f"{name}_{ood}_{tag}_R2"] = float(r2)
    return out


table11 = {f"{group[:-1]}_{k}": v for group in ("VLM_", "VM_") for k, v in cells(group).items()}
json.dump({"identified_key_table": "Table 2", "table2_values": cells("ALL_"), "table11_values": table11,
           "cross_products": products},
          open(sys.argv[1], "w"), indent=2)
print("wrote", 40 + len(table11), "cells from main.py's coefficient_metric_dict")
PY
