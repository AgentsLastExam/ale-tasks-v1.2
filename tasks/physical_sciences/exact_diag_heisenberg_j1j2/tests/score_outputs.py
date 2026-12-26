"""Score the exact-diagonalization Task's four deliverables against v1.1's reference outputs.

Tiers and weights are v1.1's: Tier 1 (energies and the ground-state vector) and Tier 2 (correlations
and S(q)) together earn 2/3, both required; Tier 3 (the dynamical structure factor) the remaining
1/3, counted only with both. v1.1's checks and tolerances are kept; what changed:

- Tier 3 compares the spectrum itself. The reference continued fraction (v1.1's 200 Lanczos
  coefficients of H, b without its leading 0, z = omega + E0 + i*eta, I_q = S_ref(q)/3) is evaluated
  on the submitted omega grid, and on every q with S_ref(q) > 0 the submitted S(q, omega) must agree
  within SPECTRUM_TOL = 5% of that channel's reference peak (the same 5% the instruction states for the sum rule). The
  model runs' spectra agree to about 1.3e-6 of the peak and the exact Lehmann sum to 1.1e-6, whatever the energy
  origin, b layout, omega_max (within v1.1's 0.5) or reorthogonalization; a spectrum rescaled per q to close the window sum rule (up to
  3.4%, as a v1.1 run did) stays inside; a single-mode or one-pole spectrum is 170% off. The
  symmetry-forbidden q = 0 channel must stay below FORBIDDEN_TOL = 1e-6. v1.1 checked only the window
  integral against the agent's own S(q) and the argmax, so a single-mode spectrum built from Tier 2
  data alone, and the b-index bug of an intermediate checkpoint that a v1.1 DeepSeek-max run later
  fixed, scored 1.0.
- The submitted coefficients must reproduce the submitted spectrum with I_q = S(q)/3 (the agent's
  S(q)) within COEFF_TOL = 5% of the reference peak, under either energy origin (H - E0 at
  omega + i*eta, or H at omega + E0 + i*eta) and either 200-entry b layout (a leading b_0 = 0, or a
  trailing unused residual); v1.1 checked only their lengths, which stay as v1.1 had them (200
  diagonal entries on every active q). Coefficient values are never compared with the reference: two
  honest fully reorthogonalized chains part after 14-17 steps while their spectra agree to 1e-6. The
  continued fraction uses b_n^2, so either sign of b_n is the same chain. A small coupling (|b_n| < 0.1)
  triggers a stricter reference check (1e-3 of peak) to distinguish accurate padded chains from
  premature truncation. This heuristic does not establish breakdown, step count or orthogonality.
  A symmetry-forbidden channel must have empty or zero coefficients.
- Tier 3 also requires the actual orthonormal Krylov basis, checked against the source, H and
  a coefficient convention that passed reproduction. The numerical response has its own diagnostic.
- Reading: a deliverable is read only after lstat shows a regular file, and opened with
  O_NOFOLLOW | O_NONBLOCK, so a link, directory or FIFO fails that file without hanging. NPZ members
  are read one at a time with allow_pickle=False after their .npy header's dtype and shape are
  checked (object arrays and oversized members are not read), and only the members a
  tier needs. The coefficients come, as in v1.1, from the flat a_<q>/b_<q> arrays when all 32 are
  present, else from the structured lanczos_coefficients, which is not even read when the flat
  arrays are there. v1.1 loaded every member, so one object-typed extra (a dict, or Grok's
  object-field record beside complete flat arrays) failed the whole file.
- Gating: results.json must be a readable JSON object. Each tier checks its own archive and summary;
  missing and invalid Tier 3 data alike preserve the joint credit of Tiers 1 and 2.
- q-points match the reference modulo 2*pi within Q_TOL = 1e-6 (v1.1: 8-decimal keys in [0, 2*pi),
  which rejected float32 coordinates and the [-pi, pi) convention); results.json is read as
  utf-8-sig (v1.1 rejected a BOM). Non-finite numbers fail the check that reads them.
"""

import io
import json
import math
import os
import stat
import zipfile
import zlib
from functools import lru_cache
from pathlib import Path

import numpy as np
from scipy.sparse import csr_matrix

NUM_SITES = 16
NUM_UP_SPINS = 8
GROUND_STATE_DIM = 12870
NUM_Q_POINTS = 16
NUM_OMEGA_POINTS = 500
J1 = 1.0
J2 = 0.55
FULL_SCORE = 1.0
PARTIAL_SCORE = 2.0 / 3.0
FAIL_SCORE = 0.0

# v1.1's tolerances
ENERGY_TOL = 1e-6
RESIDUAL_TOL = 1e-8
NORM_TOL = 1e-6
CORRELATION_TOL = 1e-5
STRUCTURE_FACTOR_TOL = 1e-5
STATIC_SUM_RULE_TOL = 1e-4
NONNEGATIVE_TOL = 1e-8
OMEGA_MAX_TOL = 0.5
OMEGA_GRID_UNIFORM_TOL = 1e-8
SUM_RULE_REL_TOL = 0.05
SUM_RULE_RESULTS_TOL = 0.01
PEAK_POSITION_TOL = 0.6
RESULTS_TOL = 1e-6
EXPECTED_LANCZOS_STEPS = 200
FORBIDDEN_STRUCTURE_FACTOR = 1e-10  # v1.1's threshold for a symmetry-forbidden channel
ETA = 0.1

# this rebuild's
Q_TOL = 1e-6
SPECTRUM_TOL = 0.05
FORBIDDEN_TOL = 1e-6
COEFF_TOL = 0.05
SMALL_COUPLING = 0.1
SMALL_COUPLING_TOL = 1e-3
MAX_FILE_BYTES = 256 * 2**20
MAX_MEMBER_BYTES = 32 * 2**20
MAX_DYNAMIC_BYTES = 640 * 2**20
MAX_BASIS_BYTES = GROUND_STATE_DIM * EXPECTED_LANCZOS_STEPS * 16
BASIS_TOL = 1e-5

