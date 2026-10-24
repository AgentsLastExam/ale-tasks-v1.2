#!/usr/bin/env python3
"""Run one inner-support setup on a disposable QEMU overlay.

Run with the ALE engine environment, rootless Docker and /dev/kvm available.
This script does not copy or modify the base disk, nor claim its identity has
been cryptographically verified. QEMU image preflight still uses qemu-img check.
"""
import argparse
import asyncio
import hashlib
from pathlib import Path

from ale.core.sandbox import ImageRef, SandboxRequest
from ale.core.taskspec import NetworkMode, NetworkPolicy, Resources
from ale.run.providers.qemu import QemuProvider

REPO = Path(__file__).resolve().parents[3]
TASK = 'engineering/inner_support_elevation_optimization'
GUEST_SETUP = '/tmp/ale-inner-support-setup-probe'
SETUP_SHA = 'a35dc1c428690174ad818f89e8d0020bedda145bf66d4e7040ce2c23d4c46293'
PUBLIC_SHA = {
    'assets/benchmark.json': '1aab95b78989633849f4f3777832abf77918b05652b411826accc98734e03f71',
    'assets/source_manifest.json': '872742e194f94cc720ca2d4ca0949bc44e1d25c435a1d401c5e2a8ec767037cb',
    'assets/model_definition.md': '98de6ce21eff54f24d2cad03d4221070a2233e82f093e53c25bace0e68b7f73f',
    'assets/delivery_schema.md': '9a612306c06cb821706c1d3681f2b4f2d71145979ce2bc17f02c54f3e64f30c2',
    'assets/native_interface.md': '70b6633a3368e32b310216d4a2da8c7617bb5b7d1bd28fcef8b933a91a313a35',
    'scripts/native_family_runner.py': 'cf9dce437d9bf82c85395b91a347193e0bf1400a0ed03fb790840f0dc53a8391',
    'scripts/native_input_adapter.py': '9296cd37785fce59a0759f3a6237f896bb524d832b8c3c2f4560945b8f9a7e23',
    'scripts/native_member_sections.py': 'bbd6aad8451284e7cfddbb9ebb5904c7a00cc577428dc25f54bc67a4efc44a62',
    'scripts/native_result_reader.py': '1b4be7aac3b0003073cedc746e3fa58787ff3b7d1b7ed55d0b24f64f1e0d3f4d',
    'original_input/A_zone_structural_materials_en.md': 'e04a4102dcf29da0f6fde107c266dfddd42ccf3d31cb5af53ad57fc8d5555986',
    'original_input/answer_template.json': '38d1785b65fd0a984bebee96ba1ac9036b66216b0cbd5cdb4ce73a3095f9adae',
    'original_input/benchmark_model_spec_en.md': '6be14bc68f6aec352a3b43efda34f1121c2a8ce5b4628c352aea2b69f6d0bbb8',
    'original_input/engineering_assumptions_en.md': '9dd9adb2fef5dae6f2f23a9a63667bddf7d467b81a72e1f95afe6325c0d9ff3d',
    'original_input/figure_2_1_project_site_plan.png': 'b8e7cce851acdcfed40541078b9e8811df072ea0d0b4054ad1cf10ebaa74bc8e',
    'original_input/figure_2_3_excavation_zone_plan.png': '70236a5c182f67b46c7b2c24150ed4ee84d2cf1426dd79de9e05580af1b31005',
    'original_input/figure_2_4_2_5_support_layout_and_section.png': '4a9f6c045333553148c7466dab1e4edb0a80153cbadf1dcc55d65b5a561f969c',
    'original_input/figure_2_6_monitoring_layout.png': '325311dcbd71997f5e0c236866f301012185c6936b433b7766bf85049eebc42f',
    'original_input/figure_3_1_plaxis_model_geometry.png': 'c70971d274fc5b2866d4032d3ee05b9c4fae9bef5730f3fc71ff3d34c5d6e886',
    'original_input/figure_3_2_mesh_layout.png': '080c9de8b6b15d3fb5dceed3b3c4cb1ae54c51045cd1fbcd6cfed855b51cec83',
    'original_input/figure_index_en.md': '56cc577f1eac04602372a1f1ddff05202f6db432c8aab79611736779fed388aa',
    'original_input/task_specific_brief_en.md': '6ec0e5e71c557c1d8803a67c8b75ed4990de099d4ad65c50fbc7f06d3614640b',
}


