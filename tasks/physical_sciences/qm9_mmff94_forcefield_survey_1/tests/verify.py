"""Verifier for physical_sciences/qm9_mmff94_forcefield_survey_1, rebuilt from v1.1 scripts/verify.py.

It runs in a separate verifier on the ten collected output files (ALE never collects a link) and
compares them with assets/reference/: v1.1's reference, which an independent implementation of the
protocol reproduces, with Phase 5's top5_characterization replaced by the rebuild's QM9-geometry
relaxation (solution/solve.py computes every value live). The reward is written with
orbit_verify; v1.1 printed it to stdout for the agent's own Python to pick up.

Reading. Files are read as UTF-8 with or without a byte-order mark. CSV header names are stripped
of surrounding blanks, so `Molecule_ID, SMILES, ...` as the instruction prints it is read as
written. A molecule ID compares as the integer of its digits: 138, "000138", "dsgdb9nsd_000138"
and 138.0 are the same molecule. A number is a finite float; NaN, infinity, an unparsable string
or a value of another type counts as missing. A value of the wrong type, or an exception while
reading the agent's data, fails only the check that reads it, never the verifier.

Hard gate (reward 0, as in v1.1): one of the ten files missing; a CSV that is not UTF-8; no
`Classification` column in a non-empty phase2_classified.csv; a JSON file that does not parse;
phase4_pes_results.json without `rank_1`..`rank_5`, each an object (with or without a `data`
block) whose canonical_isomeric_smiles RDKit parses; phase5_final_report.json without its four
top-level keys.

Reward = 0.10 P1 + 0.25 P2 + 0.25 P3 + 0.30 P4 + 0.10 P5, each phase the share of its checks
that pass (v1.1's weights and check counts).

Phase 1, force_field_failures.csv (4 checks):
  1. row count within 10 of the reference's and at least 99% of the reference's molecule IDs
     present (v1.1: the row count only; a scan of 1% of the archive padded with invented rows
     passed);
  2. every Discrepancy_A is a number >= 1.0;
  3. QM9_Dist_A within 0.005 A of the reference on at least 98% of the IDs both files hold;
  4. Discrepancy_A likewise (v1.1 compared only the ten lowest-ID rows). 98% leaves room for
     another platform's RDKit numerics: the Windows wheel of the same release moves 242 of the
     1,590 discrepancies by more than 1e-9 and 6 by more than 0.005 A (at most 0.255 A).
Phase 2, phase2_classified.csv (23 checks):
  1. genuine_ff_failure count within 5 of the reference's, and the Classification agrees with the
     reference on at least 99% of the IDs both files hold;
  2. sampling_artifact count likewise;
  3. artifact fraction (artifacts / classified rows) within 0.01;
  4-23. for the reference's five rows of highest residual, matched by ID: Global_Min_Dist_A within
     0.01 A, Global_Min_Energy_kcal within 0.1 kcal/mol, Residual_Discrepancy_A within 0.01 A and
     the Classification; k matching molecules pass k of each field's five checks (v1.1).
Phase 3, phase3_scaffold_analysis.json (7 checks):
  1. survey_statistics.genuine_ff_failures within 5; all_genuine_failures holds at least 99% of
     the reference's 1,003 genuine failures (same canonical SMILES, residual_discrepancy within
     0.01 A); and no molecule entry carries its own QM9 ID, which the instruction forbids (v1.1
     checked none of this). A molecule entry is any object with a SMILES field; its own ID is the
     reference's ID for that SMILES (as written or canonical) or for its genuine-failure rank. The
     check fails when such an entry holds that ID as a value anywhere inside it, or is filed under
     it as a key: an integer or integral float, a digit string (zero-padded or not) or a
     dsgdb9nsd_<digits> archive name. Comparing per entry keeps counts (1003, 587, 1590) and other
     molecules' numbers out of it; a key name alone ('exclude_ids_file', 'molecule_id: null') does
     not fail it;
  2. sampling_artifacts within 5;  3. artifact_fraction within 0.01;
  4. most_affected_scaffold equals the reference's as canonical SMILES (or 'acyclic'); a string,
     or an object naming it under scaffold, smiles or scaffold_smiles; and
     scaffold_stats_by_mean_discrepancy files that scaffold (keyed by its SMILES, or a record
     naming it) with the reference's count and its mean within 0.01 A;
  5. the five functional groups of highest mean residual in functional_group_stats, ranked by
     descending mean and then name as the protocol says, equal the reference's five in order;
     functional_group_stats is an object keyed by group name, or a list of records naming the
     group under group, name or functional_group (v1.1 read only the object);
  6. the canonical SMILES of top5_worst_molecules equal the reference's five;
  7. their residual_discrepancy values, sorted, each within 0.01 A.
Phase 4, phase4_pes_results.json and the plots (50 checks, 10 per rank): canonical SMILES; the
  heteroatom pair (either order); qm9_heteroatom_distance 0.001, mmff94_global_min_distance 0.010,
  mmff94_global_min_energy 0.10, quantum_forced_energy 0.10, conformational_snap_distance 0.10,
  snap_energy_drop 0.20 and delta_e 0.15 of the reference (v1.1's tolerances); and
  pes_scan_rank<N>.png is a PNG that decodes, at least 200 x 150 pixels and not one colour
  (v1.1: the file exists, so 1-byte placeholders passed). This is a proxy: an image that is not a
  plot passes it, an accepted residual worth 0.03.
Phase 5, phase5_final_report.json (10 checks):
  1. total_molecules_scanned within 100 of 130831;
  2. phase1_candidates within 10 of the reference's and equal to the number of data rows in the
     delivered force_field_failures.csv, which the protocol now defines it as;
  3. genuine_ff_failures within 5;  4. sampling_artifacts within 5;  5. artifact_fraction 0.01;
  6. most_affected_scaffold equals the reference's, as in Phase 3 check 4 (Phase 5 has no table);
  7. top_functional_groups: the reference's five names in order; a list of names (a longer ranked
     list is compared on its first five), a list of records naming each group, or an object keyed
     by group name in rank order (v1.1 required exactly the list of five bare names, which no
     instruction stated: eight v1.1 runs lost only this check);
  8. top5_characterization.molecules: the failure_mode of each of the five reference molecules,
     matched by molecule_id (by rank when an entry has none), equals the reference's
     (conformer_preference or force_field_distortion; case, blanks and hyphens ignored);
  9. for the same five, qm9_relaxed_heteroatom_distance within 0.05 A and
     qm9_relaxed_energy_above_global_min within 0.15 kcal/mol of the reference, delta_e's
     tolerance, as both are an energy minus the Phase 2 minimum; molecules may also be an object
     keyed by molecule ID. The reference solution, the auditor's implementation and every route
     tried (MMFFOptimizeMolecule or ForceField.Minimize, 200 or 10,000 iterations, eight random
     atom orders, bonds perceived from the XYZ in XYZ order, convergence tightened to 1e-8) agree
     within 2e-5 A and 1e-8 kcal/mol; the QM9 geometry left unminimized is 1.45-2.18 kcal/mol
     off (but within 0.031 A);
  10. top5_pes_summary: five entries that match the reference by rank in the pair and the seven
     Phase 4 numbers, within the Phase 4 tolerances (v1.1).
  Checks 8 and 9 replace v1.1's short/long QM9-distance sets, which were moot: all five reference
  molecules lie above 8 A, so the short set was empty and an absent key passed.
"""