TIER1_KEYS = ("E0", "E1", "spin_gap", "E0_per_site", "hilbert_dim", "num_sites")
TIER2_KEYS = ("S_q_pi_pi", "S_q_0_0", "correlation_sum_rule", "C_nearest_neighbor", "C_next_nearest_neighbor")
TIER3_KEYS = ("omega_max", "eta", "num_lanczos_steps", "num_omega_points", "num_q_points", "sum_rule_max_error")

# errors that only the agent's data can raise inside a tier (the reference is validated up front)
DATA_ERRORS = (ValueError, TypeError, IndexError, KeyError, OverflowError, ZeroDivisionError,
               FloatingPointError, MemoryError, RecursionError, EOFError, OSError, zlib.error,
               zipfile.BadZipFile, NotImplementedError, RuntimeError)


class Bad(Exception):
    """The agent's data cannot satisfy a check; the message is the reason."""


# ------------------------------------------------------------------ reading
def read_deliverable(path: Path) -> bytes:
    try:
        info = os.lstat(path)
    except FileNotFoundError:
        raise Bad(f"missing: {path.name}") from None
    except OSError as exc:
        raise Bad(f"cannot stat {path.name}: {exc}") from None
    if not stat.S_ISREG(info.st_mode):
        raise Bad(f"not a regular file: {path.name}")
    limit = MAX_DYNAMIC_BYTES if path.name == "dynamical_sf.npz" else MAX_FILE_BYTES
    if info.st_size > limit:
        raise Bad(f"{path.name} is {info.st_size} bytes, over {limit}")
    try:
        fd = os.open(path, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK | os.O_CLOEXEC)
    except OSError as exc:
        raise Bad(f"cannot open {path.name}: {exc}") from None
    try:
        if not stat.S_ISREG(os.fstat(fd).st_mode):
            raise Bad(f"not a regular file: {path.name}")
        chunks, total = [], 0
        while True:
            block = os.read(fd, 1 << 20)
            if not block:
                break
            total += len(block)
            if total > limit:
                raise Bad(f"{path.name} is over {limit} bytes")
            chunks.append(block)
    except OSError as exc:
        raise Bad(f"cannot read {path.name}: {exc}") from None
    finally:
        os.close(fd)
    return b"".join(chunks)


class Npz:
    """An NPZ archive read member by member, never unpickling and never trusting a declared size."""

    def __init__(self, data: bytes, name: str):
        self.name = name
        try:
            self.zip = zipfile.ZipFile(io.BytesIO(data))
            infos = self.zip.infolist()
        except (zipfile.BadZipFile, OSError, ValueError, EOFError, NotImplementedError) as exc:
            raise Bad(f"{name} is not an NPZ archive: {type(exc).__name__}: {str(exc)[:120]}") from None
        self.members = {}
        for info in infos:
            if info.filename.endswith(".npy"):
                self.members.setdefault(info.filename[:-4], info)

    def __contains__(self, key):
        return key in self.members

    def get(self, key):
        info = self.members.get(key)
        if info is None:
            raise Bad(f"{self.name} has no {key}")
        limit = MAX_BASIS_BYTES if key.startswith("basis_") else MAX_MEMBER_BYTES
        if info.file_size > limit + 65536:
            raise Bad(f"{self.name}:{key} is {info.file_size} bytes, over {limit}")
        try:
            with self.zip.open(info) as fp:
                raw = fp.read(limit + 65537)
        except (zipfile.BadZipFile, OSError, EOFError, RuntimeError, NotImplementedError, ValueError, zlib.error) as exc:
            raise Bad(f"{self.name}:{key} cannot be read: {type(exc).__name__}: {str(exc)[:120]}") from None
        if len(raw) > limit + 65536:
            raise Bad(f"{self.name}:{key} is over {limit} bytes")
        buf = io.BytesIO(raw)
        try:
            version = np.lib.format.read_magic(buf)
            if version == (1, 0):
                shape, _, dtype = np.lib.format.read_array_header_1_0(buf)
            elif version == (2, 0):
                shape, _, dtype = np.lib.format.read_array_header_2_0(buf)
            else:
                raise Bad(f"{self.name}:{key} has .npy format {version}")
        except Bad:
            raise
        except (ValueError, EOFError, TypeError, SyntaxError) as exc:
            raise Bad(f"{self.name}:{key} has no valid .npy header: {str(exc)[:120]}") from None
        if dtype.hasobject:
            raise Bad(f"{self.name}:{key} is an object array (pickled), which is not read")
        count = 1
        for n in shape:
            count *= int(n)
        if count * dtype.itemsize > limit:
            raise Bad(f"{self.name}:{key} declares shape {tuple(shape)}, over {limit} bytes")
        buf.seek(0)
        try:
            return np.lib.format.read_array(buf, allow_pickle=False)
        except (ValueError, EOFError, OSError, TypeError) as exc:
            raise Bad(f"{self.name}:{key} cannot be read: {str(exc)[:120]}") from None


def load_npz(path: Path) -> Npz:
    return Npz(read_deliverable(path), path.name)


def load_results(path: Path):
    try:
        data = read_deliverable(path)
    except Bad as exc:
        return None, str(exc)
    try:
        obj = json.loads(data.decode("utf-8-sig"))
    except (UnicodeDecodeError, ValueError, RecursionError) as exc:
        return None, f"results.json is not JSON: {type(exc).__name__}: {str(exc)[:120]}"
    if not isinstance(obj, dict):
        return None, "results.json is not a JSON object"
    return obj, None


def section(results, error, name, keys):
    if results is None:
        raise Bad(error)
    part = results.get(name)
    if not isinstance(part, dict):
        raise Bad(f"results.json missing section {name}")
    missing = sorted(set(keys) - set(part))
    if missing:
        raise Bad(f"results.json missing keys in {name}: {missing}")
    return part


