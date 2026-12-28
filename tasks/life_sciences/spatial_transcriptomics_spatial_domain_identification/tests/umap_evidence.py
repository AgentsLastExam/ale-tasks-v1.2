"""Recreate the submitted partition and projection from a clean copy of one slice."""

import csv
import io
import json
import os
import shutil
import signal
import subprocess
import tempfile
from pathlib import Path

import numpy as np
from score_spatial_domains import LABEL_HEADER, UMAP_HEADER, CandidateError, parse_csv
from sklearn.metrics import adjusted_rand_score
from sklearn.neighbors import NearestNeighbors

DATA = Path("/opt/slice151673")
MAX_OUTPUT = 32 << 20


def replay(source, seed):
    # Only public inputs reach the child. Close off private annotations, other
    # deliverables and judge configuration before starting submitted code.
    if not (DATA / "matrix.mtx").is_file() or os.geteuid() != 0:
        raise RuntimeError("Missing replay image or verifier privileges")
    if len(source) > 65536:
        raise CandidateError("analysis.py exceeds 64 KiB")
    with tempfile.TemporaryDirectory() as name, tempfile.TemporaryFile() as output:
        work = Path(name)
        (work / "analysis.py").write_bytes(source)
        (work / "analysis.py").chmod(0o444)
        work.chmod(0o755)
        home = work / "home"
        home.mkdir()
        shutil.chown(home, "nobody", "nogroup")
        env = {
            "MALLOC_ARENA_MAX": "2",
            "PATH": "/opt/python/bin:/usr/bin:/bin",
            "HOME": str(home),
            "TMPDIR": str(home),
            "OMP_NUM_THREADS": "1",
            "OPENBLAS_NUM_THREADS": "1",
            "MKL_NUM_THREADS": "1",
            "NUMBA_NUM_THREADS": "1",
            "NUMBA_CACHE_DIR": str(home / "numba"),
        }
        command = [
            "/usr/bin/prlimit",
            "--fsize=" + str(MAX_OUTPUT),
            "--stack=4194304",
            "--as=3221225472",
            "/usr/bin/setpriv",
            "--no-new-privs",
            "--reuid=nobody",
            "--regid=nogroup",
            "--clear-groups",
            "/opt/python/bin/python3",
            "-I",
            "/opt/offline.py",
            str(work / "analysis.py"),
            str(DATA),
            str(seed),
        ]
        with subprocess.Popen(
            command,
            cwd=home,
            env=env,
            stdin=subprocess.DEVNULL,
            stdout=output,
            stderr=subprocess.DEVNULL,
            start_new_session=True,
        ) as child:
            try:
                status = child.wait(timeout=180)
            except subprocess.TimeoutExpired:
                raise CandidateError("151673 replay exceeded 180 seconds") from None
            finally:
                try:
                    os.killpg(child.pid, signal.SIGKILL)
                except ProcessLookupError:
                    pass
        if status in (126, 127) or status < 0:
            raise RuntimeError(f"Replay worker exited abnormally ({status})")
        if status:
            raise CandidateError(f"analysis.py exited with status {status}")
        output.seek(0)
        return output.read(MAX_OUTPUT)


def prepare(raw, labels_text, umap_text):
    labels = {
        r["barcode"]: r["predicted_label"]
        for r in parse_csv(
            labels_text, expected_header=LABEL_HEADER, label="151673 labels"
        )
    }
    order = [
        r["barcode"]
        for r in parse_csv(umap_text, expected_header=UMAP_HEADER, label="UMAP")
    ]
    ids, groups, vectors = [], [], []
    try:
        for row in csv.reader(io.StringIO(raw.decode("utf-8-sig")), strict=True):
            if (
                not 4 <= len(row) <= 130
                or len(ids) >= len(labels)
                or not row[1].strip()
            ):
                raise CandidateError("Invalid replay feature table")
            ids.append(row[0])
            groups.append(row[1])
            vectors.append([float(v) for v in row[2:]])
        x = np.asarray(vectors, dtype=np.float32)
    except (csv.Error, ValueError, OverflowError) as exc:
        raise CandidateError("Invalid replay feature table") from exc
    if len(ids) != len(labels) or set(ids) != set(labels) or not np.isfinite(x).all():
        raise CandidateError(
            "Replay must provide finite features for every submitted barcode exactly once"
        )
    if adjusted_rand_score([labels[b] for b in ids], groups) < 1 - 1e-10:
        raise CandidateError(
            "Replayed 151673 partition disagrees with submitted labels"
        )
    if len(np.unique(x, axis=0)) < 2:
        raise CandidateError("Constant replay representation")
    lookup = {b: i for i, b in enumerate(ids)}
    return x, [lookup[b] for b in order]


def agreement(reference, submitted):
    # Orthogonal Procrustes after centering and scaling. A rotation, reflection,
    # shift, uniform zoom or ordinary decimal rounding should not affect credit.
    def unit(a):
        a = np.asarray(a, dtype=float)
        a = a - a.mean(axis=0)
        size = np.linalg.norm(a)
        if not np.isfinite(size) or size == 0:
            raise CandidateError("Degenerate projection")
        return a / size

    a, b = unit(reference), unit(submitted)
    u, _, vt = np.linalg.svd(a.T @ b)
    return float(np.linalg.norm(a @ (u @ vt) - b))


def check_projection(source, texts, coordinates):
    import umap

    config = json.loads(texts["manifest"])
    opts = config.get("umap")
    seed = config["seed"]
    if not isinstance(opts, dict) or set(opts) != {"metric", "n_neighbors", "min_dist"}:
        raise CandidateError("Missing or invalid umap settings")
    k, dist, metric = opts["n_neighbors"], opts["min_dist"], opts["metric"]
    if not (
        type(k) is int
        and 2 <= k <= 100
        and type(dist) in (int, float)
        and 0 <= dist <= 1
        and metric in ("cosine", "euclidean", "manhattan")
        and 0 <= seed < 2**32
    ):
        raise CandidateError("Invalid UMAP parameters or seed")
    x, indices = prepare(replay(source, seed), texts["labels_151673"], texts["umap"])
    model = umap.UMAP(**opts, random_state=seed, n_jobs=1)
    projection = model.fit_transform(x)
    if not np.isfinite(projection).all() or model.graph_.nnz == 0:
        raise CandidateError("No usable UMAP graph or embedding")
    return {
        **compare(projection[indices], coordinates),
        "rows": len(x),
        "graph_edges": int(model.graph_.nnz),
        "partition_reproduced": True,
    }


def compare(projected, submitted):
    """Stochastic optimizers amplify small numerical differences between hosts."""
    residual = agreement(projected, submitted)

    def neighborhoods(points):
        return (
            NearestNeighbors(n_neighbors=15)
            .fit(points)
            .kneighbors(return_distance=False)
        )

    first, second = neighborhoods(projected), neighborhoods(submitted)
    overlap = (
        sum(len(set(a).intersection(b)) for a, b in zip(first, second)) / first.size
    )
    return {
        "passed": residual <= 0.01 or (residual <= 0.15 and overlap >= 0.8),
        "relative_error": residual,
        "neighbor_overlap": overlap,
    }
