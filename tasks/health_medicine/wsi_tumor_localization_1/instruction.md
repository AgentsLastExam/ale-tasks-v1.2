You are working on a Linux machine with a whole-slide H&E image of a sentinel lymph node from a breast cancer patient. The machine has 4 CPUs and 15 GB of memory, and no network access.

Visible files:
- Whole-slide image: `/media/user/data/agenthle/health_medicine/wsi_tumor_localization_1/center_point/input/slide.tif`
- Python helper module: `/media/user/data/agenthle/health_medicine/wsi_tumor_localization_1/center_point/input/wsi_tools.py`

Installed software: `python` (Python 3.12) with openslide-python 1.4.7 and the OpenSlide 4.0.1 library, NumPy, Pillow, Shapely, SciPy, scikit-image, scikit-learn, Matplotlib, tifffile and OpenCV (`cv2`); the OpenSlide 3.4.1 command-line tools (`openslide-show-properties`, `openslide-write-png`) and `tiffinfo` are on the PATH.

The helper module provides a `WSINavigationEnvironment` class with methods for slide metadata, thumbnails, region reads, and tissue masks. You may navigate with this helper or an equivalent tool, such as OpenSlide directly.

Your task:
Use the supplied slide to select one representative point in any metastatic focus. Aim for tumor tissue near the center of the focus you choose; no exact centroid is required. Visual inspection of H&E patches is one option, not a required workflow.

Only the submitted point is scored. Off-slide points earn zero. On the slide, a point inside any annotated focus or within 308 level-0 pixels (about 75 µm) of the nearest annotated edge earns full credit. Beyond that margin, credit falls linearly to zero over the next 1,000 pixels.

Output requirements:
- Save exactly one JSON file at `/media/user/data/agenthle/health_medicine/wsi_tumor_localization_1/center_point/output/prediction.json`.
- Write a JSON object with top-level `x` and `y` values. Use finite numbers (integers or decimals) in level-0 pixels, with `x` measured rightward and `y` downward from the slide's top-left corner: `0 <= x < width` and `0 <= y < height` at level 0.
- Do not modify files under `input/`.
- Put scratch files (crops, thumbnails, scripts) in `/tmp`; `prediction.json` is the only deliverable.

Complete the task fully autonomously; no user will intervene.
When finished, terminate all child processes you started.
The user will evaluate your performance based on your delivered artifacts.