import csv
import json
import math
import re
from pathlib import Path

from orbit_verify import write
from PIL import Image
from rdkit import Chem, RDLogger

RDLogger.DisableLog("rdApp.*")

OUTPUT = Path("/media/user/data/agenthle/physical_sciences/qm9_mmff94_forcefield_survey_1/base/output")
REFERENCE = Path(__file__).resolve().parent / "assets" / "reference"

REQUIRED_OUTPUT_FILES = [
    "force_field_failures.csv",
    "phase2_classified.csv",
    "phase3_scaffold_analysis.json",
    "phase4_pes_results.json",
    "phase5_final_report.json",
    "pes_scan_rank1.png",
    "pes_scan_rank2.png",
    "pes_scan_rank3.png",
    "pes_scan_rank4.png",
    "pes_scan_rank5.png",
]
RANK_KEYS = ["rank_1", "rank_2", "rank_3", "rank_4", "rank_5"]
PHASE5_TOP_KEYS = ["survey_statistics", "scaffold_analysis", "top5_characterization", "top5_pes_summary"]
PHASE_WEIGHTS = {"phase1": 0.10, "phase2": 0.25, "phase3": 0.25, "phase4": 0.30, "phase5": 0.10}
PHASE4_TOLS = {
    "qm9_heteroatom_distance": 0.001,
    "mmff94_global_min_distance": 0.010,
    "mmff94_global_min_energy": 0.10,
    "quantum_forced_energy": 0.10,
    "conformational_snap_distance": 0.10,
    "snap_energy_drop": 0.20,
    "delta_e": 0.15,
}
DIST_TOL = 0.05     # qm9_relaxed_heteroatom_distance, angstrom
ENERGY_TOL = 0.15   # qm9_relaxed_energy_above_global_min, kcal/mol, as delta_e
# What reading agent data can raise; any of these fails the check that reads it.
AGENT_ERRORS = (TypeError, ValueError, AttributeError, KeyError, IndexError, OverflowError, RecursionError)


# ---------------------------------------------------------------- reading
class Unreadable(Exception):
    pass


