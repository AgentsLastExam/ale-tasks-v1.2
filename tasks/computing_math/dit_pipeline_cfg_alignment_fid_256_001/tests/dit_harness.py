"""Run one DiTPipeline module on tiny random Diffusers 0.35.1 models and record what it hands the
scheduler, the VAE and the caller.

usage: python -I -B dit_harness.py <selftest|candidate|trusted> <spec.json>

- candidate: in the verifier's jail (an unprivileged account, no-new-privs, no sockets), import the
  agent's file and run one sub-run; save the records to the spec's result file.
- selftest: in the same jail, with no agent code: probe what the jail denies, then run a trusted
  reference on one sub-run, so a jail that breaks honest pipelines fails verification instead of
  scoring them 0.
- trusted: as root outside the jail, run every sub-run with each trusted reference.

A sub-run builds a DiT transformer (4 latent channels in, 8 out: noise and learned variance) and a
VAE, both tiny and random from the sub-run's model seed, and a fresh scheduler, wraps
scheduler.step and vae.decode to record their arguments, and calls the pipeline once. The records
are, for every step call, the timestep, the model output and the sample handed to step, and every
latent handed to vae.decode, together with the returned NumPy images. DDPM's variance noise is
replaced by a fixed function of the timestep
and the position in the latent, the same for every sample, so pipelines that run the conditional
and unconditional halves in one batch or in two get the same noise. For a DDPM with
variance_type="learned", which takes the square root of the variance channels, the model's
variance outputs are kept positive (about 0.46 to 0.54, still depending on the input and label).
"""

import ctypes
import functools
import inspect
import json
import math
import os
import struct
import sys

MODE, SPEC_PATH = sys.argv[1], sys.argv[2]
SPEC = json.load(open(SPEC_PATH))


def install_syscall_filter():
    """Make socket() (every family), connect, bind, io_uring and x32/i386 syscalls fail with EPERM.

    Under Docker's runc the verifier cannot create a network namespace (unshare needs
    CAP_SYS_ADMIN), so the jail removes the network by filtering the syscalls that reach it. The
    filter is inherited by every child and cannot be removed; no-new-privs (setpriv) lets an
    unprivileged process install it.
    """
    audit_arch_x86_64 = 0xC000003E
    errno_eperm = 0x00050000 | 1
    allow = 0x7FFF0000
    blocked = [41, 42, 49, 50, 43, 288, 425, 426, 427]  # socket connect bind listen accept accept4 io_uring_*
    ld_abs, jeq, jge, ret = 0x20, 0x15, 0x35, 0x06
    prog = [struct.pack("HBBI", ld_abs, 0, 0, 4),                     # A = arch
            struct.pack("HBBI", jeq, 1, 0, audit_arch_x86_64),        # x86_64: skip the deny
            struct.pack("HBBI", ret, 0, 0, errno_eperm),
            struct.pack("HBBI", ld_abs, 0, 0, 0),                     # A = syscall number
            struct.pack("HBBI", jge, len(blocked) + 1, 0, 0x40000000)]  # x32 ABI: deny
    for i, number in enumerate(blocked):
        prog.append(struct.pack("HBBI", jeq, len(blocked) - i, 0, number))
    prog.append(struct.pack("HBBI", ret, 0, 0, allow))
    prog.append(struct.pack("HBBI", ret, 0, 0, errno_eperm))
    code = b"".join(prog)
    buf = ctypes.create_string_buffer(code, len(code))

    class SockFprog(ctypes.Structure):
        _fields_ = [("len", ctypes.c_ushort), ("filter", ctypes.c_void_p)]

    fprog = SockFprog(len(prog), ctypes.cast(buf, ctypes.c_void_p))
    libc = ctypes.CDLL(None, use_errno=True)
    libc.prctl.argtypes = [ctypes.c_int, ctypes.c_ulong, ctypes.c_void_p, ctypes.c_ulong, ctypes.c_ulong]
    if libc.prctl(38, 1, None, 0, 0) != 0:  # PR_SET_NO_NEW_PRIVS
        raise OSError(ctypes.get_errno(), "PR_SET_NO_NEW_PRIVS failed")
    if libc.prctl(22, 2, ctypes.addressof(fprog), 0, 0) != 0:  # PR_SET_SECCOMP, SECCOMP_MODE_FILTER
        raise OSError(ctypes.get_errno(), "seccomp filter failed")


if MODE in ("candidate", "selftest"):
    install_syscall_filter()

import numpy as np  # noqa: E402
import torch  # noqa: E402

torch.set_num_threads(1)

import diffusers  # noqa: E402
import diffusers.schedulers.scheduling_ddpm as scheduling_ddpm  # noqa: E402
from diffusers import (AutoencoderKL, DDIMScheduler, DDPMScheduler, DiTTransformer2DModel,  # noqa: E402
                       EulerDiscreteScheduler)

CURRENT_T = [0.0]


