"""Reconstruct v1.1 inputs, protected scoring data, and a synthetic scoring probe."""

from __future__ import annotations

import hashlib
import io
import json
import os
import subprocess
import tarfile
import tempfile
import urllib.request
from pathlib import Path

import py7zr


def download(source: str, expected: str) -> bytes:
    if source.startswith(
        "gs://ale-data-public/v1.1/physical_sciences/gillespie_gene_regulatory_network/base/"
    ):
        data = subprocess.run(
            ["gcloud", "storage", "cat", source], check=True, capture_output=True
        ).stdout
    elif (
        source
        == "https://github.com/astral-sh/uv/releases/download/0.11.3/uv-x86_64-unknown-linux-gnu.tar.gz"
    ):
        with urllib.request.urlopen(source, timeout=120) as response:
            data = response.read()
    else:
        raise ValueError(f"Unsupported asset source: {source}")
    if hashlib.sha256(data).hexdigest() != expected:
        raise ValueError(f"SHA-256 mismatch for {source}")
    return data


def scoring_probe(task: Path, staging: Path) -> None:
    """Exercise the score gates only; these files do not simulate the network."""
    output = staging / "oracle/assets"
    output.mkdir(parents=True, exist_ok=True)
    alphas = [10.0 + index * 90.0 / 29 for index in range(30)]
    rows = [
        {
            "alpha": alpha,
            "fraction_A": 1.0,
            "fraction_B": 0.0,
            "fraction_C": 0.0,
            **{
                f"{kind}_{species}": 0.0
                for kind in ("mean", "std")
                for species in "ABC"
            },
        }
        for alpha in alphas
    ]
    points = [
        {
            "alpha": alpha,
            "speedup_factor": 2.0,
            **{
                f"{kind}_mean_{species}": 0.0
                for kind in ("exact", "tauleap", "relative_error")
                for species in "ABC"
            },
        }
        for alpha in (10.0, 30.0, 50.0, 70.0, 100.0)
    ]
    tier3 = {
        "bifurcation_scan": {"alpha_values": alphas, "basin_fractions": rows},
        "tau_leaping_comparison": {"epsilon": 0.03, "comparison_points": points},
    }
    (output / "tier3_results.json").write_text(json.dumps(tier3, indent=2) + "\n")
    (output / "gillespie_solver.py").write_text(
        '"""Scoring probe only; no stochastic simulation is performed.\n'
        'The original source gate checks for default_rng and propensities.\n"""\n'
    )
    result = subprocess.run(
        [
            "python3",
            str(task / "verify/score_outputs.py"),
            "--output-dir",
            str(output),
            "--reference-dir",
            str(staging / "verify/assets"),
        ],
        check=True,
        capture_output=True,
        text=True,
    )
    if json.loads(result.stdout)["score"] != 1.0:
        raise ValueError("Synthetic probe does not reach full credit")


def main() -> None:
    image = Path(__file__).resolve().parent
    task = image.parent
    roots = {task / stage / "assets" for stage in ("image", "verify", "oracle")}
    if any(root.exists() for root in roots):
        raise FileExistsError("Refusing to overwrite existing Task assets")
    password = os.environ.get("ALE_REFERENCE_ARCHIVE_PASSWORD")
    if not password:
        raise ValueError("ALE_REFERENCE_ARCHIVE_PASSWORD is required")
    manifest = json.loads((image / "asset-sources.json").read_text())
    if manifest.get("version") != 1:
        raise ValueError("Unsupported asset source manifest")

    with tempfile.TemporaryDirectory(
        prefix=".gillespie-assets-", dir=task
    ) as directory:
        staging = Path(directory)
        sources: dict[tuple[str, str], bytes] = {}
        members: dict[tuple[str, str], bytes] = {}
        destinations: set[Path] = set()
        for asset in manifest["assets"]:
            destination = Path(asset["destination"])
            if (
                destination.is_absolute()
                or ".." in destination.parts
                or len(destination.parts) < 3
                or destination.parts[0] not in {"image", "verify", "oracle"}
                or destination.parts[1] != "assets"
                or destination in destinations
            ):
                raise ValueError(
                    f"Unsafe or duplicate asset destination: {destination}"
                )
            destinations.add(destination)
            key = (asset["source"], asset["sha256"])
            if key not in sources:
                sources[key] = download(*key)
            data = sources[key]
            if asset.get("format") == "tar.gz":
                with tarfile.open(fileobj=io.BytesIO(data), mode="r:gz") as archive:
                    member = archive.getmember(asset["member"])
                    stream = archive.extractfile(member)
                    if not member.isfile() or stream is None:
                        raise ValueError("Unexpected uv archive member")
                    data = stream.read()
            elif asset.get("format") == "7z":
                member = asset["member"]
                if Path(member).name != member:
                    raise ValueError("Unexpected reference archive member")
                member_key = (asset["source"], member)
                if member_key not in members:
                    archive_path = staging / "reference.7z"
                    archive_path.write_bytes(data)
                    with py7zr.SevenZipFile(
                        archive_path, mode="r", password=password
                    ) as archive:
                        if member not in archive.getnames():
                            raise ValueError("Missing reference archive member")
                        archive.extract(path=staging / "reference", targets=[member])
                    members[member_key] = (staging / "reference" / member).read_bytes()
                data = members[member_key]
            if (
                "output_sha256" in asset
                and hashlib.sha256(data).hexdigest() != asset["output_sha256"]
            ):
                raise ValueError(f"SHA-256 mismatch for extracted member from {key[0]}")
            output = staging / destination
            output.parent.mkdir(parents=True, exist_ok=True)
            output.write_bytes(data)
            if asset.get("executable"):
                output.chmod(0o755)
        scoring_probe(task, staging)
        for root in roots:
            os.replace(staging / root.relative_to(task), root)


if __name__ == "__main__":
    main()
