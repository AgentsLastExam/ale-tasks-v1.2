"""Recreate the checked v1.1 DiT Task inputs and corrected reference."""

from __future__ import annotations

import hashlib
import json
import os
import subprocess
import tempfile
from pathlib import Path


def main() -> None:
    task = Path(__file__).resolve().parents[1]
    manifest = json.loads((Path(__file__).parent / "asset-sources.json").read_text())
    if manifest.get("version") != 1:
        raise ValueError("Unsupported asset source manifest")
    roots = {task / stage / "assets" for stage in ("image", "verify", "oracle")}
    if any(root.exists() for root in roots):
        raise FileExistsError("Refusing to overwrite existing Task assets")
    sources: dict[tuple[str, str], bytes] = {}
    with tempfile.TemporaryDirectory(prefix="ale-dit-assets-", dir=task) as directory:
        staging = Path(directory)
        for asset in manifest["assets"]:
            destination = Path(asset["destination"])
            if (
                destination.is_absolute()
                or ".." in destination.parts
                or len(destination.parts) < 3
                or destination.parts[0] not in {"image", "verify", "oracle"}
                or destination.parts[1] != "assets"
            ):
                raise ValueError(f"Unsafe asset destination: {destination}")
            source, expected = asset["source"], asset["sha256"]
            key = (source, expected)
            if key not in sources:
                data = subprocess.run(
                    ["gcloud", "storage", "cat", source], check=True, capture_output=True
                ).stdout
                if hashlib.sha256(data).hexdigest() != expected:
                    raise ValueError(f"SHA-256 mismatch for {source}")
                sources[key] = data
            data = sources[key]
            if "output_sha256" in asset:
                text = data.decode("utf-8")
                replacements = (
                    (
                        '            if hasattr(self.scheduler, "scale_model_input"):\n'
                        '                latent_model_input = self.scheduler.scale_model_input('
                        'latent_model_input, t)\n',
                        '            model_input = latent_model_input\n'
                        '            if hasattr(self.scheduler, "scale_model_input"):\n'
                        '                model_input = self.scheduler.scale_model_input('
                        'latent_model_input, t)\n',
                    ),
                    (
                        '            noise_pred = self.transformer(\n'
                        '                latent_model_input,\n',
                        '            noise_pred = self.transformer(\n'
                        '                model_input,\n',
                    ),
                )
                for before, after in replacements:
                    if text.count(before) != 1:
                        raise ValueError("Unexpected DiT reference source")
                    text = text.replace(before, after, 1)
                data = text.encode("utf-8")
                if hashlib.sha256(data).hexdigest() != asset["output_sha256"]:
                    raise ValueError("Reconstructed reference does not match v1.1")
            output = staging / destination
            output.parent.mkdir(parents=True, exist_ok=True)
            output.write_bytes(data)
        for root in roots:
            root.parent.mkdir(parents=True, exist_ok=True)
            os.replace(staging / root.relative_to(task), root)


if __name__ == "__main__":
    main()