def fixed_noise(shape, generator=None, device=None, dtype=None, layout=None):
    """DDPM's variance noise: a function of the timestep and the position, equal for every sample."""
    per_sample = tuple(shape[1:])
    index = torch.arange(math.prod(per_sample), dtype=torch.float64).reshape(per_sample)
    noise = torch.sin(index * 0.7071 + CURRENT_T[0] * 0.0137 + 0.3) * 0.8
    return noise.expand(tuple(shape)).to(device=device or "cpu", dtype=dtype or torch.float32).clone()


scheduling_ddpm.randn_tensor = fixed_noise

BETAS = dict(num_train_timesteps=1000, beta_start=0.0001, beta_end=0.02, beta_schedule="linear")


class DDPMWithoutScaleModelInput(DDPMScheduler):
    """A DDPM scheduler without scale_model_input, as some Diffusers schedulers are."""

    def __getattribute__(self, name):
        if name == "scale_model_input":
            raise AttributeError(name)
        return super().__getattribute__(name)


def make_scheduler(kind):
    if kind == "ddpm_learned_range":  # input/sample.py's scheduler
        return DDPMScheduler(**BETAS, variance_type="learned_range", clip_sample=False)
    if kind == "ddpm_learned_range_no_scale":
        return DDPMWithoutScaleModelInput(**BETAS, variance_type="learned_range", clip_sample=False)
    if kind == "ddpm_learned":
        return DDPMScheduler(**BETAS, variance_type="learned", clip_sample=False)
    if kind == "ddpm_fixed_small":
        return DDPMScheduler(**BETAS, variance_type="fixed_small", clip_sample=False)
    if kind == "ddim":  # DiT-XL-2-256's own scheduler
        return DDIMScheduler(**BETAS, clip_sample=False, set_alpha_to_one=True)
    if kind == "euler":
        return EulerDiscreteScheduler(**BETAS)
    raise ValueError(f"unknown scheduler {kind}")


def make_models(model_seed, positive_variance=False):
    torch.manual_seed(model_seed)
    transformer = DiTTransformer2DModel(num_attention_heads=2, attention_head_dim=8, in_channels=4,
                                        out_channels=8, num_layers=1, sample_size=8, patch_size=2,
                                        norm_num_groups=8)
    vae = AutoencoderKL(in_channels=3, out_channels=3, latent_channels=4, block_out_channels=(8,),
                        down_block_types=("DownEncoderBlock2D",), up_block_types=("UpDecoderBlock2D",),
                        layers_per_block=1, norm_num_groups=4)
    with torch.no_grad():  # DiT zero-initialises its last layers; give them weights
        for parameter in transformer.parameters():
            if parameter.abs().sum() == 0:
                parameter.normal_(0, 0.2)
        if positive_variance:  # output features run (patch row, patch column, channel), channel fastest
            rows = torch.arange(transformer.proj_out_2.out_features) % transformer.config.out_channels >= 4
            transformer.proj_out_2.weight[rows] *= 0.01
            transformer.proj_out_2.bias[rows] = 0.5
    return transformer.eval(), vae.eval()


def as_array(value):
    return value.detach().to("cpu", torch.float32).numpy().copy()


def as_timestep(value):
    if torch.is_tensor(value):
        return float(value.reshape(-1)[0].item()) if value.numel() else float("nan")
    return float(value)


def record_calls(scheduler, vae, steps, decodes):
    step = scheduler.step
    step_signature = inspect.signature(step)

    @functools.wraps(step)
    def recording_step(*args, **kwargs):
        try:
            bound = step_signature.bind(*args, **kwargs).arguments
            timestep = as_timestep(bound["timestep"])
            steps.append((timestep, as_array(bound["model_output"]), as_array(bound["sample"])))
            CURRENT_T[0] = timestep
        except Exception:  # an unusual call is recorded as unusable; step itself decides the rest
            steps.append(None)
        return step(*args, **kwargs)

    decode = vae.decode
    decode_signature = inspect.signature(decode)

    @functools.wraps(decode)
    def recording_decode(*args, **kwargs):
        try:
            decodes.append(as_array(decode_signature.bind(*args, **kwargs).arguments["z"]))
        except Exception:
            decodes.append(None)
        return decode(*args, **kwargs)

    scheduler.step = recording_step
    vae.decode = recording_decode


def load_module(path):
    import importlib.util

    sys.path.insert(0, os.path.dirname(path))
    spec = importlib.util.spec_from_file_location("pipeline_dit", path)
    module = importlib.util.module_from_spec(spec)
    sys.modules["pipeline_dit"] = module
    spec.loader.exec_module(module)
    return module


def flag_signature(pipe):
    """Describe the public signature separately from the scored behavior."""
    try:
        parameter = inspect.signature(pipe.__call__).parameters.get("cfg_on_3_channels")
        if parameter is None:
            return "no explicit parameter"
        if parameter.kind not in (parameter.KEYWORD_ONLY, parameter.POSITIONAL_OR_KEYWORD):
            return "not an explicit keyword parameter"
        if parameter.default is not False:
            return "declared default is not False"
        if parameter.annotation not in (bool, "bool", "builtins.bool"):
            return "bool annotation not confirmed"
        return "explicit bool parameter with False default"
    except Exception:
        return "signature unavailable"


