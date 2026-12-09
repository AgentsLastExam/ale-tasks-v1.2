You are analyzing a yeast colony plate image on a Linux machine with 4 CPUs and no network access.

## Your Task
Detect the red yeast colonies growing on the agar plate while excluding white dots and other visual noise.

## Visible Inputs
- Plate image: `/media/user/data/agenthle/life_sciences/yeast_colony_detection/base/input/6-1.jpg`
- Plate-region mask: `/media/user/data/agenthle/life_sciences/yeast_colony_detection/base/input/PlateTemplate.png` (1112 x 1116 px like the image; white marks the plate region; use it as given, without realigning it)

## Software
- CellProfiler 4.2.8, headless (no GUI): `/media/user/data/agenthle/life_sciences/yeast_colony_detection/base/software/cellprofiler`, also `cellprofiler` on the PATH, runs pipelines with `cellprofiler -c -r -p <pipeline.cppipe> -i <input dir> -o <output dir>`. Its own Python 3.10, `/opt/cellprofiler-4.2.8/bin/python`, imports `cellprofiler_core`.
- `python` (Python 3.12) has NumPy, SciPy, scikit-image, scikit-learn, pandas, Matplotlib and Pillow installed.
- ImageMagick (`identify`, `convert`).

## What You Must Do
1. Use the plate image and mask to identify red yeast colonies inside the plate region.
2. Build your detection with CellProfiler 4.2.8 or another image-analysis workflow available in this environment.
3. Count the detected red colonies.
4. Save all required outputs under `/media/user/data/agenthle/life_sciences/yeast_colony_detection/base/output`.

## What Counts as a Red Colony
- A colony with visible pink-to-red pigment is a red colony. Cream, yellowish and white colonies and white dots are not.
- Very pale pink colonies, and pale peach or beige colonies with only a faint warm tint, are borderline: reporting them or leaving them out are both accepted. Salmon-pink colonies with plain pigment are red.
- A colony counts when its centroid lies inside the plate-region mask, including a colony that crosses the mask edge. Colonies whose centroid lies outside the mask do not count.
- Report one row per colony: two touching colonies are two rows, and one colony must not be reported twice.

## Required Outputs
- JSON count file: `/media/user/data/agenthle/life_sciences/yeast_colony_detection/base/output/answer.json`
  - exact schema: `{"colony_count": <integer>}`
- Measurement CSV: `/media/user/data/agenthle/life_sciences/yeast_colony_detection/base/output/measurements/RedColonies.csv`
  - include one row per detected red colony
  - include numeric centroid columns named `Location_Center_X` and `Location_Center_Y` (pixel coordinates in `6-1.jpg`: X is the column, Y the row)
  - include `ObjectNumber` if your workflow can provide it
- Optionally, keep your pipeline or scripts under `/media/user/data/agenthle/life_sciences/yeast_colony_detection/base/output/workflow/`; they are not scored.

## Evaluation
Each CSV row is matched to at most one colony of a hidden annotation of the plate, within 8 px (about one colony radius) of that colony's centre. The result passes when:
- `colony_count` equals the number of CSV rows;
- at most 2 red colonies have no matching row;
- at most 2 rows are wrong: a row on no red or borderline colony (white dots, cream or white colonies, empty agar, outside the mask) or a second row on a colony that already has one.

## Constraints
- Do not modify files under `/media/user/data/agenthle/life_sciences/yeast_colony_detection/base/input`.
- Base your result on the two input files; the installed software and its documentation may be read freely.
- Keep task-produced files inside `/media/user/data/agenthle/life_sciences/yeast_colony_detection/base/output` (or a temporary directory).

Complete the task fully autonomously; no user will intervene.
When finished, terminate all child processes you started.
The user will evaluate your performance based on your delivered artifacts.