async def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--image', type=Path, required=True)
    parser.add_argument('--overlay-dir', type=Path, required=True)
    parser.add_argument('--setup-assets', type=Path, required=True,
                        help='verified task-local setup/assets tree, containing public/')
    parser.add_argument('--runner-image', required=True)
    parser.add_argument('--check-inputs-only', action='store_true',
                        help='validate small setup files without contacting QEMU')
    args = parser.parse_args()
    image, overlay, assets = args.image.resolve(), args.overlay_dir.resolve(), args.setup_assets.resolve()
    if not image.is_file() or not (assets / 'public/assets/source_manifest.json').is_file():
        raise SystemExit('missing image or setup assets')
    if overlay == image or overlay in image.parents:
        raise SystemExit('overlay directory cannot contain the base image')
    setup = REPO / 'tasks' / TASK / 'setup/run.sh'
    if hashlib.sha256(setup.read_bytes()).hexdigest() != SETUP_SHA:
        raise SystemExit('setup script differs from the audited version')
    public = assets / 'public'
    entries = list(assets.rglob('*'))
    if any(p.is_symlink() or not (p.is_dir() or p.is_file()) for p in entries):
        raise SystemExit('setup assets contain a link or special file')
    files = {p.relative_to(public).as_posix(): p for p in public.rglob('*') if p.is_file()}
    if {p for p in entries if p.is_file()} != set(files.values()) or set(files) != set(PUBLIC_SHA):
        raise SystemExit('unexpected setup asset path set')
    for name, path in files.items():
        if hashlib.sha256(path.read_bytes()).hexdigest() != PUBLIC_SHA[name]:
            raise SystemExit(f'unexpected setup asset bytes: {name}')
    print('verified setup and 21 frozen public setup assets', flush=True)
    if args.check_inputs_only:
        return
    print('base metadata:', image.stat().st_size, image.stat().st_mtime_ns, flush=True)
    provider = QemuProvider(image=image, overlay_dir=overlay, runner_image=args.runner_image)
    prepared = await provider.prepare_image(ImageRef(kind='vm', reference='linux-slim-fixture'))
    request = SandboxRequest(
        episode_id='linux-slim-inner-support-probe', prepared_image=prepared,
        resources=Resources(cpus=8, memory_mb=30720, sudo=True), sudo=True,
        network=NetworkPolicy(mode=NetworkMode.OPEN),
    )
    sandbox = await provider.create(request)
    container, storage = sandbox.container, sandbox.storage
    print('container:', container, 'overlay:', storage, flush=True)
    try:
        result = await sandbox.exec(['mkdir', '-p', GUEST_SETUP], timeout_sec=30)
        if not result.ok:
            raise RuntimeError('could not create guest staging directory')
        await sandbox.upload_dir(str(assets), GUEST_SETUP + '/assets')
        await sandbox.write_file(GUEST_SETUP + '/run.sh', setup.read_bytes())
        result = await sandbox.exec(['bash', 'run.sh'], cwd=GUEST_SETUP,
                                    env={'ALE_STAGE_DIR': GUEST_SETUP}, timeout_sec=300)
        print('setup exit:', result.exit_code, 'timed out:', result.timed_out, flush=True)
        print('stdout:', result.stdout[-2000:], '\nstderr:', result.stderr[-2000:], flush=True)
        if not result.ok:
            raise RuntimeError('inner-support setup failed')
        result = await sandbox.exec(['runuser', '-u', 'user', '--', 'test', '-r',
                                     '/home/user/inner_support_elevation_optimization/base/input/benchmark.json'],
                                    timeout_sec=30)
        if not result.ok:
            raise RuntimeError('task input is not readable as solver user')
        print('PASS: setup, source input hashes, Kratos imports and solver-readable benchmark', flush=True)
    finally:
        await sandbox.destroy()
        inspect = await asyncio.create_subprocess_exec(
            'docker', 'inspect', container, stdout=asyncio.subprocess.DEVNULL,
            stderr=asyncio.subprocess.PIPE,
        )
        _, stderr = await inspect.communicate()
        if inspect.returncode != 1 or b'No such' not in stderr or storage.exists():
            raise RuntimeError(f'could not confirm cleanup of {container} and {storage}')
        print('cleanup confirmed:', container, storage, flush=True)


if __name__ == '__main__':
    asyncio.run(main())
