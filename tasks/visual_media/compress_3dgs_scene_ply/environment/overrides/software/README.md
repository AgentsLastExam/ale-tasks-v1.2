Pre-installed 3D Gaussian Splatting runtime.

Runtime: graphdeco-inria/gaussian-splatting @ 472689c0dc70417448fb451bf529ae532d32c095
Install location: /opt/gaussian-splatting (read-only; copy it if you want to change it)
CUDA extensions: diff-gaussian-rasterization @ 59f5f77, simple-knn @ 44f7642
  (installed in the system Python)
PyTorch: 2.7.0+cu128, torchvision 0.22.0+cu128, Python 3.12 (`python`)
GPU: NVIDIA H100 (80 GB)
LPIPS weights (VGG, AlexNet, SqueezeNet) are cached in $TORCH_HOME (/opt/torch-home).

Entry points:
  software/python_3dgs.sh  - Python with /opt/gaussian-splatting on PYTHONPATH. Pass any .py script.
  software/render_3dgs.sh  - Official render.py. Pass --model_path and other args.

The PYTHONPATH includes the 3DGS repo root so you can import:
  from gaussian_renderer import render, GaussianModel
  from scene import Scene
  from arguments import ModelParams, PipelineParams
