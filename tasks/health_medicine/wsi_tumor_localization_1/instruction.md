You are working on a Linux VM with a CAMELYON16 whole-slide pathology image.

Visible files:
- Whole-slide image: `/home/user/wsi_tumor_localization_1/center_point/input/tumor_001.tif`
- Python helper module: `/home/user/wsi_tumor_localization_1/center_point/input/wsi_tools.py`
- Optional runtime dependency manifest: `/home/user/wsi_tumor_localization_1/center_point/input/runtime_env/pyproject.toml`

The helper module provides a `WSINavigationEnvironment` class with methods for slide metadata, thumbnails, region reads, and tissue masks. Use those tools, plus visual inspection of H&E tissue patches, to navigate the slide and localize tumor metastasis.

Your task for this variant:
Find a representative level-0 coordinate near the center of the tumor metastasis. Write `{"x": <float>, "y": <float>}`.

Output requirements:
- Save exactly one JSON file at `/home/user/wsi_tumor_localization_1/center_point/output/prediction.json`.
- Use level-0 slide coordinates.
- Do not modify files under `input/`.
- Do not write outside your assigned output directory.