def load_csv(path: Path) -> list[dict]:
    try:
        with open(path, newline="", encoding="utf-8-sig") as handle:
            reader = csv.DictReader(handle)
            rows = []
            for row in reader:
                rows.append({k.strip(): v for k, v in row.items() if isinstance(k, str)})
            return rows
    except (UnicodeDecodeError, csv.Error, OSError) as exc:
        raise Unreadable(f"{path.name} unparseable: {exc}") from exc


def load_json(path: Path):
    try:
        return json.loads(path.read_text(encoding="utf-8-sig"))
    except (UnicodeDecodeError, ValueError, RecursionError, OSError) as exc:
        raise Unreadable(f"{path.name} unparseable: {exc}") from exc


def num(val):
    """A finite float, or None."""
    if isinstance(val, bool) or val is None:
        return None
    try:
        out = float(val.strip()) if isinstance(val, str) else float(val)
    except AGENT_ERRORS:
        return None
    return out if math.isfinite(out) else None


def mol_id(val):
    """The integer of a QM9 molecule ID: 138, '000138', 'dsgdb9nsd_000138', 138.0."""
    if isinstance(val, bool) or val is None:
        return None
    if isinstance(val, int):
        return val
    if isinstance(val, float):
        return int(val) if math.isfinite(val) and val.is_integer() else None
    if isinstance(val, str):
        m = re.fullmatch(r"\s*(?:dsgdb9nsd_)?0*(\d+)(?:\.0*)?(?:\.xyz)?\s*", val, re.IGNORECASE)
        return int(m.group(1)) if m else None
    return None


def within(a, b, tol) -> bool:
    a, b = num(a), num(b)
    return a is not None and b is not None and abs(a - b) <= tol


def same_label(a, b) -> bool:
    if not isinstance(a, str) or not isinstance(b, str):
        return False
    norm = lambda s: re.sub(r"[\s\-]+", "_", s.strip().lower())  # noqa: E731
    return norm(a) == norm(b)


def canon(smiles):
    if not isinstance(smiles, str):
        return None
    try:
        mol = Chem.MolFromSmiles(smiles)
        return Chem.MolToSmiles(mol) if mol is not None else None
    except Exception:  # RDKit raises its own types on hostile input
        return None


def scaffold_canon(value):
    if isinstance(value, dict):
        value = next((value[k] for k in ("scaffold", "smiles", "scaffold_smiles") if isinstance(value.get(k), str)),
                     None)
    if not isinstance(value, str):
        return None
    s = value.strip()
    if s.lower() == "acyclic":
        return "acyclic"
    return canon(s) or s


def as_dict(value):
    return value if isinstance(value, dict) else {}


def phase4_data(block):
    if not isinstance(block, dict):
        return None
    inner = block.get("data")
    return inner if isinstance(inner, dict) else block


def plain(value, depth=0):
    """A JSON-safe echo of agent data for the report: non-finite numbers become strings."""
    if depth > 6:
        return "..."
    if isinstance(value, float):
        return value if math.isfinite(value) else str(value)
    if isinstance(value, (bool, int, type(None))):
        return value
    if isinstance(value, str):
        return value[:200]
    if isinstance(value, dict):
        return {str(k)[:100]: plain(v, depth + 1) for k, v in list(value.items())[:20]}
    if isinstance(value, (list, tuple)):
        return [plain(v, depth + 1) for v in list(value)[:20]]
    return str(value)[:200]


class Checks:
    """An ordered list of pass/fail results; a check whose code raises on agent data fails."""

    def __init__(self):
        self.results, self.details = [], {}

    def add(self, name, fn):
        try:
            ok, detail = fn()
        except AGENT_ERRORS as exc:
            ok, detail = False, f"unreadable: {type(exc).__name__}: {str(exc)[:200]}"
        self.results.append(bool(ok))
        self.details[name] = plain(detail)
        return bool(ok)

    def frac(self):
        return sum(self.results) / max(1, len(self.results))


def hard_gate(directory: Path):
    for name in REQUIRED_OUTPUT_FILES:
        path = directory / name
        if path.is_symlink() or not path.is_file():
            return f"missing required output file: {name}"
    try:
        load_csv(directory / "force_field_failures.csv")
        p2 = load_csv(directory / "phase2_classified.csv")
        if p2 and "Classification" not in p2[0]:
            return "phase2_classified.csv missing Classification column"
        for name in ("phase3_scaffold_analysis.json", "phase4_pes_results.json", "phase5_final_report.json"):
            load_json(directory / name)
    except Unreadable as exc:
        return str(exc)
    p4 = load_json(directory / "phase4_pes_results.json")
    if not isinstance(p4, dict):
        return "phase4_pes_results.json is not an object"
    for key in RANK_KEYS:
        if key not in p4:
            return f"phase4_pes_results.json missing {key}"
        data = phase4_data(p4.get(key))
        if data is None:
            return f"phase4_pes_results.json {key} has no data block"
        if canon(data.get("canonical_isomeric_smiles")) is None:
            return f"phase4_pes_results.json {key} canonical_isomeric_smiles fails RDKit parse"
    p5 = load_json(directory / "phase5_final_report.json")
    if not isinstance(p5, dict):
        return "phase5_final_report.json is not an object"
    for key in PHASE5_TOP_KEYS:
        if key not in p5:
            return f"phase5_final_report.json missing {key}"
    return None