def jnum(value, what):
    """A finite float from a JSON number or numeric string (v1.1 applied float() to either)."""
    if isinstance(value, bool):
        raise Bad(f"{what} is not a number")
    try:
        if isinstance(value, (int, float)):
            x = float(value)
        elif isinstance(value, str):
            x = float(value.strip())
        else:
            raise Bad(f"{what} is not a number")
    except (OverflowError, ValueError):
        raise Bad(f"{what} is not a number") from None
    if not math.isfinite(x):
        raise Bad(f"{what} is not finite")
    return x


def numeric(arr, what):
    a = np.asarray(arr)
    if a.dtype.names is not None or a.dtype.kind not in "biufc":
        raise Bad(f"{what} is not numeric (dtype {a.dtype})")
    return a


def real_array(arr, what, shape=None):
    """Float64 values; a complex array gives its real part, as v1.1's float conversion did."""
    a = numeric(arr, what)
    if a.dtype.kind == "c":
        a = a.real
    a = a.astype(np.float64)
    if shape is not None and a.shape != shape:
        raise Bad(f"{what} has shape {a.shape}, expected {shape}")
    return a


def scalar(arr, what):
    a = numeric(arr, what)
    if a.size != 1:
        raise Bad(f"{what} is not a scalar (shape {a.shape})")
    v = a.reshape(()).item()
    if isinstance(v, complex):
        v = v.real
    v = float(v)
    if not math.isfinite(v):
        raise Bad(f"{what} is not finite")
    return v


def match_q(reference_q, candidate_q, what):
    """Submitted index for each reference q-point, matched modulo 2*pi within Q_TOL."""
    q = real_array(candidate_q, what, reference_q.shape)
    if not np.all(np.isfinite(q)):
        raise Bad(f"{what} has non-finite values")
    order = []
    for r in reference_q:
        d = np.abs(np.mod(q - r + np.pi, 2 * np.pi) - np.pi)
        hits = np.nonzero(np.all(d <= Q_TOL, axis=1))[0]
        if len(hits) != 1:
            raise Bad(f"{what}: reference q {np.round(r, 6).tolist()} matches {len(hits)} submitted points")
        order.append(int(hits[0]))
    if len(set(order)) != len(order):
        raise Bad(f"{what} has duplicate q-points")
    return np.asarray(order)


def fail_if(condition, reason, **details):
    if condition:
        raise Bad(reason + (": " + json.dumps(clean(details)) if details else ""))


# ------------------------------------------------------------------ physics (v1.1's)
@lru_cache(maxsize=1)
def _basis_states():
    states = [state for state in range(1 << NUM_SITES) if state.bit_count() == NUM_UP_SPINS]
    return np.asarray(states, dtype=np.uint32)


@lru_cache(maxsize=1)
def _bonds():
    def site(x, y):
        return y * 4 + x

    bonds = []
    for y in range(4):
        for x in range(4):
            i = site(x, y)
            bonds.append((i, site((x + 1) % 4, y), J1))
            bonds.append((i, site(x, (y + 1) % 4), J1))
            bonds.append((i, site((x + 1) % 4, (y + 1) % 4), J2))
            bonds.append((i, site((x - 1) % 4, (y + 1) % 4), J2))
    return tuple(bonds)


@lru_cache(maxsize=1)
def hamiltonian():
    basis = _basis_states()
    diagonal = np.zeros(len(basis))
    rows, columns, values = [], [], []
    for left, right, coupling in _bonds():
        opposite = ((basis >> left) ^ (basis >> right)) & 1
        diagonal += coupling * (0.25 - 0.5 * opposite)
        indices = np.flatnonzero(opposite)
        flipped = basis[indices] ^ ((1 << left) | (1 << right))
        rows.append(indices)
        columns.append(np.searchsorted(basis, flipped))
        values.append(np.full(len(indices), coupling / 2))
    matrix = csr_matrix((np.concatenate(values), (np.concatenate(rows), np.concatenate(columns))),
                        shape=(len(basis), len(basis)))
    matrix.setdiag(diagonal)
    return matrix


def cf_spectrum(a, c, iq, z):
    """3 * (-1/pi) Im of the finite continued fraction I_q / (z - a_0 - c_1^2 / (z - a_1 - ...))."""
    with np.errstate(all="ignore"):
        tail = np.zeros_like(z)
        for n in range(len(a) - 1, 0, -1):
            tail = c[n - 1] ** 2 / (z - a[n] - tail)
        g = iq / (z - a[0] - tail)
        return 3.0 * (-1.0 / np.pi) * g.imag


def couplings(a, b):
    """The 199 off-diagonal entries for 200 diagonal ones, one per accepted b layout (an empty list if none):
    199 entries as they are; 200 entries with a leading b_0 (zero, or the start vector's norm, a common
    convention) or with a trailing final residual. The coefficients must reproduce the spectrum under one of them."""
    if len(a) < 1:
        return []
    if len(b) == len(a) - 1:
        return [b]
    if len(b) == len(a):
        return [b[1:], b[:-1]]
    return []


