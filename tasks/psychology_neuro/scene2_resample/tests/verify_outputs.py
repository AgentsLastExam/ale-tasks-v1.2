#!/usr/bin/env python
"""Score ROI membership and map statistics against verifier-owned references."""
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
REFERENCE_ROI = Path(__file__).parent / 'assets' / 'reference_roi.nii.gz'


class RowCountError(ValueError):
    """The statistics table does not contain exactly one ROI row."""


def read_stats(path: Path):
    with path.open('r', encoding='utf-8-sig', newline='') as handle:
        rows = csv.DictReader(handle)
        row = next(rows, None)
        if row is None or next(rows, None) is not None:
            raise RowCountError('Expected one ROI row')
    return {key: float(row[key]) for key in STAT_KEYS}


def _derived_ok(value, ref):
    return math.isfinite(value) and abs(value - ref) <= TOL


def _csv_ok(key, value, ref):
    if not math.isfinite(value):
        return False
    if key == 'voxel_count':
        return value == ref
    return abs(value - ref) <= CSV_RTOL * abs(ref)


def stats_in_mask(stat_data, mask):
    values = stat_data[mask]
    return {'mean': float(values.mean()), 'max': float(values.max()), 'voxel_count': values.size}


def score_roi(stat_data, mask, target, reference, csv_path):
    mismatches = int(np.count_nonzero(mask != target))
    mask_errors = ['mask_membership_mismatch'] if mismatches else []
    derived = stats_in_mask(stat_data, mask)
    mask_errors.extend(f'derived_{key}_mismatch' for key in STAT_KEYS
                       if not _derived_ok(derived[key], reference[key]))

    try:
        agent_csv = read_stats(csv_path)
    except RowCountError:
        csv_errors = ['expected_one_stats_row']
    except (OSError, KeyError, TypeError, ValueError, csv.Error):
        csv_errors = ['unreadable_stats_csv']
    else:
        csv_errors = [f'csv_{key}_mismatch' for key in STAT_KEYS
                      if not _csv_ok(key, agent_csv[key], reference[key])]

    mask_score = 0.0 if mask_errors else 0.7
    csv_score = 0.0 if csv_errors else 0.3
    score = mask_score + csv_score
    return {'score': score, 'passed': score == 1.0, 'mask_score': mask_score,
            'csv_score': csv_score, 'mask_mismatched_voxels': mismatches,
            'reasons': mask_errors + csv_errors or ['ok']}


def load_nifti(path: Path):
    image = nib.load(str(path))
    data = np.asanyarray(image.dataobj)
    return data, np.asarray(image.affine, dtype=np.float64)


def load_reference(statmap, ref_dir):
    stat_data, stat_affine = load_nifti(statmap)
    target_data, target_affine = load_nifti(REFERENCE_ROI)
    if stat_data.shape != target_data.shape or not np.allclose(stat_affine, target_affine):
        raise ValueError('Private ROI and statistical map grids disagree')
    target = target_data > 0.5
    if not target.any() or not np.isfinite(target_data).all():
        raise ValueError('Invalid private ROI')
    reference = read_stats(ref_dir / 'scene2_stats.csv')
    expected = stats_in_mask(stat_data, target)
    if not all(_derived_ok(expected[key], reference[key]) for key in STAT_KEYS):
        raise ValueError('Private ROI statistics disagree with reference CSV')
    return stat_data, stat_affine, target, reference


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

    stat_data, stat_affine, target, reference = load_reference(Path(args.statmap), ref_dir)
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

    print(json.dumps(score_roi(stat_data, mask, target, reference, out_dir / 'scene2_stats.csv')))


if __name__ == '__main__':
    main()