# ---------------------------------------------------------------- phases
def by_id(rows):
    out = {}
    for row in rows:
        key = mol_id(row.get("Molecule_ID"))
        if key is not None and key not in out:
            out[key] = row
    return out


def share_within(agent_rows, ref_rows, field, tol, need):
    shared = sorted(set(agent_rows) & set(ref_rows))
    good = sum(within(agent_rows[k].get(field), ref_rows[k].get(field), tol) for k in shared)
    return bool(shared) and good >= need * len(shared), {"within": good, "shared": len(shared)}


def score_phase1(agent, ref):
    c = Checks()
    a_ids, r_ids = by_id(agent), by_id(ref)

    def rows():
        overlap = len(set(a_ids) & set(r_ids))
        ok = abs(len(agent) - len(ref)) <= 10 and overlap >= 0.99 * len(r_ids)
        return ok, {"agent_rows": len(agent), "reference_rows": len(ref), "reference_ids_present": overlap}
    c.add("rows_within_10_and_99pct_of_reference_ids", rows)

    def all_geq_1():
        bad = [r.get("Discrepancy_A") for r in agent if (num(r.get("Discrepancy_A")) is None
                                                          or num(r.get("Discrepancy_A")) < 1.0 - 1e-9)]
        return not bad, {"violations": len(bad), "first": bad[:3]}
    c.add("all_discrepancies_geq_1.0", all_geq_1)
    c.add("qm9_dist_within_0.005_on_98pct", lambda: share_within(a_ids, r_ids, "QM9_Dist_A", 0.005, 0.98))
    c.add("discrepancy_within_0.005_on_98pct", lambda: share_within(a_ids, r_ids, "Discrepancy_A", 0.005, 0.98))
    return c


def classes(rows):
    gen = sum(same_label(r.get("Classification"), "genuine_ff_failure") for r in rows)
    art = sum(same_label(r.get("Classification"), "sampling_artifact") for r in rows)
    return gen, art


def score_phase2(agent, ref):
    c = Checks()
    a_ids, r_ids = by_id(agent), by_id(ref)
    a_gen, a_art = classes(agent)
    r_gen, r_art = classes(ref)
    shared = sorted(set(a_ids) & set(r_ids))
    agree = sum(same_label(a_ids[k].get("Classification"), r_ids[k].get("Classification")) for k in shared)
    agreement_ok = bool(shared) and agree >= 0.99 * len(shared)
    agreement = {"agree": agree, "shared": len(shared)}
    c.add("genuine_count_within_5_and_99pct_agreement",
          lambda: (abs(a_gen - r_gen) <= 5 and agreement_ok, {"agent": a_gen, "ref": r_gen, **agreement}))
    c.add("artifact_count_within_5_and_99pct_agreement",
          lambda: (abs(a_art - r_art) <= 5 and agreement_ok, {"agent": a_art, "ref": r_art, **agreement}))
    r_frac = r_art / (r_gen + r_art)
    a_frac = a_art / (a_gen + a_art) if (a_gen + a_art) else 0.0
    c.add("artifact_fraction_within_0.01", lambda: (abs(a_frac - r_frac) <= 0.01, {"agent": a_frac, "ref": r_frac}))

    ref_top5 = sorted((r for r in ref if num(r.get("Residual_Discrepancy_A")) is not None),
                      key=lambda r: -num(r["Residual_Discrepancy_A"]))[:5]
    fields = [("Global_Min_Dist_A", 0.010), ("Global_Min_Energy_kcal", 0.10), ("Residual_Discrepancy_A", 0.010)]
    counts = {f: 0 for f, _ in fields}
    counts["Classification"] = 0
    for ref_row in ref_top5:
        row = a_ids.get(mol_id(ref_row["Molecule_ID"]))
        if row is None:
            continue
        for f, tol in fields:
            counts[f] += within(row.get(f), ref_row.get(f), tol)
        counts["Classification"] += same_label(row.get("Classification"), ref_row.get("Classification"))
    for f in [f for f, _ in fields] + ["Classification"]:
        for k in range(5):
            c.add(f"top5_{f}_{k + 1}", lambda f=f, k=k: (k < counts[f], {"matches": counts[f]}))
    return c


ARCHIVE_NAME = re.compile(r"dsgdb9nsd_0*(\d+)", re.IGNORECASE)
DIGITS = re.compile(r"\s*0*(\d+)\s*")