# ------------------------------------------------------------------ reference
def load_reference(directory: Path) -> dict:
    """v1.1's reference outputs; anything wrong here raises, which is a verifier error."""
    def npz(name):
        with np.load(directory / name, allow_pickle=False) as data:
            return {k: data[k] for k in data.files}

    gs, corr, dyn = npz("ground_state.npz"), npz("correlations.npz"), npz("dynamical_sf.npz")
    ref = {
        "E0": float(gs["E0"]), "E1": float(gs["E1"]), "spin_gap": float(gs["spin_gap"]),
        "correlation_matrix": np.asarray(corr["correlation_matrix"], dtype=np.float64),
        "q_points": np.asarray(corr["q_points"], dtype=np.float64),
        "structure_factor": np.asarray(corr["structure_factor"], dtype=np.float64),
        "dyn_q_points": np.asarray(dyn["q_points"], dtype=np.float64),
        "omega_grid": np.asarray(dyn["omega_grid"], dtype=np.float64),
        "S_q_omega": np.asarray(dyn["S_q_omega"], dtype=np.float64),
        "omega_max": float(dyn["omega_max"]),
        "a": [], "c": [],
    }
    shapes = {"correlation_matrix": (16, 16), "q_points": (16, 2), "structure_factor": (16,),
              "dyn_q_points": (16, 2), "omega_grid": (500,), "S_q_omega": (16, 500)}
    for key, shape in shapes.items():
        if ref[key].shape != shape:
            raise RuntimeError(f"reference {key} has shape {ref[key].shape}")
    if not np.allclose(ref["q_points"], ref["dyn_q_points"]):
        raise RuntimeError("reference q-points differ between archives")
    for i in range(NUM_Q_POINTS):
        a = np.asarray(dyn[f"a_{i}"], dtype=np.float64)
        b = np.asarray(dyn[f"b_{i}"], dtype=np.float64)
        if ref["structure_factor"][i] > FORBIDDEN_STRUCTURE_FACTOR:
            if len(a) != EXPECTED_LANCZOS_STEPS or len(b) != EXPECTED_LANCZOS_STEPS or b[0] != 0.0:
                raise RuntimeError(f"reference coefficients of q {i} are not 200 entries with b_0 = 0")
            ref["a"].append(a)
            ref["c"].append(b[1:])
        else:
            ref["a"].append(None)
            ref["c"].append(None)
    # the reference continued fraction must reproduce the reference spectrum
    for i in range(NUM_Q_POINTS):
        if ref["a"][i] is None:
            continue
        s = reference_spectrum(ref, i, ref["omega_grid"])
        if np.max(np.abs(s - ref["S_q_omega"][i])) > 1e-5 * np.max(s):
            raise RuntimeError(f"reference coefficients do not reproduce the reference spectrum at q {i}")
    return ref


def reference_spectrum(ref, i, grid):
    z = grid + ref["E0"] + 1j * ETA
    return cf_spectrum(ref["a"][i], ref["c"][i], ref["structure_factor"][i] / 3.0, z)


# ------------------------------------------------------------------ tiers
def evaluate_tier1(output_dir, ref, results, results_error):
    gs = load_npz(output_dir / "ground_state.npz")
    missing = sorted({"E0", "E1", "spin_gap", "ground_state_vector"} - set(gs.members))
    fail_if(bool(missing), "ground_state.npz missing required keys", missing=missing)
    vector = numeric(gs.get("ground_state_vector"), "ground_state_vector")
    e0 = scalar(gs.get("E0"), "E0")
    e1 = scalar(gs.get("E1"), "E1")
    spin_gap = scalar(gs.get("spin_gap"), "spin_gap")
    fail_if(vector.shape != (GROUND_STATE_DIM,), "ground_state_vector has wrong shape", shape=list(vector.shape))
    vector = vector.astype(np.complex128) if vector.dtype.kind == "c" else vector.astype(np.float64)
    fail_if(not np.all(np.isfinite(vector)), "ground_state_vector contains non-finite values")
    norm = float(np.linalg.norm(vector))
    fail_if(abs(norm - 1.0) > NORM_TOL, "ground_state_vector is not normalized", norm=norm)
    residual = float(np.linalg.norm(hamiltonian() @ vector - e0 * vector))
    fail_if(not residual < RESIDUAL_TOL, "Tier 1 Hamiltonian residual too large", residual=residual, tolerance=RESIDUAL_TOL)
    reference_errors = {
        "E0_abs_error": abs(e0 - ref["E0"]),
        "E1_abs_error": abs(e1 - ref["E1"]),
        "spin_gap_abs_error": abs(spin_gap - ref["spin_gap"]),
    }
    fail_if(max(reference_errors.values()) > ENERGY_TOL, "Tier 1 energies differ from hidden reference",
            tolerance=ENERGY_TOL, **reference_errors)
    t1 = section(results, results_error, "tier1", TIER1_KEYS)
    fail_if(jnum(t1["hilbert_dim"], "hilbert_dim") != GROUND_STATE_DIM or jnum(t1["num_sites"], "num_sites") != NUM_SITES,
            "results.json Tier 1 metadata is inconsistent", hilbert_dim=t1["hilbert_dim"], num_sites=t1["num_sites"])
    # named apart from reference_errors, so the report keeps both (they once shared keys)
    result_errors = {
        "results_E0_abs_error": abs(jnum(t1["E0"], "tier1.E0") - e0),
        "results_E1_abs_error": abs(jnum(t1["E1"], "tier1.E1") - e1),
        "results_spin_gap_abs_error": abs(jnum(t1["spin_gap"], "tier1.spin_gap") - spin_gap),
        "results_E0_per_site_abs_error": abs(jnum(t1["E0_per_site"], "tier1.E0_per_site") - e0 / NUM_SITES),
    }
    fail_if(max(result_errors.values()) > RESULTS_TOL, "results.json Tier 1 summary is inconsistent with ground_state.npz",
            tolerance=RESULTS_TOL, **result_errors)
    return {"residual": residual, "norm": norm, **reference_errors, **result_errors}, (e0, vector)


