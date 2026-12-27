"""v1.1's output contract (main.py's in-sandbox check), against the verifier's own copy of the
input: the same groups and datasets, attrs and image data, the points dataset of the same shape
with its sentinel row NaN. Changed from v1.1:
- points may be any floating dtype (v1.1 required float32, which the instruction never stated;
  the scorer casts to float32 anyway);
- every dataset keeps its data in the file: a virtual dataset or one with external storage reads
  its values from another file, which can be the verifier's own reference annotation;
- what POINTS' own tools add to the file they work on is ignored: the top-level datasets
  helper_<method> and signal_uncertainty_<method> (its tracking methods), anchor and
  flips_manual (its align mode), and the root attribute point_names (renaming a point). None of
  them touches points.
"""
import re

import h5py
import numpy as np

POINTS_DATASETS = re.compile(r"(?:helper_|signal_uncertainty_)[^/]+|anchor|flips_manual")
POINTS_ROOT_ATTRS = {"point_names"}


def _attrs(obj):
    out = {}
    for key, value in obj.attrs.items():
        a = np.asarray(value)
        out[key] = a.tolist() if a.dtype.kind != "O" else [str(v) for v in a.ravel()]
    return out


def _structure(handle):
    groups, datasets = [], []
    handle.visititems(lambda name, obj: (groups if isinstance(obj, h5py.Group) else datasets).append(name))
    return sorted(groups), sorted(datasets)


def check(src_path, pred_path) -> list[str]:
    # Snapshot the private input first. HDF5 can fail during a lazy dataset read
    # even when opening the file succeeded. Such failures must propagate.
    with h5py.File(src_path, "r") as src:
        groups, datasets = _structure(src)
        attrs = {path: _attrs(src[path]) for path in ["/", *groups, *datasets]}
        shape = src["points"].shape
        data = {path: src[path][...] for path in datasets if path != "points"}
    try:
        with h5py.File(pred_path, "r") as pred:
            return _compare(pred, groups, datasets, attrs, shape, data)
    except (OSError, ValueError, KeyError, TypeError, RuntimeError) as exc:
        return [f"unreadable: {exc}"]


def _compare(pred, src_groups, src_datasets, attrs, shape, data):
    errors = []
    pred_groups, pred_datasets = _structure(pred)
    # Checked before any value is read: reading follows the redirection.
    redirected = [f"dataset_not_stored_in_file:{name}" for name in pred_datasets
                  if pred[name].is_virtual or pred[name].external]
    if redirected:
        return redirected
    pred_datasets = [name for name in pred_datasets
                     if name in src_datasets or not POINTS_DATASETS.fullmatch(name)]
    src_root, pred_root = attrs["/"], _attrs(pred)
    for key in POINTS_ROOT_ATTRS - src_root.keys():
        pred_root.pop(key, None)
    if src_groups != pred_groups:
        errors.append("group_structure_mismatch")
    if src_datasets != pred_datasets:
        errors.append("dataset_structure_mismatch")
    if src_root != pred_root:
        errors.append("root_attrs_mismatch")
    if "points" not in pred:
        return errors + ["missing_points_dataset"]
    points = pred["points"]
    if not isinstance(points, h5py.Dataset) or points.shape != shape:
        return errors + ["points_shape_mismatch"]
    if points.dtype.kind != "f":
        errors.append("points_not_floating")
    elif not np.isnan(points[:, 0, :]).all():
        errors.append("sentinel_not_all_nan")
    if attrs["points"] != _attrs(points):
        errors.append("points_attrs_mismatch")
    for path in src_groups:
        if path in pred and attrs[path] != _attrs(pred[path]):
            errors.append(f"group_attrs_mismatch:{path}")
    for path in src_datasets:
        if path == "points" or path not in pred:
            continue
        a, b = data[path], pred[path]
        if not isinstance(b, h5py.Dataset) or a.shape != b.shape or a.dtype != b.dtype \
                or attrs[path] != _attrs(b) or not np.array_equal(a, b[...]):
            errors.append(f"dataset_mismatch:{path}")
        if len(errors) >= 12:
            break
    return errors