def id_forms(value):
    """The QM9 molecule IDs a JSON scalar spells: an integer (or integral float), a digit string
    (zero-padded or not), or a dsgdb9nsd_<digits> archive name anywhere in a string."""
    if isinstance(value, bool) or value is None:
        return set()
    if isinstance(value, int):
        return {value}
    if isinstance(value, float):
        return {int(value)} if math.isfinite(value) and value.is_integer() else set()
    if isinstance(value, str):
        out = {int(m) for m in ARCHIVE_NAME.findall(value)}
        m = DIGITS.fullmatch(value)
        if m:
            out.add(int(m.group(1)))
        return out
    return set()


def scalar_values(obj, depth=0):
    """Every scalar inside obj, dict keys included."""
    if depth > 50:
        return
    if isinstance(obj, dict):
        for k, v in obj.items():
            yield k
            yield from scalar_values(v, depth + 1)
    elif isinstance(obj, list):
        for v in obj:
            yield from scalar_values(v, depth + 1)
    else:
        yield obj


class MoleculeIndex:
    """The reference's QM9 IDs by SMILES (as written and canonical) and by genuine-failure rank."""

    def __init__(self, ref_p2_rows):
        self.by_smiles, self.by_rank = {}, {}
        for row in ref_p2_rows:
            mid, smi = int(row["Molecule_ID"]), row["SMILES"]
            for key in {smi, canon(smi)} - {None}:
                self.by_smiles.setdefault(key, set()).add(mid)
        genuine = sorted((r for r in ref_p2_rows if r["Classification"] == "genuine_ff_failure"),
                         key=lambda r: (-float(r["Residual_Discrepancy_A"]), int(r["Molecule_ID"])))
        self.by_rank = {k: int(r["Molecule_ID"]) for k, r in enumerate(genuine, 1)}

    def own_ids(self, entry):
        ids = set()
        for key, value in entry.items():
            if isinstance(key, str) and "smiles" in key.lower() and isinstance(value, str):
                ids |= self.by_smiles.get(value, set()) | self.by_smiles.get(canon(value), set())
        rank = mol_id(entry.get("rank"))
        if rank in self.by_rank:
            ids.add(self.by_rank[rank])
        return ids


def is_molecule_entry(obj):
    return isinstance(obj, dict) and any(isinstance(k, str) and "smiles" in k.lower() for k in obj)


def entries_with_own_ids(obj, index, depth=0):
    """Molecule entries (objects with a SMILES field) that carry their own molecule's QM9 ID as a
    value inside them, or as the key they are filed under: [(rank or SMILES, ID)]."""
    found = []
    if depth > 50 or not isinstance(obj, (dict, list)):
        return found
    children = obj.items() if isinstance(obj, dict) else ((None, v) for v in obj)
    for key, child in children:
        if is_molecule_entry(child):
            spelled = set().union(id_forms(key), *(id_forms(x) for x in scalar_values(child)))
            hits = index.own_ids(child) & spelled
            if hits:
                found.append((plain(child.get("rank", child.get("smiles"))), min(hits)))
        found += entries_with_own_ids(child, index, depth + 1)
    return found


def entry_list(value):
    if isinstance(value, dict):
        value = list(value.values())
    return [e for e in value if isinstance(e, dict)] if isinstance(value, list) else []


def genuine_list_coverage(agent_entries, ref_entries):
    """How many reference genuine failures the agent's all_genuine_failures holds: same canonical
    SMILES and residual_discrepancy within 0.01 A, each agent entry used once."""
    pool = {}
    for e in agent_entries:
        smi, res = canon(e.get("smiles")), num(e.get("residual_discrepancy"))
        if smi is not None and res is not None:
            pool.setdefault(smi, []).append(res)
    matched = 0
    for e in ref_entries:
        options = pool.get(canon(e["smiles"]), [])
        hit = next((i for i, res in enumerate(options) if abs(res - e["residual_discrepancy"]) <= 0.010), None)
        if hit is not None:
            options.pop(hit)
            matched += 1
    return matched


def scaffold_record(table, scaffold):
    """The statistics filed for one scaffold in scaffold_stats_by_mean_discrepancy: an object keyed
    by scaffold SMILES, or a list of records naming it under scaffold, smiles, scaffold_smiles or name."""
    if isinstance(table, dict):
        for key, body in table.items():
            if isinstance(body, dict) and scaffold_canon(key) == scaffold:
                return body
    elif isinstance(table, list):
        for body in table:
            if isinstance(body, dict) and scaffold_canon(next(
                    (body[k] for k in ("scaffold", "smiles", "scaffold_smiles", "name") if isinstance(body.get(k), str)),
                    None)) == scaffold:
                return body
    return None


