You are working on a Linux machine with a whole-slide H&E image of a sentinel lymph node from a breast cancer patient. The machine has 4 CPUs and 15 GB of memory, and no network access.

Visible files:
- Whole-slide image: `/media/user/data/agenthle/health_medicine/wsi_tumor_localization_1/center_point/input/slide.tif`
- Python helper module: `/media/user/data/agenthle/health_medicine/wsi_tumor_localization_1/center_point/input/wsi_tools.py`

Installed software: `python` (Python 3.12) with openslide-python 1.4.7 and the OpenSlide 4.0.1 library, NumPy, Pillow, Shapely, SciPy, scikit-image, scikit-learn, Matplotlib, tifffile and OpenCV (`cv2`); the OpenSlide 3.4.1 command-line tools (`openslide-show-properties`, `openslide-write-png`) and `tiffinfo` are on the PATH.

The helper module provides a `WSINavigationEnvironment` class with methods for slide metadata, thumbnails, region reads, and tissue masks. Use those tools, plus visual inspection of H&E tissue patches, to navigate the slide and localize tumor metastasis.

Your task:
Find a representative level-0 coordinate near the center of the tumor metastasis. Write `{"x": <float>, "y": <float>}`. The point should lie in tumor tissue: full credit inside the metastasis or within 75 µm (about 300 level-0 pixels) of its edge, falling linearly to zero 1,000 pixels further out.

Output requirements:
- Save exactly one JSON file at `/media/user/data/agenthle/health_medicine/wsi_tumor_localization_1/center_point/output/prediction.json`.
- Use level-0 slide coordinates.
- Do not modify files under `input/`.
- Put scratch files (crops, thumbnails, scripts) in `/tmp`; `prediction.json` is the only deliverable.

Complete the task fully autonomously; no user will intervene.
When finished, terminate all child processes you started.
The user will evaluate your performance based on your delivered artifacts.
