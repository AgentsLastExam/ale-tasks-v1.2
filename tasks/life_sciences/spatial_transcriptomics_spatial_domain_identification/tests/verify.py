"""Score the spatial-domain bundle in a separate verifier (score_spatial_domains.py has the rules).

The manual layer annotations and slice 151673's tissue positions are this verifier's own copies
in assets/. Deliverables are opened relative to the output directory one component at a time
with O_NOFOLLOW, checked to be regular files before and after opening (O_NONBLOCK, so a FIFO
cannot block), and read with a size cap: a link, FIFO, directory or oversized file scores 0
with the reason, like a missing file. A deliverable that cannot be parsed scores 0 with the
reason; unusable reference data or a failing Judge is a verifier error, never a score.
"""

import os
import stat
import sys
import tempfile
from pathlib import Path

from orbit_verify import judge, load_trajectory, write

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import score_spatial_domains as scoring  # noqa: E402
from umap_evidence import check_projection

OUTPUT = "/media/user/data/agenthle/life_sciences/spatial_transcriptomics_spatial_domain_identification/base/output"
MAX_BYTES = 128 * 1024 * 1024
DELIVERABLES = {
    "summary": "summary.csv",
    "manifest": "manifest.json",
    "png": "umap_overlay_151673.png",
    "umap": "per_slice/151673_umap.csv",
    **{f"labels_{slice_id}": f"per_slice/{slice_id}_labels.csv" for slice_id, _ in scoring.SLICE_CONFIG},
}


class Unreadable(Exception):
    """A deliverable that is not a readable regular file."""


def read_deliverable(relative: str) -> bytes | None:
    """The file's bytes, None when it is absent, Unreadable when it is not a regular file."""
    flags = os.O_RDONLY | os.O_NOFOLLOW | os.O_CLOEXEC
    try:
        directory = os.open(OUTPUT, flags | os.O_DIRECTORY)
    except FileNotFoundError:
        return None
    except OSError as exc:
        raise Unreadable(f"output directory: {exc.strerror}") from exc
    try:
        *parents, name = relative.split("/")
        for part in parents:
            try:
                child = os.open(part, flags | os.O_DIRECTORY, dir_fd=directory)
            except FileNotFoundError:
                return None
            except OSError as exc:
                raise Unreadable(f"{part}/ is not a directory ({exc.strerror})") from exc
            os.close(directory)
            directory = child
        try:
            before = os.stat(name, dir_fd=directory, follow_symlinks=False)
        except FileNotFoundError:
            return None
        if not stat.S_ISREG(before.st_mode):
            raise Unreadable(f"{relative} is not a regular file")
        if before.st_size > MAX_BYTES:
            raise Unreadable(f"{relative} is larger than {MAX_BYTES} bytes")
        try:
            handle = os.open(name, flags | os.O_NONBLOCK, dir_fd=directory)
        except OSError as exc:
            raise Unreadable(f"{relative} cannot be opened ({exc.strerror})") from exc
        try:
            after = os.fstat(handle)
            if not stat.S_ISREG(after.st_mode) or (after.st_dev, after.st_ino) != (before.st_dev, before.st_ino):
                raise Unreadable(f"{relative} changed while it was opened")
            chunks, size = [], 0
            while chunk := os.read(handle, 1 << 20):
                size += len(chunk)
                if size > MAX_BYTES:
                    raise Unreadable(f"{relative} is larger than {MAX_BYTES} bytes")
                chunks.append(chunk)
            return b"".join(chunks)
        except OSError as exc:
            raise Unreadable(f"{relative} cannot be read ({exc.strerror})") from exc
        finally:
            os.close(handle)
    finally:
        os.close(directory)


def load_reference():
    annotations = HERE / "assets" / "manual_annotations"
    texts = {
        slice_id: (annotations / f"{slice_id}_manual_annotations.tsv").read_text(encoding="utf-8")
        for slice_id, _ in scoring.SLICE_CONFIG
    }
    reference = scoring.load_reference(texts)
    rows = scoring.parse_csv(
        (HERE / "assets" / "151673_tissue_positions_list.csv").read_text(encoding="utf-8"),
        expected_header=["pxl_col_in_fullres", "pxl_row_in_fullres", "barcode", "in_tissue"],
        label="151673 tissue positions",
    )
    tissue = {row["barcode"]: (float(row["pxl_col_in_fullres"]), float(row["pxl_row_in_fullres"])) for row in rows}
    if set(tissue) != set(reference["151673"]):
        raise scoring.ReferenceError_("151673 tissue positions do not cover the reference barcodes")
    return reference, tissue