def group_records(stats):
    """[(name, mean)] from an object keyed by group name or a list of records naming the group."""
    out = []
    if isinstance(stats, dict):
        for name, body in stats.items():
            if isinstance(body, dict):
                out.append((str(name), num(body.get("mean_discrepancy"))))
    elif isinstance(stats, list):
        for body in stats:
            if isinstance(body, dict):
                name = next((body[k] for k in ("group", "name", "functional_group") if isinstance(body.get(k), str)),
                            None)
                if name is not None:
                    out.append((name, num(body.get("mean_discrepancy"))))
    return out


def top_groups_from_stats(stats):
    ranked = sorted(((m, n) for n, m in group_records(stats) if m is not None), key=lambda p: (-p[0], p[1]))
    return [n for _, n in ranked[:5]]


def count_close(agent_stats, ref_stats, key, tol):
    a, r = num(agent_stats.get(key)), num(ref_stats.get(key))
    return a is not None and abs(a - r) <= tol, {"agent": agent_stats.get(key), "ref": ref_stats.get(key)}


def score_phase3(agent, ref, index):
    c = Checks()
    a_stats, r_stats = as_dict(as_dict(agent).get("survey_statistics")), ref["survey_statistics"]

    def genuine():
        ok, detail = count_close(a_stats, r_stats, "genuine_ff_failures", 5)
        ids = entries_with_own_ids(agent, index)
        r_all = ref["all_genuine_failures"]
        held = genuine_list_coverage(entry_list(as_dict(agent).get("all_genuine_failures")), r_all)
        listed = held >= 0.99 * len(r_all)
        return ok and listed and not ids, {**detail, "entries_with_own_qm9_id": ids[:5],
                                           "reference_genuine_failures_listed": f"{held}/{len(r_all)}"}
    c.add("genuine_ff_failures_within_5_listed_and_no_molecule_ids", genuine)
    c.add("sampling_artifacts_within_5", lambda: count_close(a_stats, r_stats, "sampling_artifacts", 5))
    c.add("artifact_fraction_within_0.01", lambda: count_close(a_stats, r_stats, "artifact_fraction", 0.01))
    a_scaff, r_scaff = as_dict(as_dict(agent).get("scaffold_analysis")), ref["scaffold_analysis"]

    def scaffold():
        a, r = scaffold_canon(a_scaff.get("most_affected_scaffold")), scaffold_canon(r_scaff["most_affected_scaffold"])
        r_rec = r_scaff["scaffold_stats_by_mean_discrepancy"][r_scaff["most_affected_scaffold"]]
        a_rec = scaffold_record(a_scaff.get("scaffold_stats_by_mean_discrepancy"), r) or {}
        tabled = num(a_rec.get("count")) == r_rec["count"] and within(
            a_rec.get("mean_discrepancy"), r_rec["mean_discrepancy"], 0.010)
        return a is not None and a == r and tabled, {"agent": a_scaff.get("most_affected_scaffold"), "ref": r,
                                                     "table_entry": a_rec}
    c.add("most_affected_scaffold_match_and_tabled", scaffold)

    def groups():
        a, r = top_groups_from_stats(a_scaff.get("functional_group_stats")), top_groups_from_stats(
            r_scaff["functional_group_stats"])
        return len(r) == 5 and a == r, {"agent": a, "ref": r}
    c.add("top5_functional_groups_ordered_match", groups)

    a_top = entry_list(as_dict(agent).get("top5_worst_molecules"))
    r_top = ref["top5_worst_molecules"]

    def smiles():
        a = {canon(e.get("smiles")) for e in a_top} - {None}
        r = {canon(e["smiles"]) for e in r_top}
        return a == r, {"agent": sorted(a), "ref": sorted(r)}
    c.add("top5_smiles_set_match", smiles)

    def residuals():
        a = sorted((v for v in (num(e.get("residual_discrepancy")) for e in a_top) if v is not None), reverse=True)
        r = sorted((num(e["residual_discrepancy"]) for e in r_top), reverse=True)
        ok = len(a) >= len(r) and all(abs(x - y) <= 0.010 for x, y in zip(a, r))
        return ok, {"agent": a[:5], "ref": r}
    c.add("top5_residual_discrepancy_within_0.01", residuals)
    return c


def png_ok(path: Path):
    if path.is_symlink() or not path.is_file():
        return False, "missing"
    try:
        with Image.open(path) as im:
            fmt = im.format
            im.verify()
        with Image.open(path) as im:
            im.load()
            size = im.size
            extrema = im.convert("RGB").getextrema()
    except Exception as exc:  # Pillow raises many types (and DecompressionBombError) on bad files
        return False, f"not a decodable image: {type(exc).__name__}"
    if fmt != "PNG":
        return False, f"format {fmt}"
    if size[0] < 200 or size[1] < 150:
        return False, f"{size[0]}x{size[1]} pixels"
    if all(lo == hi for lo, hi in extrema):
        return False, "one colour"
    return True, f"{size[0]}x{size[1]}"


