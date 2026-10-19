import json
import sys

import h5py
import numpy as np

pred_path = sys.argv[1]
src_path = sys.argv[2]

def normalize_attr(value):
    if hasattr(value, "tolist"):
        value = value.tolist()
    if isinstance(value, bytes):
        return value.decode("utf-8")
    if isinstance(value, list):
        return [normalize_attr(item) for item in value]
    return value

def attrs_dict(obj):
    return {key: normalize_attr(obj.attrs[key]) for key in sorted(obj.attrs.keys())}

def collect_structure(handle):
    groups = []
    datasets = []

    def visitor(name, obj):
        if not name:
            return
        if isinstance(obj, h5py.Group):
            groups.append(name)
        elif isinstance(obj, h5py.Dataset):
            datasets.append(name)

    handle.visititems(visitor)
    return sorted(groups), sorted(datasets)

def limited_append(errors, message):
    if len(errors) < 12:
        errors.append(message)

errors = []
with h5py.File(src_path, "r") as src_handle, h5py.File(pred_path, "r") as pred_handle:
    src_groups, src_datasets = collect_structure(src_handle)
    pred_groups, pred_datasets = collect_structure(pred_handle)

    if src_groups != pred_groups:
        limited_append(errors, "group_structure_mismatch")
    if src_datasets != pred_datasets:
        limited_append(errors, "dataset_structure_mismatch")

    if attrs_dict(src_handle) != attrs_dict(pred_handle):
        limited_append(errors, "root_attrs_mismatch")

    if "points" not in pred_handle or "points" not in src_handle:
        limited_append(errors, "missing_points_dataset")
    else:
        src_points = src_handle["points"]
        pred_points = pred_handle["points"]
        if tuple(pred_points.shape) != tuple(src_points.shape):
            limited_append(errors, "points_shape_mismatch")
        if str(pred_points.dtype) != str(src_points.dtype):
            limited_append(errors, "points_dtype_mismatch")
        if not np.isnan(pred_points[:, 0, :]).all():
            limited_append(errors, "sentinel_not_all_nan")
        if attrs_dict(src_points) != attrs_dict(pred_points):
            limited_append(errors, "points_attrs_mismatch")

    for group_path in src_groups:
        if group_path not in pred_handle:
            continue
        if attrs_dict(src_handle[group_path]) != attrs_dict(pred_handle[group_path]):
            limited_append(errors, f"group_attrs_mismatch:{group_path}")

    for dataset_path in src_datasets:
        if dataset_path == "points" or dataset_path not in pred_handle:
            continue
        src_dataset = src_handle[dataset_path]
        pred_dataset = pred_handle[dataset_path]
        if tuple(src_dataset.shape) != tuple(pred_dataset.shape):
            limited_append(errors, f"dataset_shape_mismatch:{dataset_path}")
            continue
        if str(src_dataset.dtype) != str(pred_dataset.dtype):
            limited_append(errors, f"dataset_dtype_mismatch:{dataset_path}")
            continue
        if attrs_dict(src_dataset) != attrs_dict(pred_dataset):
            limited_append(errors, f"dataset_attrs_mismatch:{dataset_path}")
        if not np.array_equal(src_dataset[...], pred_dataset[...]):
            limited_append(errors, f"dataset_data_mismatch:{dataset_path}")

print(json.dumps({"ok": not errors, "errors": errors}))
raise SystemExit(0 if not errors else 1)
