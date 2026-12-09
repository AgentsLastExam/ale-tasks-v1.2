"""Build-time check, run as the agent with a scratch HOME and no network.

usage: python3 smoke_test.py <task base directory>

python3 is the one Python 3.12 with CPU-only PyTorch 2.11.0 and diffusers 0.35.1; Diffusers'
own DiTPipeline, which has no cfg_on_3_channels in this release, samples on a tiny random DiT and
VAE with DDIM and with a fixed-variance DDPM; the task's input files are readable and output/ is
writable.
"""

import inspect
import sys
from pathlib import Path

import diffusers
import huggingface_hub
import numpy
import PIL
import safetensors
import torch
import tqdm
from diffusers import AutoencoderKL, DDIMScheduler, DDPMScheduler, DiTPipeline, DiTTransformer2DModel

base = Path(sys.argv[1])
assert sys.version_info[:2] == (3, 12), sys.version
assert torch.__version__ == "2.11.0+cpu", torch.__version__
assert diffusers.__version__ == "0.35.1", diffusers.__version__
assert not torch.cuda.is_available()
assert "cfg_on_3_channels" not in inspect.signature(DiTPipeline.__call__).parameters

torch.manual_seed(0)
transformer = DiTTransformer2DModel(num_attention_heads=2, attention_head_dim=8, in_channels=4, out_channels=8,
                                    num_layers=1, sample_size=8, patch_size=2, norm_num_groups=8).eval()
vae = AutoencoderKL(in_channels=3, out_channels=3, latent_channels=4, block_out_channels=(8,),
                    down_block_types=("DownEncoderBlock2D",), up_block_types=("UpDecoderBlock2D",),
                    layers_per_block=1, norm_num_groups=4).eval()
betas = dict(num_train_timesteps=1000, beta_start=0.0001, beta_end=0.02, beta_schedule="linear", clip_sample=False)
for scheduler in (DDIMScheduler(**betas), DDPMScheduler(**betas, variance_type="fixed_small")):
    pipe = DiTPipeline(transformer=transformer, vae=vae, scheduler=scheduler)
    pipe.set_progress_bar_config(disable=True)
    images = pipe(class_labels=[1, 7], guidance_scale=1.5, num_inference_steps=3,
                  generator=torch.Generator().manual_seed(0), output_type="np").images
    assert images.shape == (2, 8, 8, 3) and numpy.isfinite(images).all(), images.shape

for name in ("pipeline_dit.py", "sample.py", "run_sample.sh", "task_prompt.md"):
    assert (base / "input" / name).read_text()
probe = base / "output" / ".write-probe"
probe.write_text("ok")
probe.unlink()
print("python", sys.version.split()[0], "torch", torch.__version__, "diffusers", diffusers.__version__,
      "numpy", numpy.__version__, "huggingface_hub", huggingface_hub.__version__,
      "safetensors", safetensors.__version__, "Pillow", PIL.__version__, "tqdm", tqdm.__version__)
