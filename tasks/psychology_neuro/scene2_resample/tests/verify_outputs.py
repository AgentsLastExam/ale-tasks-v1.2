#!/usr/bin/env python
# Patched copy of v1.1 tasks/psychology_neuro/scene2_resample/scripts/verify_outputs.py (2e91edd).
# Changes, and nothing else:
#   F3  every statistic must be finite (NaN/inf no longer pass the tolerance test)
#   F5  NIfTI files are loaded with nibabel (any NIfTI-1/2 datatype; sform, else qform)
#   F6  the agent CSV's mean and max are compared with a relative tolerance of 1e-4,
#       voxel_count exactly; statistics derived here from the mask keep the 1e-6 tolerance
#   F9  CSV files are read as utf-8-sig (a leading byte-order mark is ignored)
#   F4  the statmap is read from --statmap (a read-only tests/assets copy), not the solver's input/
import argparse
import csv
import json
import math
from pathlib import Path

import nibabel as nib
import numpy as np
from PIL import Image

TOL = 1e-6
CSV_RTOL = 1e-4
STAT_KEYS = ('mean', 'max', 'voxel_count')


def read_stats(path: Path):
    with path.open('r', encoding='utf-8-sig', newline='') as handle:
        row = next(csv.DictReader(handle))
    return {key: float(row[key]) for key in STAT_KEYS}


def _derived_ok(value, ref):
    return math.isfinite(value) and abs(value - ref) <= TOL


def _csv_ok(key, value, ref):
    if not math.isfinite(value):
        return False
    if key == 'voxel_count':
        return value == ref
    return abs(value - ref) <= CSV_RTOL * abs(ref)


def score_stats(derived, reference, agent_csv):
    reasons = []
    derived_ok = True
    csv_ok = agent_csv is not None
    if not csv_ok:
        reasons.append('unreadable_stats_csv')

    for key in STAT_KEYS:
        if not _derived_ok(derived[key], reference[key]):
            derived_ok = False
            reasons.append(f'derived_{key}_mismatch')
        if csv_ok and not _csv_ok(key, agent_csv[key], reference[key]):
            csv_ok = False
            reasons.append(f'csv_{key}_mismatch')

    score = (0.7 if derived_ok else 0.0) + (0.3 if csv_ok else 0.0)
    return {'score': score, 'passed': score == 1.0, 'reasons': reasons or ['ok']}


def load_nifti(path: Path):
    image = nib.load(str(path))
    data = np.asanyarray(image.dataobj)
    return data, np.asarray(image.affine, dtype=np.float64)


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('--task-name')
    parser.add_argument('--statmap', required=True)
    parser.add_argument('--reference-dir', required=True)
    parser.add_argument('--output-dir', required=True)
    args = parser.parse_args()

    ref_dir = Path(args.reference_dir)
    out_dir = Path(args.output_dir)
    required = ('roi_mask_2mm_nn.nii.gz', 'resample_settings.png', 'scene2_stats.csv')
    missing = [name for name in required if not (out_dir / name).exists()]
    if missing:
        print(json.dumps({'score': 0.0, 'reasons': [f'missing:{name}' for name in missing]}))
        return

    try:
        with Image.open(out_dir / 'resample_settings.png') as image:
            image.verify()
    except (OSError, SyntaxError):
        print(json.dumps({'score': 0.0, 'reasons': ['unreadable_resample_settings_png']}))
        return

    stat_data, stat_affine = load_nifti(Path(args.statmap))
    try:
        mask_data, mask_affine = load_nifti(out_dir / 'roi_mask_2mm_nn.nii.gz')
    except Exception as exc:  # nibabel raises several types for unreadable files
        print(json.dumps({'score': 0.0, 'reasons': [f'unreadable_nifti:{type(exc).__name__}']}))
        return

    if mask_data.shape != stat_data.shape:
        print(json.dumps({'score': 0.0, 'reasons': ['mask_shape_mismatch']}))
        return
    if not np.allclose(mask_affine, stat_affine):
        print(json.dumps({'score': 0.0, 'reasons': ['mask_affine_mismatch']}))
        return

    mask = mask_data > 0.5
    if mask.sum() == 0:
        print(json.dumps({'score': 0.0, 'reasons': ['empty_mask']}))
        return

    values = stat_data[mask]
    derived = {
        'mean': float(values.mean()),
        'max': float(values.max()),
        'voxel_count': float(mask.sum()),
    }
    reference = read_stats(ref_dir / 'scene2_stats.csv')
    try:
        agent_csv = read_stats(out_dir / 'scene2_stats.csv')
    except (OSError, StopIteration, KeyError, TypeError, ValueError, csv.Error):
        agent_csv = None
    print(json.dumps(score_stats(derived, reference, agent_csv)))


if __name__ == '__main__':
    main()
