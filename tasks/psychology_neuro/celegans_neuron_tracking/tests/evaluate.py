"""
Agent-HLE evaluator for `points_celegans_neuron_tracking`.

Usage
-----
    python evaluate.py --pred OUTPUT.h5 --gt GT.h5 [--report report.json]

The predicted file is the `task_data/{name}.h5` the agent edited (POINTS'
`Save` action writes back the `points` dataset in place). The GT file is the
withheld `gt/{name}_gt.h5` containing the published annotation in `points_full`.

Score = geometric mean of three components in [0, 1]:
  S_L1 :  anisotropic-L1 proximity     (exp(-mean_L1 / TAU_L1))
  S_P3 :  presence at distance <= 3   (wrong locations count once)
  S_NN :  nearest-neighbor identity   (within frames, pooled over points)

All distances use pixel_scale = [1, 1, 4] (from the dataset attrs).

Changed from v1.1 (for ALE): the seed frames, which the task file already annotates, are left
out of scoring, so a copy of the input no longer earns 0.18; and a slot counts as annotated
only when all three coordinates are finite, so one (x, y, NaN) slot no longer makes the mean L1
infinite and the whole score 0.

Exits with status 0; prints final score and JSON breakdown.
"""
from __future__ import annotations
import argparse, json, sys
from dataclasses import dataclass
import numpy as np

TAU_L1    = 6.0    # voxels — S_L1 = exp(-mean_L1 / TAU_L1)
P3_THRESH = 3.0    # voxels — anisotropic L1 threshold for TP at localization
EPS       = 1e-12


# --------------------------------------------------------------------------- #
def load_points(path: str, key: str) -> tuple[np.ndarray, np.ndarray]:
    """Return (points (T, K+1, 3) float32, pixel_scale (3,) float)."""
    import h5py

    with h5py.File(path, "r") as f:
        pts = np.array(f[key]).astype(np.float32)
        scale = np.asarray(f.attrs.get("pixel_scale", [1, 1, 4])).astype(np.float64)
    assert pts.ndim == 3 and pts.shape[2] == 3, f"{path}:{key} must be (T, N+1, 3)"
    return pts, scale


def anisotropic_l1(a: np.ndarray, b: np.ndarray, scale: np.ndarray) -> np.ndarray:
    """Weighted L1. a, b: (..., 3). scale: (3,). Returns (...,)."""
    return (np.abs(a - b) * scale[None, :]).sum(axis=-1)


def anisotropic_l1_matrix(A: np.ndarray, B: np.ndarray, scale: np.ndarray) -> np.ndarray:
    """Pairwise anisotropic L1 between (m, 3) A and (n, 3) B -> (m, n)."""
    return (np.abs(A[:, None, :] - B[None, :, :]) * scale[None, None, :]).sum(axis=-1)


# --------------------------------------------------------------------------- #
@dataclass
class Breakdown:
    s_L1: float
    s_P3: float
    s_NN: float
    final: float
    stats: dict