def zero(reason: str, **extra) -> dict:
    return {"reward": 0.0, "reason": reason, **extra}


def verify() -> dict:
    reference, tissue = load_reference()
    files, missing, unreadable = {}, [], []
    for key, relative in DELIVERABLES.items():
        try:
            payload = read_deliverable(relative)
        except Unreadable as exc:
            unreadable.append(str(exc))
            continue
        if payload is None:
            missing.append(relative)
        else:
            files[key] = payload
    if missing:
        return zero(f"missing output files: {missing}")
    if unreadable:
        return zero(f"unreadable output files: {unreadable}")

    try:
        texts = {
            key: scoring.decode_text(payload, DELIVERABLES[key]) for key, payload in files.items() if key != "png"
        }
        scoring.validate_manifest(texts["manifest"])
        candidate_png = scoring.canonical_png(files["png"])
        slices = scoring.score_slices(
            texts["summary"],
            {slice_id: texts[f"labels_{slice_id}"] for slice_id, _ in scoring.SLICE_CONFIG},
            reference,
        )
        coordinates, labels, tissue_r2 = scoring.parse_umap(texts["umap"], texts["labels_151673"], tissue)
    except scoring.CandidateError as exc:
        return zero(str(exc))

    summary = scoring.summarize(slices)
    result = {
        **summary,
        "slices": {
            item.slice_id: {
                "ari": item.ari,
                "nmi": item.nmi,
                "n_barcodes": item.n_barcodes,
                "n_missing": item.n_missing,
                "n_reference_scored": item.n_reference_scored,
                "n_scored_labelled": item.n_scored_labelled,
                "n_scored_missing": item.n_scored_missing,
                "n_clusters_pred": item.n_clusters_pred,
            }
            for item in slices
        },
        "umap_tissue_affine_r2": tissue_r2,
    }
    if summary["science_score"] == 0:
        return {**result, "reward": 0.0, "reason": "median ARI below the partial-credit threshold", "visual": {"skipped": True}}

    projection = check_projection(load_trajectory(), texts["manifest"], files["umap"], coordinates, judge)
    result["umap_computation"] = projection
    if not projection.get("skipped"):
        result["umap_computation_score"] = int(projection["passed"])
        result["graph_role_score"] = int(projection["graph_role"] in ("embedding_only", "informs_labels"))
        if not projection["passed"]:
            return {**result, "reward": 0.0, "reason": "umap_computation_not_established", "visual": {"skipped": True}}
        if not result["graph_role_score"]:
            return {**result, "reward": 0.0, "reason": "graph_role_not_established", "visual": {"skipped": True}}

    keys = scoring.judge_keys(labels)
    with tempfile.TemporaryDirectory(prefix="spatial-verify-") as directory:
        evidence = []
        for name, payload in (
            ("image1_candidate.png", scoring.for_judge(candidate_png)),
            ("image2_evaluator_panels.png", scoring.render_reference(coordinates, labels)),
            ("image3_evaluator_orientations.png", scoring.render_orientations(coordinates, labels)),
        ):
            path = Path(directory) / name
            path.write_bytes(payload)
            evidence.append(str(path))
        answer = judge(
            "llm",
            "umap_overlay",
            prompt=scoring.judge_prompt(list(keys)),
            output_schema=scoring.judge_schema(list(keys)),
            files=evidence,
        )
    passed = scoring.visual_passed(answer)
    result["visual_score"] = int(passed)
    visual = {"passed": passed, **{check: answer[check] for check in scoring.VISUAL_CHECKS if check != "label_associations"},
              "label_associations": all(value is True for value in answer["label_matches"].values()),
              "label_associations_reported": answer["label_associations"],
              "label_matches": answer["label_matches"], "judge_reason": answer["reason"]}
    if not passed:
        return {**result, "reward": 0.0, "reason": "umap_visual_contract_failed", "visual": visual}
    return {**result, "reward": summary["pre_visual_score"], "visual": visual,
            "reason": "incomplete barcode delivery" if summary["n_missing"] else "passed"}


if __name__ == "__main__":
    write(verify())
