"""Recreate the v1.1 AGORA inputs, protected reference and scoring probe."""

from __future__ import annotations

import hashlib
import importlib.util
import io
import json
import os
import re
import subprocess
import tarfile
import tempfile
import urllib.request
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import py7zr


def scoring_probe(task: Path, staging: Path) -> None:
    """Create a verifier-derived scoring probe, not an independent solution."""
    spec = importlib.util.spec_from_file_location(
        "agora_scorer", task / "verify/score_outputs.py"
    )
    if spec is None or spec.loader is None:
        raise RuntimeError("Cannot load the original scoring module")
    scorer = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(scorer)

    reference = staging / "verify/assets"
    truth = json.loads((reference / "ground_truth_FINAL.json").read_text())
    texts = json.loads((reference / "document_texts.json").read_text())
    dimensions = (
        ("technical_scope", scorer.TECHNICAL_SCOPE_KEYS),
        ("lifecycle_stages", scorer.LIFECYCLE_KEYS),
    )

    def evidence(
        doc_id: str, text: str, words: list, used: set, dimension: str, label: str
    ) -> str:
        for index in range(len(words)):
            for start in range(
                max(0, index - 4), min(index + 1, max(0, len(words) - 10))
            ):
                end = min(start + 14, len(words))
                passage = text[words[start].start() : words[end - 1].end()]
                if (
                    len(passage.split()) >= 5
                    and passage not in used
                    and scorer.evidence_supports_label(passage, dimension, label)
                ):
                    used.add(passage)
                    return passage
        raise ValueError(f"No scoring evidence for {doc_id}/{dimension}/{label}")

    documents = {}
    for doc_id, expected in truth["documents"].items():
        text = texts[doc_id]
        words = list(re.finditer(r"\b[\w'-]+\b", text))
        used = set()
        label = expected["legislative_status"]
        document = {
            "legislative_status": {
                "label": label,
                "evidence": evidence(
                    doc_id, text, words, used, "legislative_status", label
                ),
            }
        }
        for dimension, keys in dimensions:
            document[dimension] = {
                key: (
                    {
                        "value": True,
                        "evidence": evidence(doc_id, text, words, used, dimension, key),
                    }
                    if expected[dimension][key]
                    else False
                )
                for key in keys
            }
        documents[doc_id] = document

    matrix = {
        dimension: {
            key: {
                doc_id: bool(expected[dimension][key])
                for doc_id, expected in truth["documents"].items()
            }
            for key in keys
        }
        for dimension, keys in dimensions
    }
    matrix["legislative_status"] = {
        label: {
            doc_id: expected["legislative_status"] == label
            for doc_id, expected in truth["documents"].items()
        }
        for label in ("Hard Law", "Soft Law", "Other")
    }
    # The original scorer only checks the gap field's length and vocabulary.
    # This synthetic word sequence exercises that gate; it is not an analysis.
    words = dict.fromkeys(re.findall(r"\b[\w'-]+\b", " ".join(texts.values()).lower()))
    gap = "data lifecycle scope risk governance deployment monitoring model documents systems "
    gap += " ".join(word for word in words if len(word) > 2)[:4000]
    probe = {
        "documents": documents,
        "cross_document_matrix": matrix,
        "gap_analysis": " ".join(gap.split()[:200]),
    }
    if scorer.score_output(probe, truth, texts)["score"] != 1.0:
        raise ValueError(
            "Generated scoring probe does not reach the original scorer's full credit"
        )
    destination = staging / "oracle/assets/agent_output.json"
    destination.parent.mkdir(parents=True, exist_ok=True)
    destination.write_text(json.dumps(probe, ensure_ascii=False, indent=2) + "\n")


def download(source: str, expected: str) -> bytes:
    if source.startswith("gs://"):
        data = subprocess.run(
            ["gcloud", "storage", "cat", source], check=True, capture_output=True
        ).stdout
    elif source.startswith("https://github.com/astral-sh/uv/releases/download/"):
        with urllib.request.urlopen(source, timeout=120) as response:
            data = response.read()
    else:
        raise ValueError(f"Unsupported asset source: {source}")
    if hashlib.sha256(data).hexdigest() != expected:
        raise ValueError(f"SHA-256 mismatch for {source}")
    return data


def main() -> None:
    task = Path(__file__).resolve().parents[1]
    manifest = json.loads((Path(__file__).parent / "asset-sources.json").read_text())
    if manifest.get("version") != 1:
        raise ValueError("Unsupported asset source manifest")
    roots = {task / stage / "assets" for stage in ("image", "verify", "oracle")}
    if any(root.exists() for root in roots):
        raise FileExistsError("Refusing to overwrite existing Task assets")
    password = os.environ.get("ALE_REFERENCE_ARCHIVE_PASSWORD")
    if not password:
        raise ValueError("ALE_REFERENCE_ARCHIVE_PASSWORD is required")
    assets = manifest["assets"]
    keys = sorted({(asset["source"], asset["sha256"]) for asset in assets})
    with ThreadPoolExecutor(max_workers=1) as pool:
        sources = dict(
            zip(keys, pool.map(lambda key: download(*key), keys), strict=True)
        )

    with tempfile.TemporaryDirectory(prefix="ale-agora-assets-", dir=task) as directory:
        staging = Path(directory)
        members: dict[tuple[str, str], bytes] = {}
        destinations: set[Path] = set()
        for asset in assets:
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
            source = asset["source"]
            data = sources[(source, asset["sha256"])]
            if asset.get("format") == "tar.gz":
                with tarfile.open(fileobj=io.BytesIO(data), mode="r:gz") as archive:
                    member = archive.getmember(asset["member"])
                    if (
                        not member.isfile()
                        or (stream := archive.extractfile(member)) is None
                    ):
                        raise ValueError("Unexpected uv archive member")
                    data = stream.read()
            elif asset.get("format") == "7z":
                member = asset["member"]
                if Path(member).name != member:
                    raise ValueError("Unexpected reference archive member")
                if (source, member) not in members:
                    archive_path = staging / "reference.7z"
                    archive_path.write_bytes(data)
                    with py7zr.SevenZipFile(
                        archive_path, mode="r", password=password
                    ) as archive:
                        if member not in archive.getnames():
                            raise ValueError("Missing reference archive member")
                        archive.extract(path=staging / "reference", targets=[member])
                    members[(source, member)] = (
                        staging / "reference" / member
                    ).read_bytes()
                data = members[(source, member)]
            if (
                "output_sha256" in asset
                and hashlib.sha256(data).hexdigest() != asset["output_sha256"]
            ):
                raise ValueError(f"SHA-256 mismatch for extracted member from {source}")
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