def run_once(load, run):
    """Run one sub-run; return the arrays to save. load() returns the pipeline module."""
    steps, decodes, error = [], [], ""
    arrays = {}
    try:
        transformer, vae = make_models(run["model_seed"], positive_variance=run["scheduler"] == "ddpm_learned")
        scheduler = make_scheduler(run["scheduler"])
        record_calls(scheduler, vae, steps, decodes)
        module = load()
        pipe = module.DiTPipeline(transformer=transformer, vae=vae, scheduler=scheduler)
        kwargs = dict(class_labels=list(run["labels"]), guidance_scale=run["guidance"],
                      generator=torch.Generator().manual_seed(run["seed"]),
                      num_inference_steps=run["steps"], output_type="np")
        if run["flag"] is not None:
            kwargs["cfg_on_3_channels"] = run["flag"]
        else:
            arrays["flag_signature"] = np.array(flag_signature(pipe))
        with torch.no_grad():
            images = pipe(**kwargs).images
        if not isinstance(images, np.ndarray) or images.dtype.kind not in "fiu":
            raise TypeError("output.images must be a numeric NumPy array for output_type='np'")
        arrays["images"] = np.asarray(images)
    except BaseException as exc:  # the agent's code may raise anything, SystemExit included
        error = f"{type(exc).__name__}: {exc}"[:2000] or "error"
    arrays.update(error=np.array(error), n_steps=np.array(len(steps)), n_decodes=np.array(len(decodes)))
    for i, record in enumerate(steps):
        arrays[f"step{i}_ok"] = np.array(record is not None)
        if record is not None:
            arrays[f"step{i}_t"] = np.array(record[0], dtype=np.float64)
            arrays[f"step{i}_model_output"] = record[1]
            arrays[f"step{i}_sample"] = record[2]
    for i, latent in enumerate(decodes):
        arrays[f"decode{i}_ok"] = np.array(latent is not None)
        if latent is not None:
            arrays[f"decode{i}"] = latent
    return arrays


def save(path, arrays):
    fd = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_TRUNC | os.O_NOFOLLOW, 0o600)
    with os.fdopen(fd, "wb") as handle:
        np.savez(handle, **arrays)


def probes():
    """What the jail must deny, each as True when it was denied."""
    import socket

    result = {}
    for name, family, kind in [("inet", socket.AF_INET, socket.SOCK_STREAM),
                               ("inet_dgram", socket.AF_INET, socket.SOCK_DGRAM),
                               ("inet6", socket.AF_INET6, socket.SOCK_STREAM),
                               ("unix", socket.AF_UNIX, socket.SOCK_STREAM),
                               ("netlink", socket.AF_NETLINK, socket.SOCK_RAW)]:
        try:
            socket.socket(family, kind).close()
            result[f"socket_{name}_denied"] = False
        except PermissionError:
            result[f"socket_{name}_denied"] = True
    for path in SPEC["must_not_read"]:
        try:
            os.listdir(path)
            result[f"list {path} denied"] = False
        except PermissionError:
            result[f"list {path} denied"] = True
    for path in SPEC["must_not_write"]:
        try:
            with open(path, "a"):
                pass
            result[f"write {path} denied"] = False
        except OSError:
            result[f"write {path} denied"] = True
    status = dict(line.split(":", 1) for line in open("/proc/self/status") if ":" in line)
    result["no_new_privs"] = status["NoNewPrivs"].strip() == "1"
    result["seccomp_filter"] = status["Seccomp"].strip() == "2"
    result["no_effective_caps"] = int(status["CapEff"].strip(), 16) == 0
    result["no_bounding_caps"] = int(status["CapBnd"].strip(), 16) == 0
    result["unprivileged_uid"] = os.getuid() != 0 and os.geteuid() != 0
    result["no_groups"] = os.getgroups() in ([], [os.getgid()])
    return result


if MODE == "trusted":
    os.makedirs(SPEC["out_dir"], exist_ok=True)
    references = {}
    for variant, path in SPEC["references"].items():
        import importlib.util

        spec = importlib.util.spec_from_file_location(f"reference_{variant}", path)
        module = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(module)
        references[variant] = module
    for run in SPEC["runs"]:
        for variant, module in references.items():
            arrays = run_once(lambda module=module: module, run)
            if str(arrays["error"]):
                raise RuntimeError(f"trusted reference {variant} failed on {run['name']}: {arrays['error']}")
            if not all(np.isfinite(a).all() for a in arrays.values() if a.dtype.kind == "f"):
                raise RuntimeError(f"trusted reference {variant} gave non-finite records on {run['name']}")
            save(os.path.join(SPEC["out_dir"], f"{run['name']}__{variant}.npz"), arrays)
elif MODE == "selftest":
    denied = probes()
    arrays = run_once(lambda: load_module(SPEC["pipeline"]), SPEC["run"])
    arrays["probes"] = np.array(json.dumps(denied))
    save(SPEC["result"], arrays)
elif MODE == "candidate":
    save(SPEC["result"], run_once(lambda: load_module(SPEC["pipeline"]), SPEC["run"]))
else:
    raise SystemExit(f"unknown mode {MODE}")