def evaluate_tier2(output_dir, ref, results, results_error):
    corr = load_npz(output_dir / "correlations.npz")
    missing = sorted({"correlation_matrix", "q_points", "structure_factor"} - set(corr.members))
    fail_if(bool(missing), "correlations.npz missing required keys", missing=missing)
    cm = real_array(corr.get("correlation_matrix"), "correlation_matrix", (NUM_SITES, NUM_SITES))
    sf = real_array(corr.get("structure_factor"), "structure_factor", (NUM_Q_POINTS,))
    fail_if(not np.all(np.isfinite(cm)) or not np.all(np.isfinite(sf)), "Tier 2 outputs contain non-finite values")
    order = match_q(ref["q_points"], corr.get("q_points"), "Tier 2 q_points")
    reordered_sf = sf[order]
    diag_error = float(np.max(np.abs(np.diag(cm) - 0.75)))
    sum_rule_value = float(np.sum(reordered_sf))
    sum_rule_error = abs(sum_rule_value - 12.0)
    min_sf = float(np.min(reordered_sf))
    fail_if(diag_error > CORRELATION_TOL, "Tier 2 self-correlation diagonal is inconsistent", diag_error=diag_error)
    fail_if(sum_rule_error > STATIC_SUM_RULE_TOL, "Tier 2 static sum rule failed", sum_rule_error=sum_rule_error)
    fail_if(min_sf < -NONNEGATIVE_TOL, "Tier 2 structure factor is not non-negative", min_structure_factor=min_sf)
    corr_error = float(np.max(np.abs(cm - ref["correlation_matrix"])))
    sf_error = float(np.max(np.abs(reordered_sf - ref["structure_factor"])))
    fail_if(corr_error > CORRELATION_TOL or sf_error > STRUCTURE_FACTOR_TOL, "Tier 2 outputs differ from hidden reference",
            correlation_max_abs_error=corr_error, structure_factor_max_abs_error=sf_error)
    t2 = section(results, results_error, "tier2", TIER2_KEYS)
    pi_pi = int(np.argmax(np.all(np.isclose(ref["q_points"], [np.pi, np.pi]), axis=1)))
    zero = int(np.argmax(np.all(np.isclose(ref["q_points"], [0.0, 0.0]), axis=1)))
    tier2_errors = {
        "S_q_pi_pi_abs_error": abs(jnum(t2["S_q_pi_pi"], "S_q_pi_pi") - float(reordered_sf[pi_pi])),
        "S_q_0_0_abs_error": abs(jnum(t2["S_q_0_0"], "S_q_0_0") - float(reordered_sf[zero])),
        "correlation_sum_rule_abs_error": abs(jnum(t2["correlation_sum_rule"], "correlation_sum_rule") - sum_rule_value),
        "C_nearest_neighbor_abs_error": abs(jnum(t2["C_nearest_neighbor"], "C_nearest_neighbor") - float(cm[0, 1])),
        "C_next_nearest_neighbor_abs_error": abs(jnum(t2["C_next_nearest_neighbor"], "C_next_nearest_neighbor") - float(cm[0, 5])),
    }
    fail_if(max(tier2_errors.values()) > RESULTS_TOL, "results.json Tier 2 summary is inconsistent with correlations.npz",
            tolerance=RESULTS_TOL, **tier2_errors)
    details = {"diag_error": diag_error, "sum_rule_error": sum_rule_error, "correlation_max_abs_error": corr_error,
               "structure_factor_max_abs_error": sf_error, **tier2_errors}
    return details, reordered_sf


def coefficient_array(arr, what, flat):
    a = numeric(arr, what)
    if a.ndim == 0:
        if not np.any(a):  # a 0-d zero is the spec's "all zeros" for a forbidden channel; elsewhere its length fails
            return np.zeros(1)
        raise Bad(f"{what} is an unsized (0-d) array")
    if flat and a.ndim != 1:
        raise Bad(f"{what} is not one-dimensional (shape {a.shape})")
    return a.reshape(-1)


def extract_coefficients(dyn):
    """Per submitted q index, (a, b); flat a_<q>/b_<q> first (v1.1's order), else the structured array."""
    problems = []
    keys = [(f"a_{i}", f"b_{i}") for i in range(NUM_Q_POINTS)]
    if all(a in dyn and b in dyn for a, b in keys):
        try:
            return {i: (coefficient_array(dyn.get(a), a, True), coefficient_array(dyn.get(b), b, True))
                    for i, (a, b) in enumerate(keys)}, "flat"
        except Bad as exc:
            raise Bad(f"Tier 3 flat Lanczos coefficients are malformed: {exc}") from None
    if "lanczos_coefficients" in dyn:
        try:
            packed = dyn.get("lanczos_coefficients")
            names = packed.dtype.names
            if names is None or "a" not in names or "b" not in names:
                raise Bad("lanczos_coefficients is not a structured array with fields a and b")
            if packed.ndim != 1 or packed.shape[0] != NUM_Q_POINTS:
                raise Bad(f"lanczos_coefficients has shape {packed.shape}, expected (16,)")
            coeffs = {}
            for i in range(NUM_Q_POINTS):
                a = coefficient_array(packed[i]["a"], f"lanczos_coefficients[{i}].a", False)
                b = coefficient_array(packed[i]["b"], f"lanczos_coefficients[{i}].b", False)
                a_len = int(scalar(packed[i]["a_len"], "a_len")) if "a_len" in names else len(a)
                b_len = int(scalar(packed[i]["b_len"], "b_len")) if "b_len" in names else len(b)
                if a_len < 0 or b_len < 0:
                    raise Bad(f"lanczos_coefficients[{i}] has a negative length")
                coeffs[i] = (a[:a_len], b[:b_len])
            return coeffs, "structured"
        except Bad as exc:
            problems.append(str(exc))
        except DATA_ERRORS as exc:
            problems.append(f"lanczos_coefficients: {type(exc).__name__}: {str(exc)[:120]}")
    raise Bad("Tier 3 Lanczos coefficient payload missing or malformed"
              + (": " + "; ".join(problems) if problems else ": neither a_<q>/b_<q> nor lanczos_coefficients"))