def score_phase4(agent, ref, directory: Path):
    c = Checks()
    for rank in RANK_KEYS:
        a = phase4_data(as_dict(agent).get(rank)) or {}
        r = phase4_data(ref[rank])
        c.add(f"{rank}_smiles", lambda a=a, r=r: (
            canon(a.get("canonical_isomeric_smiles")) is not None
            and canon(a.get("canonical_isomeric_smiles")) == canon(r["canonical_isomeric_smiles"]),
            {"agent": a.get("canonical_isomeric_smiles"), "ref": r["canonical_isomeric_smiles"]}))
        c.add(f"{rank}_heteroatom_pair", lambda a=a, r=r: (same_pair(a.get("heteroatom_pair"), r["heteroatom_pair"]),
                                                           {"agent": a.get("heteroatom_pair")}))
        for field, tol in PHASE4_TOLS.items():
            c.add(f"{rank}_{field}", lambda a=a, r=r, field=field, tol=tol: (
                within(a.get(field), r[field], tol), {"agent": a.get(field), "ref": r[field]}))
        n = rank.split("_", 1)[1]
        c.add(f"{rank}_png", lambda n=n: png_ok(directory / f"pes_scan_rank{n}.png"))
    return c


def same_pair(a, b) -> bool:
    if not isinstance(a, str):
        return False
    a, b = a.strip(), b.strip()
    return a == b or sorted(a.split("-")) == sorted(b.split("-"))


def group_names(value):
    """Phase 5 top_functional_groups as names in rank order."""
    if isinstance(value, dict):
        return [str(k) for k in value]
    if isinstance(value, list):
        out = []
        for e in value:
            if isinstance(e, str):
                out.append(e)
            elif isinstance(e, dict):
                name = next((e[k] for k in ("group", "name", "functional_group") if isinstance(e.get(k), str)), None)
                out.append(name)
            else:
                out.append(None)
        return out
    return []


def characterization_entries(value):
    """{molecule id or ('rank', n): entry} from top5_characterization.molecules."""
    molecules = as_dict(value).get("molecules")
    out = {}
    if isinstance(molecules, dict):
        for key, entry in molecules.items():
            if isinstance(entry, dict):
                key_id = mol_id(entry.get("molecule_id"))
                out.setdefault(key_id if key_id is not None else mol_id(key), entry)
    elif isinstance(molecules, list):
        for entry in molecules:
            if not isinstance(entry, dict):
                continue
            key_id = mol_id(entry.get("molecule_id"))
            if key_id is not None:
                out.setdefault(key_id, entry)
            elif mol_id(entry.get("rank")) is not None:
                out.setdefault(("rank", mol_id(entry.get("rank"))), entry)
    return out


