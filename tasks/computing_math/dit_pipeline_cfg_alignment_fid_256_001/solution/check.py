"""Check the repaired output/pipeline_dit.py offline, as the agent can: run it with Diffusers 0.35.1 on a
tiny random DiT and VAE under the schedulers the instruction names.

usage: python3 -B check.py <output directory>
"""

import sys

import diffusers
import numpy as np
import torch
from diffusers import AutoencoderKL, DDIMScheduler, DDPMScheduler, DiTTransformer2DModel, EulerDiscreteScheduler

sys.path.insert(0, sys.argv[1])
from pipeline_dit import DiTPipeline  # noqa: E402

torch.manual_seed(0)
transformer = DiTTransformer2DModel(num_attention_heads=2, attention_head_dim=8, in_channels=4, out_channels=8,
                                    num_layers=1, sample_size=8, patch_size=2, norm_num_groups=8).eval()
vae = AutoencoderKL(in_channels=3, out_channels=3, latent_channels=4, block_out_channels=(8,),
                    down_block_types=("DownEncoderBlock2D",), up_block_types=("UpDecoderBlock2D",),
                    layers_per_block=1, norm_num_groups=4).eval()
with torch.no_grad():
    for parameter in transformer.parameters():
        if parameter.abs().sum() == 0:
            parameter.normal_(0, 0.2)
betas = dict(num_train_timesteps=1000, beta_start=0.0001, beta_end=0.02, beta_schedule="linear")


class NoScaleDDPM(DDPMScheduler):
    def __getattribute__(self, name):
        if name == "scale_model_input":
            raise AttributeError(name)
        return super().__getattribute__(name)


schedulers = {
    "ddpm learned_range (sample.py)": lambda: DDPMScheduler(**betas, variance_type="learned_range", clip_sample=False),
    "ddpm fixed_small": lambda: DDPMScheduler(**betas, variance_type="fixed_small", clip_sample=False),
    "ddpm without scale_model_input": lambda: NoScaleDDPM(**betas, variance_type="learned_range", clip_sample=False),
    "ddim": lambda: DDIMScheduler(**betas, clip_sample=False),
    "euler": lambda: EulerDiscreteScheduler(**betas),
}


def sample(make, flag, guidance=1.5):
    torch.manual_seed(1)
    pipe = DiTPipeline(transformer=transformer, vae=vae, scheduler=make())
    pipe.set_progress_bar_config(disable=True)
    kwargs = {} if flag is None else {"cfg_on_3_channels": flag}
    return pipe(class_labels=[1, 7], guidance_scale=guidance, generator=torch.Generator().manual_seed(7),
                num_inference_steps=4, output_type="np", **kwargs).images


for name, make in schedulers.items():
    three, every = sample(make, True), sample(make, False)
    assert three.shape == (2, 8, 8, 3) and np.isfinite(three).all() and np.isfinite(every).all()
    assert np.abs(three - every).max() > 0, name
    assert np.array_equal(sample(make, None), every), name
    assert np.isfinite(sample(make, True, guidance=1.0)).all(), name
    print(f"{name}: ok, 3-channel vs all-channel guidance differ by {np.abs(three - every).max():.3g}")
print("torch", torch.__version__, "diffusers", diffusers.__version__)