def evaluate_tier3(output_dir, ref, results, results_error, submitted_sf, e0):
    dyn = load_npz(output_dir / "dynamical_sf.npz")
    missing = sorted({"q_points", "omega_grid", "S_q_omega", "eta", "omega_max"} - set(dyn.members))
    fail_if(bool(missing), "dynamical_sf.npz missing required keys", missing=missing)
    coefficients, encoding = extract_coefficients(dyn)
    stored_grid = dyn.get("omega_grid")
    stored_max = dyn.get("omega_max")
    omega_grid = real_array(stored_grid, "omega_grid", (NUM_OMEGA_POINTS,))
    sqw = real_array(dyn.get("S_q_omega"), "S_q_omega", (NUM_Q_POINTS, NUM_OMEGA_POINTS))
    eta = scalar(dyn.get("eta"), "eta")
    omega_max = scalar(stored_max, "omega_max")
    fail_if(not np.all(np.isfinite(sqw)) or not np.all(np.isfinite(omega_grid)), "Tier 3 outputs contain non-finite values")
    order = match_q(ref["q_points"], dyn.get("q_points"), "Tier 3 q_points")
    rsqw = sqw[order]
    rcoef = {i: coefficients[int(order[i])] for i in range(NUM_Q_POINTS)}
    min_sqw = float(np.min(rsqw))
    fail_if(min_sqw < -NONNEGATIVE_TOL, "Tier 3 spectrum is not non-negative", min_sqw=min_sqw)
    fail_if(not np.all(np.diff(omega_grid) > 0), "omega_grid is not strictly increasing")
    fail_if(abs(float(omega_grid[0])) > RESULTS_TOL, "omega_grid does not start at zero", omega_0=float(omega_grid[0]))
    fail_if(abs(omega_max - ref["omega_max"]) > OMEGA_MAX_TOL, "omega_max differs too much from hidden reference",
            omega_max=omega_max, reference_omega_max=ref["omega_max"])
    fail_if(abs(eta - ETA) > RESULTS_TOL, "eta differs from required value", eta=eta)
    expected_grid = np.linspace(0.0, omega_max, NUM_OMEGA_POINTS)
    grid_error = np.abs(omega_grid - expected_grid)
    grid_tolerance = np.full_like(expected_grid, OMEGA_GRID_UNIFORM_TOL)
    if stored_grid.real.dtype.type is np.float32:
        grid_tolerance += np.spacing(expected_grid.astype(np.float32))
    if stored_max.real.dtype.type is np.float32:
        endpoint_rounding = 0.5 * float(np.spacing(np.float32(omega_max)))
        grid_tolerance += np.linspace(0.0, endpoint_rounding, NUM_OMEGA_POINTS)
    uniform_grid_error = float(np.max(grid_error))
    fail_if(np.any(grid_error > grid_tolerance), "omega_grid is not uniformly spaced from 0 to omega_max",
            uniform_grid_error=uniform_grid_error)

    integrated = np.trapezoid(rsqw, omega_grid, axis=1)
    rel = [abs(o - e) if abs(e) < 1e-12 else abs(o - e) / abs(e) for e, o in zip(submitted_sf, integrated)]
    sum_rule_max_error = float(np.max(rel))
    fail_if(not sum_rule_max_error <= SUM_RULE_REL_TOL, "Tier 3 static sum-rule check failed", sum_rule_max_error=sum_rule_max_error)
    # the spec reports the deviation "over the q with S(q) > 0"; read literally, a roundoff-level S(q = 0) > 0
    # makes q = 0 relative too, so a reported value matching either reading is consistent
    literal = [abs(o - e) / e for e, o in zip(submitted_sf, integrated) if e > 0]
    sum_rule_literal = float(np.max(literal)) if literal else 0.0

    active = np.max(ref["S_q_omega"], axis=1) > 1e-4
    peak_error = 0.0
    for i in np.nonzero(active)[0]:
        ref_peak = float(ref["omega_grid"][int(np.argmax(ref["S_q_omega"][i]))])
        peak_error = max(peak_error, abs(float(omega_grid[int(np.argmax(rsqw[i]))]) - ref_peak))
    fail_if(peak_error > PEAK_POSITION_TOL, "Tier 3 peak positions differ too much from hidden reference",
            peak_position_error=peak_error)

    # the spectrum against the reference continued fraction on the submitted grid
    spectrum_dev, forbidden_max, peaks, ref_spectra = {}, 0.0, {}, {}
    for i in range(NUM_Q_POINTS):
        if ref["a"][i] is None:
            forbidden_max = max(forbidden_max, float(np.max(np.abs(rsqw[i]))))
            continue
        s_ref = reference_spectrum(ref, i, omega_grid)
        ref_spectra[i] = s_ref
        peaks[i] = float(np.max(s_ref))
        spectrum_dev[i] = float(np.max(np.abs(rsqw[i] - s_ref))) / peaks[i]
    worst = max(spectrum_dev, key=spectrum_dev.get)
    fail_if(not spectrum_dev[worst] <= SPECTRUM_TOL, "Tier 3 spectrum differs from the exact continued fraction",
            worst_q=ref["q_points"][worst].tolist(), deviation_over_peak=spectrum_dev[worst], tolerance=SPECTRUM_TOL)
    fail_if(not forbidden_max <= FORBIDDEN_TOL, "Tier 3 symmetry-forbidden q = 0 channel is not zero",
            max_abs=forbidden_max, tolerance=FORBIDDEN_TOL)

    # v1.1's coefficient length contract
    max_steps = max(len(rcoef[index][0]) for index in peaks)
    fail_if(max_steps != EXPECTED_LANCZOS_STEPS, "Tier 3 Lanczos coefficient length does not match the required step count",
            max_lanczos_steps=max_steps)
    violations = []
    for i in range(NUM_Q_POINTS):
        a, b = rcoef[i]
        if ref["a"][i] is None:
            fail_if(np.any(a) or np.any(b), "Tier 3 symmetry-forbidden coefficients must be empty or zero",
                    submitted_q_index=int(order[i]))
            continue
        if len(a) != EXPECTED_LANCZOS_STEPS or len(b) not in (EXPECTED_LANCZOS_STEPS - 1, EXPECTED_LANCZOS_STEPS):
            violations.append({"q_index": i, "a_len": len(a), "b_len": len(b)})
    fail_if(bool(violations), "Tier 3 Lanczos coefficient lengths violate the visible contract", mismatches=violations)

    coeff_dev, small_coupling_failures, min_coupling = {}, {}, math.inf
    small_coupling_channels = []
    matching_chains = {}
    for i in peaks:
        matching_chains[int(order[i])] = []
        a, b = (values.real.astype(np.float64) for values in rcoef[i])
        best, best_min = math.inf, math.inf
        small_coupling_error = None
        for c in couplings(a, b):
            c = np.abs(np.asarray(c, dtype=float))
            smallest = float(np.min(c)) if c.size else math.inf
            for shift in (0.0, e0):
                s = cf_spectrum(a, c, float(submitted_sf[i]) / 3.0, omega_grid + shift + 1j * ETA)
                if not np.all(np.isfinite(s)):
                    continue
                if smallest < SMALL_COUPLING:
                    ref_error = float(np.max(np.abs(s - ref_spectra[i]))) / peaks[i]
                    if ref_error > SMALL_COUPLING_TOL:
                        if small_coupling_error is None or ref_error < small_coupling_error:
                            small_coupling_error = ref_error
                        continue
                dev = float(np.max(np.abs(s - rsqw[i]))) / peaks[i]
                if dev <= COEFF_TOL:
                    matching_chains[int(order[i])].append((a, c, e0 - shift, dev))
                if dev < best:
                    best, best_min = dev, smallest
        coeff_dev[i] = best
        min_coupling = min(min_coupling, best_min)
        if best_min < SMALL_COUPLING:
            small_coupling_channels.append(int(order[i]))
        if small_coupling_error is not None and not math.isfinite(best):
            small_coupling_failures[int(order[i])] = small_coupling_error
    fail_if(bool(small_coupling_failures), "Tier 3 small-coupling chain fails the stricter reference spectrum check",
            deviation_over_peak_by_submitted_q_index=small_coupling_failures,
            coupling_threshold=SMALL_COUPLING, tolerance=SMALL_COUPLING_TOL)
    worst_c = max(coeff_dev, key=coeff_dev.get)
    fail_if(not coeff_dev[worst_c] <= COEFF_TOL, "Tier 3 Lanczos coefficients do not reproduce the submitted spectrum",
            worst_q=ref["q_points"][worst_c].tolist(), deviation_over_peak=coeff_dev[worst_c], tolerance=COEFF_TOL)

    t3 = section(results, results_error, "tier3", TIER3_KEYS)
    tier3_errors = {
        "omega_max_abs_error": abs(jnum(t3["omega_max"], "tier3.omega_max") - omega_max),
        "eta_abs_error": abs(jnum(t3["eta"], "tier3.eta") - eta),
        "sum_rule_max_error_abs_error": min(abs(jnum(t3["sum_rule_max_error"], "sum_rule_max_error") - v)
                                            for v in (sum_rule_max_error, sum_rule_literal)),
    }
    counts = (jnum(t3["num_lanczos_steps"], "num_lanczos_steps") == EXPECTED_LANCZOS_STEPS
              and jnum(t3["num_omega_points"], "num_omega_points") == NUM_OMEGA_POINTS
              and jnum(t3["num_q_points"], "num_q_points") == NUM_Q_POINTS)
    fail_if(not counts or max(tier3_errors.values()) > SUM_RULE_RESULTS_TOL,
            "results.json Tier 3 summary is inconsistent with dynamical_sf.npz",
            counts_match=counts, tolerance=SUM_RULE_RESULTS_TOL, **tier3_errors)
    details = {"coefficient_encoding": encoding, "sum_rule_max_error": sum_rule_max_error, "peak_position_error": peak_error,
            "uniform_grid_error": uniform_grid_error, "small_coupling_submitted_q_indices": small_coupling_channels,
            "spectrum_max_deviation_over_peak": spectrum_dev[worst], "forbidden_channel_max": forbidden_max,
            "coefficients_max_deviation_over_peak": coeff_dev[worst_c], "min_coupling": min_coupling, **tier3_errors}
    return details, (dyn, ref["q_points"][np.argsort(order)], matching_chains)


