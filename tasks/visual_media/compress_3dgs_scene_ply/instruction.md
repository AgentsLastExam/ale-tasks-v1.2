The machine has 8 CPUs, 32 GB of memory, 20 GB of disk and one NVIDIA H100 GPU with 80 GB of memory, and no network access.

You are working on a Linux GPU neural-rendering benchmark.

Read these staged inputs first:
- `/media/user/data/agenthle/visual_media/compress_3dgs_scene_ply/base/input/task_prompt.md`
- `/media/user/data/agenthle/visual_media/compress_3dgs_scene_ply/base/input/baseline_results.json`
- `/media/user/data/agenthle/visual_media/compress_3dgs_scene_ply/base/input/scene_manifest.json`

Core visible asset roots:
- `/media/user/data/agenthle/visual_media/compress_3dgs_scene_ply/base/input/scene/point_cloud_30000.ply`
- `/media/user/data/agenthle/visual_media/compress_3dgs_scene_ply/base/input/scene/sparse/0`
- `/media/user/data/agenthle/visual_media/compress_3dgs_scene_ply/base/input/scene/images`

Pre-installed 3DGS rendering runtime (software entry points):
- `/media/user/data/agenthle/visual_media/compress_3dgs_scene_ply/base/software/python_3dgs.sh <script.py>` — Python with the official gaussian-splatting repo (`/opt/gaussian-splatting`) on PYTHONPATH and its CUDA extensions installed
- `/media/user/data/agenthle/visual_media/compress_3dgs_scene_ply/base/software/render_3dgs.sh --model_path <path> [...]` — official render.py wrapper
- `/media/user/data/agenthle/visual_media/compress_3dgs_scene_ply/base/software/README.md` — details on the installed runtime

Write your outputs only under `/media/user/data/agenthle/visual_media/compress_3dgs_scene_ply/base/output`.
Required output files:
- `/media/user/data/agenthle/visual_media/compress_3dgs_scene_ply/base/output/point_cloud_30000_compressed.ply`
- `/media/user/data/agenthle/visual_media/compress_3dgs_scene_ply/base/output/rendered_test_views/<holdout filename>` for every holdout filename in the manifest (for example `rendered_test_views/DSC05572.jpg`)
- `/media/user/data/agenthle/visual_media/compress_3dgs_scene_ply/base/output/results.json`
- `/media/user/data/agenthle/visual_media/compress_3dgs_scene_ply/base/output/compression_report.json`

Save each view as JPEG or lossless PNG. Keep the exact manifest filename, including `.jpg`, for either encoding. JPEG quality 75 or higher is recommended. Both encodings must meet the same rendering requirements in `task_prompt.md`.

`results.json` and `compression_report.json` must each be at most 1 MiB (1,048,576 bytes), including optional fields and whitespace. If either file exceeds this limit, the submission scores zero.

Important:
- the holdout filenames are public
- the visible JPGs for those holdout names are placeholders only
- only these output files are collected for grading, on a fresh machine with the same GPU and runtime

Complete the task fully autonomously; no user will intervene.
When finished, terminate all child processes you started.
The user will evaluate your performance based on your delivered artifacts.
