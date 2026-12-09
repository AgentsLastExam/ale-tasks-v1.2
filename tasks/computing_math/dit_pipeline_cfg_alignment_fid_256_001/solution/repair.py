"""Repair the starter pipeline in place, the way an agent would edit it.

usage: python repair.py <output/pipeline_dit.py, a copy of input/pipeline_dit.py>

Each edit replaces one passage of Diffusers 0.35.1's pipeline_dit.py and fails if the passage is
not there exactly once:
- absolute diffusers imports, so the file imports on its own;
- cfg_on_3_channels: bool = False, guiding the first three channels when True;
- the initial noise scaled by scheduler.init_noise_sigma, as Diffusers' pipelines do;
- scale_model_input only when the scheduler has it, and only for the transformer's input: step
  gets the unscaled sample;
- the variance half dropped only for a scheduler that does not learn the variance.
"""

import sys
from pathlib import Path

EDITS = [
    ("""from ...models import AutoencoderKL, DiTTransformer2DModel
from ...schedulers import KarrasDiffusionSchedulers
from ...utils import is_torch_xla_available
from ...utils.torch_utils import randn_tensor
from ..pipeline_utils import DiffusionPipeline, ImagePipelineOutput
""", """from diffusers.models import AutoencoderKL, DiTTransformer2DModel
from diffusers.pipelines.pipeline_utils import DiffusionPipeline, ImagePipelineOutput
from diffusers.schedulers import KarrasDiffusionSchedulers
from diffusers.utils import is_torch_xla_available
from diffusers.utils.torch_utils import randn_tensor
"""),
    ("""        guidance_scale: float = 4.0,
        generator:""", """        guidance_scale: float = 4.0,
        cfg_on_3_channels: bool = False,
        generator:"""),
    ("""                `prompt` at the expense of lower image quality. Guidance scale is enabled when `guidance_scale > 1`.
""", """                `prompt` at the expense of lower image quality. Guidance scale is enabled when `guidance_scale > 1`.
            cfg_on_3_channels (`bool`, *optional*, defaults to `False`):
                Apply classifier-free guidance only to the first three predicted channels, as the original DiT
                implementation does for its FID-256 results; the remaining channels keep the conditional
                prediction. `False` guides every latent channel.
"""),
    ("""            dtype=self.transformer.dtype,
        )
        latent_model_input""", """            dtype=self.transformer.dtype,
        )
        latents = latents * getattr(self.scheduler, "init_noise_sigma", 1.0)
        latent_model_input"""),
    ("""            latent_model_input = self.scheduler.scale_model_input(latent_model_input, t)
""", """            # the transformer gets the scaled input; the scheduler keeps stepping the unscaled sample
            model_input = latent_model_input
            if hasattr(self.scheduler, "scale_model_input"):
                model_input = self.scheduler.scale_model_input(latent_model_input, t)
"""),
    ("""                latent_model_input, timestep=timesteps, class_labels=class_labels_input
""", """                model_input, timestep=timesteps, class_labels=class_labels_input
"""),
    ("""                eps, rest = noise_pred[:, :latent_channels], noise_pred[:, latent_channels:]
""", """                cfg_channels = 3 if cfg_on_3_channels else latent_channels
                eps, rest = noise_pred[:, :cfg_channels], noise_pred[:, cfg_channels:]
"""),
    ("""            # learned sigma
            if self.transformer.config.out_channels // 2 == latent_channels:
""", """            # learned sigma: keep it for a scheduler that uses it, drop it for a fixed-variance one
            variance_type = getattr(self.scheduler.config, "variance_type", None)
            if noise_pred.shape[1] == 2 * latent_channels and variance_type not in ("learned", "learned_range"):
"""),
]

path = Path(sys.argv[1])
text = path.read_text()
for old, new in EDITS:
    if text.count(old) != 1:
        raise SystemExit(f"expected passage not found exactly once:\n{old}")
    text = text.replace(old, new)
path.write_text(text)