def momentum_indices(point):
    return np.rint(point * (2 / np.pi)).astype(int) % 4


def momentum_orbit(point):
    indices = momentum_indices(point)
    return sorted(np.minimum(indices, 4 - indices))


def source_vectors(point, ground):
    """Real Fourier modes spanning the equivalent traveling/standing waves at ±q."""
    sites = np.arange(NUM_SITES)
    spins = ((_basis_states()[:, None] >> sites) & 1) - 0.5
    horizontal, vertical = momentum_indices(point)
    angles = (horizontal * (sites % 4) + vertical * (sites // 4)) % 4
    phase = np.array([1, -1j, -1, 1j])[angles]
    modes = []
    for weights in (phase.real, phase.imag):
        if np.any(weights):
            mode = ground * (spins @ weights)
            modes.append(mode / np.linalg.norm(mode))
    return np.stack(modes)


def measure_basis(vectors, sources, operator, steps):
    """Measure the tridiagonal in the delivered basis, allowing row phases and signs."""
    fail_if(vectors.ndim != 2 or vectors.shape[1] != operator.shape[0]
            or not 1 <= len(vectors) <= steps, "invalid basis shape", shape=vectors.shape)
    basis = numeric(vectors, "basis").astype(np.complex128 if np.iscomplexobj(vectors) else np.float64)
    fail_if(not np.all(np.isfinite(basis)), "non-finite Krylov basis")
    conjugate = basis.conj()
    gram_error = float(np.max(np.abs(conjugate @ basis.T - np.eye(len(basis)))))
    fail_if(not gram_error <= BASIS_TOL, "basis is not orthonormal", gram_error=gram_error)
    source_error = float(np.linalg.norm(basis[0] - (sources.conj() @ basis[0]) @ sources))
    fail_if(not source_error <= BASIS_TOL, "basis does not start at the spin-density source",
            source_error=source_error)

    action = (operator @ basis.T).T
    diagonal = np.einsum("ij,ij->i", conjugate, action).real
    adjacent = np.einsum("ij,ij->i", conjugate[1:], action[:-1])
    action -= diagonal[:, None] * basis
    action[:-1] -= adjacent[:, None] * basis[1:]
    action[1:] -= adjacent.conj()[:, None] * basis[:-1]
    last = conjugate @ action[-1] if len(basis) == steps else action[-1]
    residuals = np.linalg.norm(action[:-1], axis=1)
    recurrence_error = float(max(np.max(residuals, initial=0.0), np.linalg.norm(last)))
    fail_if(not recurrence_error <= BASIS_TOL, "invalid three-term recurrence or premature breakdown",
            recurrence_error=recurrence_error)
    return diagonal, np.abs(adjacent), {"steps": len(basis), "source_error": source_error,
            "gram_error": gram_error, "recurrence_error": recurrence_error}


def match_chain(measured, candidates):
    diagonal, adjacent, diagnostics = measured
    count = len(diagonal)
    for saved, off_diagonal, offset, response_error in candidates:
        if (np.any(saved[count:]) or np.any(off_diagonal[count-1:])
                or np.any(off_diagonal[:count-1] == 0)):
            continue
        diagonal_error = float(np.max(np.abs(diagonal - (saved[:count] + offset))))
        adjacent_error = float(np.max(np.abs(adjacent - off_diagonal[:count-1]), initial=0.0))
        if diagonal_error <= BASIS_TOL and adjacent_error <= BASIS_TOL:
            return dict(diagnostics, diagonal_error=diagonal_error, coupling_error=adjacent_error,
                        response_deviation_over_peak=response_error)
    raise Bad("basis does not match the coefficients and padding of any reproducing chain")


def evaluate_method(dyn, points, matching_chains, ground):
    measurements, representatives = {}, {}
    for index in matching_chains:
        key = f"basis_{index}"
        vectors = dyn.get(key)
        if vectors.ndim == 0 and vectors.dtype.kind in "iu":
            representative = int(vectors)
            fail_if(representative not in matching_chains
                    or momentum_orbit(points[index]) != momentum_orbit(points[representative]),
                    f"{key} does not name a symmetry-equivalent active momentum")
        else:
            representative = index
            try:
                measurements[index] = measure_basis(vectors, source_vectors(points[index], ground),
                                                    hamiltonian(), EXPECTED_LANCZOS_STEPS)
            except Bad as exc:
                raise Bad(f"{key}: {exc}") from None
        representatives[index] = representative
    checks = {}
    for index, representative in representatives.items():
        fail_if(representative not in measurements, f"basis_{index} must refer directly to a basis matrix")
        try:
            checks[index] = match_chain(measurements[representative], matching_chains[index])
        except Bad as exc:
            raise Bad(f"basis_{index}: {exc}") from None
        checks[index]["representative"] = representative
    return checks, None


# ------------------------------------------------------------------ total
def clean(value):
    """JSON-safe details: NumPy values to Python, non-finite numbers to strings."""
    if isinstance(value, dict):
        return {str(k): clean(v) for k, v in value.items()}
    if isinstance(value, (list, tuple)):
        return [clean(v) for v in value]
    if isinstance(value, np.ndarray):
        return clean(value.tolist())
    if isinstance(value, np.generic):
        value = value.item()
    if isinstance(value, float) and not math.isfinite(value):
        return str(value)
    if value is None or isinstance(value, (bool, int, float, str)):
        return value
    return str(value)


def run_tier(fn, *args):
    try:
        details, extra = fn(*args)
        return True, "passed", details, extra
    except Bad as exc:
        return False, str(exc), {}, None
    except DATA_ERRORS as exc:
        return False, f"the submitted data could not be evaluated: {type(exc).__name__}: {str(exc)[:200]}", {}, None


def score(output_dir: Path, ref: dict) -> dict:
    results, results_error = load_results(output_dir / "results.json")
    if results is None:
        return clean({
            "reward": FAIL_SCORE, "hard_gate": True, "response_check": 0,
            "tier1_passed": False, "tier2_passed": False, "tier3_passed": False,
            "tier1_reason": f"the submission scores 0: {results_error}"[:2000], "tier2_reason": "not evaluated",
            "tier3_reason": "not evaluated", "details": {},
        })
    t1_ok, t1_reason, t1_details, eigenpair = run_tier(evaluate_tier1, output_dir, ref, results, results_error)
    t2_ok, t2_reason, t2_details, sf = run_tier(evaluate_tier2, output_dir, ref, results, results_error)
    response_ok = False
    if t1_ok and t2_ok:
        e0, ground = eigenpair
        response_ok, t3_reason, t3_details, evidence = run_tier(
            evaluate_tier3, output_dir, ref, results, results_error, sf, e0)
        t3_ok = False
        if response_ok:
            t3_ok, t3_reason, checks, _ = run_tier(evaluate_method, *evidence, ground)
            t3_details["basis_checks"] = checks
    else:
        t3_ok, t3_reason, t3_details = False, "not evaluated: Tier 1 and Tier 2 must both pass", {}
    reward = FULL_SCORE if (t1_ok and t2_ok and t3_ok) else PARTIAL_SCORE if (t1_ok and t2_ok) else FAIL_SCORE
    return clean({
        "reward": reward, "hard_gate": False, "response_check": int(response_ok),
        "tier1_passed": t1_ok, "tier2_passed": t2_ok, "tier3_passed": t3_ok,
        "tier1_reason": t1_reason[:2000], "tier2_reason": t2_reason[:2000], "tier3_reason": t3_reason[:2000],
        "details": {"tier1": t1_details, "tier2": t2_details, "tier3": t3_details},
    })
