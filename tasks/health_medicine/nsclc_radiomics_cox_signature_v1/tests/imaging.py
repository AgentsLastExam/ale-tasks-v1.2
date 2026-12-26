"""Recompute imaging measurements in the clean verifier, never from submitted files."""

import logging
import math
from multiprocessing import Pool

import numpy as np

from radiomic_model import MASK, RADIOMIC, require


def extraction_settings(names):
    from radiomics import getFeatureClasses

    available = getFeatureClasses()
    classes = {}
    types = {"Original": {}}
    for name in sorted(names):
        image, family, feature = RADIOMIC.fullmatch(name).groups()
        require(feature in available[family].getFeatureNames() and (image == "original" or family != "shape"),
                f"not an extractable feature: {name}")
        if image != "original":
            types["Wavelet"] = {}
        classes.setdefault(family, set()).add(feature)
    return {"imageType": types, "featureClass": {key: sorted(values) for key, values in classes.items()},
            "setting": {"binWidth": 25, "resampledPixelSpacing": None, "normalize": False,
                        "preCrop": True, "correctMask": True, "geometryTolerance": 0.001}}


def extract_batch(job):
    import SimpleITK as sitk

    root, patients, names, settings = job
    sitk.ProcessObject.SetGlobalDefaultNumberOfThreads(1)
    if settings:
        from radiomics.featureextractor import RadiomicsFeatureExtractor

        logging.getLogger("radiomics").setLevel(logging.ERROR)
        extractor = RadiomicsFeatureExtractor(settings)
    result = {}
    for patient in patients:
        mask_file = str(root / "masks" / f"{patient}.nii.gz")
        row = {}
        if names & MASK:
            mask = sitk.ReadImage(mask_file)
            region = sitk.GetArrayViewFromImage(mask) == 1
            row["mask_voxel_count"] = int(np.count_nonzero(region))
            row["mask_volume_mm3"] = row["mask_voxel_count"] * math.prod(mask.GetSpacing())
            if any(name.startswith("mask_centroid") for name in names):
                index = [float(axis.mean()) for axis in np.nonzero(region)[::-1]]
                center = mask.TransformContinuousIndexToPhysicalPoint(index)
                row.update(zip(("mask_centroid_x", "mask_centroid_y", "mask_centroid_z"), center))
            del region, mask
        if settings:
            values = extractor.execute(str(root / "images" / f"{patient}.nii.gz"), mask_file)
            for name in names - MASK:
                require(name in values, f"extractor did not return {name}")
                row[name] = float(values[name])
        result[patient] = row
    return result


def predictors(root, recipe, reference):
    patients = sorted(reference)
    names = {name for model in recipe["models"] for name in model["features"]}
    table = {patient: dict(reference[patient]) for patient in patients}
    needed = names - table[patients[0]].keys()
    if needed:
        settings = extraction_settings(needed - MASK) if needed - MASK else None
        jobs = [(root, patients[worker::4], needed, settings) for worker in range(4)]
        with Pool(4) as pool:
            for batch in pool.imap_unordered(extract_batch, jobs):
                for patient, values in batch.items():
                    table[patient].update(values)
    return table
