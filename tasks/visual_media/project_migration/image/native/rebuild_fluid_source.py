"""Rebuild the VM's FluidSynth plugin source from pinned Ardour 6.9 files."""
from __future__ import annotations

import hashlib
import os
import sys
import tempfile
import urllib.request
from pathlib import Path

BASE = 'https://raw.githubusercontent.com/Ardour/ardour/6.9/libs/plugins/a-fluidsynth.lv2/'
SOURCES = {
    'a-fluidsynth.cc': 'b472186f07a4695bd4271a14af6a9939cf914757dd06a7f6498bb7358254b2b9',
    'a-fluidsynth.ttl.in': '39ebd74235ef861127379142bbdab37d1e066a2cd14a3724e8db690bb11aa7c1',
    'manifest.ttl.in': 'ac39735428436730a93eacbdb77eafee309195e0029b45f6fa00c3baaae97a81',
}
OUTPUTS = {
    'a-fluid-dynamic.cc': 'c7411863d6a03e1ba0064688941db4703cd19c83f99d42de1ba71b6d2cd6cb38',
    'a-fluidsynth.ttl': 'dd6853de1b0a9d86e18f24dc880e721f2f4c47a8dd9dd77c6fdd6c1b8303ec73',
    'manifest.ttl': '3c55b5868a09b8dbafbcfc98da4c839db1ecf0bf543b70f5772075037e32a19d',
}


def get_sources() -> dict[str, str]:
    cache = os.environ.get('ALE_V11_ARDOUR_SOURCE_DIR')
    result = {}
    for name, expected in SOURCES.items():
        if cache:
            source = Path(cache) / name
            if source.is_symlink() or not source.is_file():
                raise ValueError('Missing or invalid cached Ardour source')
            data = source.read_bytes()
        else:
            with urllib.request.urlopen(BASE + name, timeout=60) as response:
                data = response.read()
        if hashlib.sha256(data).hexdigest() != expected:
            raise ValueError('Ardour source SHA-256 mismatch: ' + name)
        result[name] = data.decode('utf-8')
    return result


def main() -> None:
    if len(sys.argv) != 2:
        raise SystemExit('Usage: rebuild_fluid_source.py OUTPUT_DIRECTORY')
    destination = Path(sys.argv[1]).absolute()
    if destination.exists() or destination.is_symlink():
        raise FileExistsError('Refusing to overwrite an existing output directory')
    sources = get_sources()
    old_uri, new_uri = 'urn:ardour:a-fluidsynth', 'urn:private:r08:fluid-dynamic'
    source = sources['a-fluidsynth.cc']
    old_setting = '\tfluid_settings_setint (self->settings, "synth.threadsafe-api", 0);'
    if source.count(old_uri) != 1 or source.count(old_setting) != 1:
        raise ValueError('Unexpected Ardour source layout')
    source = source.replace(old_uri, new_uri).replace(
        old_setting, old_setting + '\n\tfluid_settings_setint (self->settings, "synth.dynamic-sample-loading", 1);'
    )
    plugin = sources['a-fluidsynth.ttl.in'].replace(old_uri, new_uri).replace(
        'ACE Fluid Synth', 'Private Fluid Synth Dynamic'
    )
    manifest = sources['manifest.ttl.in'].replace(old_uri, new_uri).replace('@LIB_EXT@', '.so')
    outputs = {'a-fluid-dynamic.cc': source, 'a-fluidsynth.ttl': plugin, 'manifest.ttl': manifest}
    for name, text in outputs.items():
        if hashlib.sha256(text.encode()).hexdigest() != OUTPUTS[name]:
            raise ValueError('Reconstructed Ardour source mismatch: ' + name)
    destination.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(prefix='.ale-fluid-', dir=destination.parent) as directory:
        staging = Path(directory) / 'output'
        staging.mkdir()
        for name, text in outputs.items():
            (staging / name).write_text(text)
        os.replace(staging, destination)


if __name__ == '__main__':
    main()