def score(pred: np.ndarray, gt: np.ndarray, scale: np.ndarray, seed_frames=()) -> Breakdown:
    """
    pred, gt: (T, K+1, 3) float32 with NaN where not annotated. Index 0 is
    the POINTS sentinel and must be NaN; it is ignored.
    """
    assert pred.shape == gt.shape, f"shape mismatch: pred {pred.shape} vs gt {gt.shape}"
    keep = np.setdiff1d(np.arange(pred.shape[0]), np.asarray(seed_frames, dtype=int))
    pred, gt = pred[keep], gt[keep]
    T, Kp1, _ = pred.shape
    if Kp1 < 2:
        raise ValueError("need at least one real neuron slot")

    # Drop the sentinel column at index 0 for scoring.
    pred = pred[:, 1:, :]
    gt   = gt[:, 1:, :]
    K = pred.shape[1]

    pred_valid = np.isfinite(pred).all(axis=-1)   # (T, K)
    gt_valid   = np.isfinite(gt).all(axis=-1)     # (T, K)

    # -------------- 1. Anisotropic L1 ---------------------------------------
    both = pred_valid & gt_valid           # (T, K)
    if both.any():
        d_both = anisotropic_l1(pred[both], gt[both], scale)   # (M,)
        mean_L1 = float(d_both.mean())
    else:
        mean_L1 = float("inf")
    s_L1 = float(np.exp(-mean_L1 / TAU_L1)) if np.isfinite(mean_L1) else 0.0

    # -------------- 2. Presence-aware F1 @ 3 --------------------------------
    # labels per (t, i):
    #   TP       : both_valid and dist <= P3_THRESH
    #   WrongLoc : both_valid and dist >  P3_THRESH
    #   FP       : pred_valid and not gt_valid
    #   FN       : gt_valid   and not pred_valid
    dist_full = np.full((T, K), np.inf, dtype=np.float64)
    if both.any():
        dist_full[both] = d_both
    TP       = int(((dist_full <= P3_THRESH) & both).sum())
    wrong_loc = int(((dist_full >  P3_THRESH) & both).sum())
    FP = int((pred_valid & ~gt_valid).sum())
    FN = int((gt_valid   & ~pred_valid).sum())
    denom = 2 * TP + FP + FN + wrong_loc
    s_P3 = float(2 * TP / denom) if denom > 0 else 0.0

    # -------------- 3. Nearest-neighbor identity match ---------------------
    # Per frame t: for each pred point, find nearest GT point (any id) and
    # check that its id matches. Same reversed (GT→pred). Average the two.
    n_pred = int(pred_valid.sum())
    n_gt = int(gt_valid.sum())
    fwd_matches = 0
    rev_matches = 0
    for t in range(T):
        pv = pred_valid[t]
        gv = gt_valid[t]
        P = pred[t][pv]       # (m, 3)
        G = gt[t][gv]         # (n, 3)
        p_idx = np.nonzero(pv)[0]   # pred slot indices (0..K-1)
        g_idx = np.nonzero(gv)[0]   # gt slot indices

        if len(P) == 0 or len(G) == 0:
            continue

        D = anisotropic_l1_matrix(P, G, scale)   # (m, n)

        # Forward: for each pred point, nearest GT -> must have same slot id.
        nearest_g_for_p = D.argmin(axis=1)        # (m,)
        fwd_match = (g_idx[nearest_g_for_p] == p_idx)
        fwd_matches += int(fwd_match.sum())

        # Reverse: for each GT point, nearest pred -> must have same slot id.
        nearest_p_for_g = D.argmin(axis=0)        # (n,)
        rev_match = (p_idx[nearest_p_for_g] == g_idx)
        rev_matches += int(rev_match.sum())

    fwd = fwd_matches / n_pred if n_pred else 0.0
    rev = rev_matches / n_gt if n_gt else 0.0
    s_NN = 0.5 * (fwd + rev)

    # -------------- combined ------------------------------------------------
    final = float((max(s_L1, EPS) * max(s_P3, EPS) * max(s_NN, EPS)) ** (1/3))
    # if any component is truly 0 the product is 0 (EPS is just to avoid log(0))
    if min(s_L1, s_P3, s_NN) == 0.0:
        final = 0.0

    z_error = np.abs(pred[:, :, 2][both] - gt[:, :, 2][both]) * scale[2]
    stats = dict(
        T=T, K=K, seed_frames_excluded=[int(s) for s in seed_frames],
        n_pred_valid=n_pred,
        n_gt_valid=n_gt,
        n_both_valid=int(both.sum()),
        n_gt_frames_without_pred=int((gt_valid.any(axis=1) & ~pred_valid.any(axis=1)).sum()),
        TP=TP, FP=FP, FN=FN, WrongLoc=wrong_loc,
        wrong_loc_z_alone_over_threshold=int((z_error > P3_THRESH).sum()),
        mean_L1_voxels=mean_L1,
        fwd_nn_matches=fwd_matches, rev_nn_matches=rev_matches,
        fwd_nn_acc=fwd, rev_nn_acc=rev,
        tau_L1=TAU_L1, p3_thresh=P3_THRESH,
        pixel_scale=scale.tolist(),
    )
    return Breakdown(s_L1, s_P3, s_NN, final, stats)


# --------------------------------------------------------------------------- #
def main():
    import h5py

    ap = argparse.ArgumentParser()
    ap.add_argument("--pred", required=True,
                    help="Agent's output .h5 (reads dataset 'points')")
    ap.add_argument("--gt",   required=True,
                    help="Ground-truth .h5 (reads dataset 'points_full')")
    ap.add_argument("--report", default=None,
                    help="Optional JSON report path")
    args = ap.parse_args()

    pred_pts, pred_scale = load_points(args.pred, "points")
    gt_pts,   gt_scale   = load_points(args.gt,   "points_full")

    # Prefer GT's pixel_scale attr (both should match).
    scale = gt_scale if np.all(np.isfinite(gt_scale)) else pred_scale

    with h5py.File(args.gt, "r") as reference:
        seed_frames = reference.attrs["seed_frames"]
    b = score(pred_pts, gt_pts, scale, seed_frames)

    report = {
        "pred_file":  args.pred,
        "gt_file":    args.gt,
        "components": {"S_L1": b.s_L1, "S_P3": b.s_P3, "S_NN": b.s_NN},
        "final":      b.final,
        "stats":      b.stats,
    }

    print(json.dumps(report, indent=2, default=float))
    if args.report:
        with open(args.report, "w") as f:
            json.dump(report, f, indent=2, default=float)
        print(f"\nwrote {args.report}", file=sys.stderr)


if __name__ == "__main__":
    main()