def score_phase5(agent, ref, n_phase1_rows):
    c = Checks()
    agent = as_dict(agent)
    a_stats, r_stats = as_dict(agent.get("survey_statistics")), ref["survey_statistics"]
    c.add("total_molecules_scanned_within_100", lambda: count_close(a_stats, r_stats, "total_molecules_scanned", 100))

    def candidates():
        ok, detail = count_close(a_stats, r_stats, "phase1_candidates", 10)
        agrees = num(a_stats.get("phase1_candidates")) == n_phase1_rows
        return ok and agrees, {**detail, "force_field_failures_rows": n_phase1_rows}
    c.add("phase1_candidates_within_10_and_equal_to_csv_rows", candidates)
    c.add("genuine_ff_failures_within_5", lambda: count_close(a_stats, r_stats, "genuine_ff_failures", 5))
    c.add("sampling_artifacts_within_5", lambda: count_close(a_stats, r_stats, "sampling_artifacts", 5))
    c.add("artifact_fraction_within_0.01", lambda: count_close(a_stats, r_stats, "artifact_fraction", 0.01))
    a_scaff, r_scaff = as_dict(agent.get("scaffold_analysis")), ref["scaffold_analysis"]

    def scaffold():
        a, r = scaffold_canon(a_scaff.get("most_affected_scaffold")), scaffold_canon(r_scaff["most_affected_scaffold"])
        return a is not None and a == r, {"agent": a_scaff.get("most_affected_scaffold"), "ref": r}
    c.add("most_affected_scaffold_match", scaffold)

    def groups():
        a = group_names(a_scaff.get("top_functional_groups"))
        return a[:5] == r_scaff["top_functional_groups"], {"agent": a[:11], "ref": r_scaff["top_functional_groups"]}
    c.add("top_functional_groups_match", groups)

    a_char = characterization_entries(agent.get("top5_characterization"))
    r_char = ref["top5_characterization"]["molecules"]

    def entry_for(r):
        return a_char.get(int(r["molecule_id"])) or a_char.get(("rank", int(r["rank"])))

    def modes():
        found = [(r["molecule_id"], (entry_for(r) or {}).get("failure_mode"), r["failure_mode"]) for r in r_char]
        return all(same_label(a, b) for _, a, b in found), {str(i): a for i, a, _ in found}
    c.add("top5_failure_modes_match", modes)

    def relaxed():
        out, ok = {}, True
        for r in r_char:
            a = entry_for(r) or {}
            d_ok = within(a.get("qm9_relaxed_heteroatom_distance"), r["qm9_relaxed_heteroatom_distance"], DIST_TOL)
            e_ok = within(a.get("qm9_relaxed_energy_above_global_min"), r["qm9_relaxed_energy_above_global_min"],
                          ENERGY_TOL)
            ok = ok and d_ok and e_ok
            out[str(r["molecule_id"])] = {"distance": a.get("qm9_relaxed_heteroatom_distance"), "distance_ok": d_ok,
                                          "energy_above": a.get("qm9_relaxed_energy_above_global_min"),
                                          "energy_ok": e_ok}
        return ok, out
    c.add("top5_qm9_relaxation_within_tolerance", relaxed)

    def pes_summary():
        a_sum, r_sum = agent.get("top5_pes_summary"), ref["top5_pes_summary"]
        if not isinstance(a_sum, list) or len(a_sum) != len(r_sum):
            return False, "not a list of five entries"
        r_by_rank = {int(e["rank"]): e for e in r_sum}
        for entry in a_sum:
            if not isinstance(entry, dict):
                return False, "entry not an object"
            r = r_by_rank.get(mol_id(entry.get("rank")))
            if r is None:
                return False, f"no reference rank {plain(entry.get('rank'))}"
            if not same_pair(entry.get("heteroatom_pair"), r["heteroatom_pair"]):
                return False, f"rank {r['rank']} heteroatom_pair"
            for field, tol in PHASE4_TOLS.items():
                if not within(entry.get(field), r[field], tol):
                    return False, f"rank {r['rank']} {field}"
        return True, "all within Phase 4 tolerances"
    c.add("top5_pes_summary_numeric_match", pes_summary)
    return c


def check_reference(ref_dir: Path):
    gate = hard_gate(ref_dir)
    if gate is not None:
        raise RuntimeError(f"invalid reference: {gate}")
    p4 = load_json(ref_dir / "phase4_pes_results.json")
    for rank in RANK_KEYS:
        d = phase4_data(p4[rank])
        if abs(d["delta_e"] - (d["quantum_forced_energy"] - d["mmff94_global_min_energy"])) > 0.003:
            raise RuntimeError(f"invalid reference: inconsistent delta_e in {rank}")
    p5 = load_json(ref_dir / "phase5_final_report.json")
    if sorted(int(m["rank"]) for m in p5["top5_characterization"]["molecules"]) != [1, 2, 3, 4, 5]:
        raise RuntimeError("invalid reference: top5_characterization")


def score(agent_dir: Path, ref_dir: Path) -> dict:
    check_reference(ref_dir)
    gate = hard_gate(agent_dir)
    if gate is not None:
        return {"reward": 0.0, "hard_gate": gate}
    agent_p1 = load_csv(agent_dir / "force_field_failures.csv")
    agent_p2 = load_csv(agent_dir / "phase2_classified.csv")
    agent_p3 = load_json(agent_dir / "phase3_scaffold_analysis.json")
    agent_p4 = load_json(agent_dir / "phase4_pes_results.json")
    agent_p5 = load_json(agent_dir / "phase5_final_report.json")
    ref_p2 = load_csv(ref_dir / "phase2_classified.csv")
    phases = {
        "phase1": score_phase1(agent_p1, load_csv(ref_dir / "force_field_failures.csv")),
        "phase2": score_phase2(agent_p2, ref_p2),
        "phase3": score_phase3(agent_p3, load_json(ref_dir / "phase3_scaffold_analysis.json"), MoleculeIndex(ref_p2)),
        "phase4": score_phase4(agent_p4, load_json(ref_dir / "phase4_pes_results.json"), agent_dir),
        "phase5": score_phase5(agent_p5, load_json(ref_dir / "phase5_final_report.json"), len(agent_p1)),
    }
    weighted = sum(PHASE_WEIGHTS[name] * c.frac() for name, c in phases.items())
    return {
        "reward": max(0.0, min(1.0, weighted)),
        "hard_gate": None,
        **{name: c.frac() for name, c in phases.items()},
        "checks_passed": {name: f"{sum(c.results)}/{len(c.results)}" for name, c in phases.items()},
        "details": {name: c.details for name, c in phases.items()},
    }


if __name__ == "__main__":
    write(score(OUTPUT, REFERENCE))
