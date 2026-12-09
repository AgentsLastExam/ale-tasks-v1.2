"""Scorer for the TCGA-BRCA differential expression deliverables: binary, every gate must pass.

Reference data, all from this verifier's assets/ (never the agent's input/):
  input/expression_matrix.tsv.gz, input/clinical_matrix.tsv: copies of the staged inputs. The
      matched groups (1,097 Primary Tumor, 114 Solid Tissue Normal), the 20,318 genes that pass
      the >80%-zeros filter, and the 68 of those that are constant in every matched sample are
      derived from them here.
  gold/deg_results_all.csv, gold/deg_results_significant.csv: v1.1's reference tables (Welch t
      and BH with scipy 1.15.3), equal to an independent re-derivation on every filtered gene
      that is not constant (log2FC to 1e-13, t and p to 1e-11); 4,231 significant genes.
  truth_breast_degs.csv: the 50-gene benchmark panel (25 up, 25 down).

Gates, their tolerances and why:
  files      the seven deliverables are regular files of at most 200 MB. A missing file, a link,
             a FIFO or another special file fails (ALE's artifact copy also skips links).
  plots      v1.1's PNG check, unchanged: signature, chunk CRCs, IHDR at least 400x300, at least
             1,000 bytes of IDAT, IEND last, file over 10 KB. Then, once every other gate has
             passed, the run's LLM Judge looks at both images (plot_judge.py: three calls, a plot
             fails when two find it clearly not the requested chart; style is free).
  all table  UTF-8 CSV (a byte-order mark is fine) with the seven columns, under v1.1's aliases;
             genes match case-insensitively, a repeated gene counts once (its first row).
             - coverage: at least 99% of the 20,318 filtered genes have a row (leaving out the 68
               constant genes keeps 99.67%).
             - Over the 20,250 filtered genes that are not constant, at least 99% each have
               log2FC within 0.01 of gold; |t| within 0.01 + 1e-3*|t| of gold's |t| (either sign
               convention); and p within 0.01 in log10 of gold, or at most 1e-15 (0 included) where
               gold's p is below 1e-15, as 2*(1 - cdf) gives. Each value may also lie within half a
               unit of its own last written digit of gold (so '%.3g' and '%.6f' pass); a p written
               as a bare integer ("0", "1") counts as exact. A constant gene's test is
               undefined (gold holds floating-point residue for it, which varies by scipy version),
               so its row may be missing, empty, p = 1 or residue, and its values are never compared.
             - padj is the Benjamini-Hochberg adjustment of the table's own p-values: for at least
               99% of the non-constant genes with a finite p, padj lies within 2% of BH over one of
               the families an agent may have used: the table's finite p-values; those of its
               filtered genes; those of its non-constant filtered genes (residue left out of the
               family); or the table's finite p-values plus its constant genes that have no p there,
               each anywhere in [0, 1] (residue dropped or blanked after BH). The bounds are widened
               by the printed precision: BH of the p-values moved down and up by half a unit in their
               last written digit (each adjusted value is monotone in every p) and half a unit of
               padj's own last digit, so fixed-decimal tables such as '%.6f' pass; bare integers
               ("0", "1") are taken as exact and widen nothing. padj is never
               compared with gold: gold's family holds scipy 1.15.3's residue for 57 constant genes,
               and its top genes' padj differ by up to 61% from BH without it.
  sig table  the same seven columns. Its genes equal the agent's own all-table genes with
             |log2FC| > 1 and padj < 0.05, ignoring genes within rounding of a threshold
             (| |log2FC| - 1 | <= 0.005 or |padj - 0.05| <= 0.0005 in either table) and allowing
             differences on 0.5% of that set; and its Jaccard index with gold's 4,231 genes is at
             least 0.99.
  benchmark  rows precision, recall, f1 and columns up, down, overall, recomputed from the agent's
             significant genes (direction = sign of their log2FC) and the panel. Recall must match
             (correct / 25 per direction, correct / 50 overall). Precision may be over the panel
             genes found (correct / found) or over all the list's calls in that direction
             (correct / calls), overall as a pooled or a mean value, and F1 must agree with the
             precision used. Every value within 0.005, so two-decimal rounding passes.
  summary    both matched counts derived from the inputs (1097 and 114) appear as numbers in
             sample_summary.txt; thousands separators are allowed (1,097). No line heuristic.
  manifest   a JSON object: tumor_samples == 1097 and normal_samples == 114 (an integer, an
             integral float or a numeric string); total_genes_tested equals the all table's row
             count, its count of finite p-values, the filtered gene count or the count of those
             not constant; significant_degs is a number; tool_name is set; dataset names TCGA and
             BRCA; comparison names the tumo(u)r and normal groups; fc_threshold and padj_threshold
             are present. v1.1's hidden ranges are gone.
An agent file that cannot be read or parsed fails its gate (score 0); an unusable reference or a
failed Judge call raises (a verifier error, never a score).
"""

from __future__ import annotations

import csv
import io
import json
import math
import os
import re
import stat
import struct
import tempfile
import zlib
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

import numpy as np
import pandas as pd

import plot_judge

REQUIRED_FILES = [
    "sample_summary.txt",
    "pca_plot.png",
    "deg_results_all.csv",
    "deg_results_significant.csv",
    "volcano_plot.png",
    "benchmark_summary.csv",
    "run_manifest.json",
]
RESULT_COLUMNS = ["gene", "mean_tumor", "mean_normal", "log2FC", "t_statistic", "pvalue", "padj"]
MAX_FILE_BYTES = 200 * 1024 * 1024
MIN_IMAGE_BYTES = 10_000
PNG_SIGNATURE = b"\x89PNG\r\n\x1a\n"

MIN_COVERAGE = 0.99         # share of the filtered genes with a row
MIN_MATCH = 0.99            # share of the non-constant genes matching gold / BH
FC_TOL = 0.01               # log2FC, absolute
T_ABS, T_REL = 0.01, 1e-3   # t: |dt| <= T_ABS + T_REL * |t_gold|
P_LOG10_TOL = 0.01          # p: |dlog10 p| <= 0.01 (2.3%)
P_FLOOR = 1e-300
P_TINY = 1e-15              # reference p below this: any p <= 1e-15 (0 included) matches
BH_REL_TOL = 0.02           # padj vs BH of the table's own p
FC_BAND, PADJ_BAND = 0.005, 0.0005   # rounding band around |log2FC| = 1 and padj = 0.05
SIG_SLACK = 0.005           # share of the significant set allowed to differ outside the band
MIN_JACCARD = 0.99
BENCH_TOL = 0.005


@dataclass
class ScoreReport:
    score: float = 0.0
    passed: bool = False
    failures: list[str] = field(default_factory=list)
    metrics: dict[str, Any] = field(default_factory=dict)

    def fail(self, message: str) -> None:
        self.failures.append(message)

    def finish(self) -> "ScoreReport":
        self.passed = not self.failures
        self.score = 1.0 if self.passed else 0.0
        return self


# ---------------------------------------------------------------- reference


@dataclass
class Reference:
    n_tumor: int
    n_normal: int
    filtered: set[str]
    constant: set[str]
    regular: list[str]
    gold_fc: dict[str, float]
    gold_t: dict[str, float]
    gold_p: dict[str, float]
    gold_sig: set[str]
    truth: dict[str, set[str]]


def load_reference(assets: Path) -> Reference:
    expr = pd.read_csv(assets / "input" / "expression_matrix.tsv.gz", sep="\t", index_col=0,
                       keep_default_na=False, na_values=[])
    expr.index = expr.index.astype(str)
    values = expr.to_numpy(dtype=float)
    clin = pd.read_csv(assets / "input" / "clinical_matrix.tsv", sep="\t", dtype=str,
                       keep_default_na=False, low_memory=False)
    kind = dict(zip(clin["sampleID"], clin["sample_type"]))
    cols = list(expr.columns)
    tumor = [i for i, c in enumerate(cols) if kind.get(c) == "Primary Tumor"]
    normal = [i for i, c in enumerate(cols) if kind.get(c) == "Solid Tissue Normal"]
    matched = values[:, tumor + normal]
    keep = (matched == 0).mean(axis=1) <= 0.8
    const = matched.max(axis=1) == matched.min(axis=1)
    genes = [g.strip().upper() for g in expr.index]
    if len(set(genes)) != len(genes):
        raise RuntimeError("expression matrix genes collide case-insensitively")
    filtered = {g for g, k in zip(genes, keep) if k}
    constant = {g for g, k, c in zip(genes, keep, const) if k and c}
    regular = [g for g, k, c in zip(genes, keep, const) if k and not c]

    gold = pd.read_csv(assets / "gold" / "deg_results_all.csv", keep_default_na=False)
    gold_genes = [str(g).strip().upper() for g in gold["gene"]]
    num = {c: pd.to_numeric(gold[c].replace("", np.nan)).to_numpy(float)
           for c in ["log2FC", "t_statistic", "pvalue", "padj"]}
    gold_fc = dict(zip(gold_genes, num["log2FC"]))
    gold_t = dict(zip(gold_genes, num["t_statistic"]))
    gold_p = dict(zip(gold_genes, num["pvalue"]))
    gold_sig_table = pd.read_csv(assets / "gold" / "deg_results_significant.csv", keep_default_na=False)
    gold_sig = {str(g).strip().upper() for g in gold_sig_table["gene"]}
    by_threshold = {g for g, fc, q in zip(gold_genes, num["log2FC"], num["padj"]) if abs(fc) > 1 and q < 0.05}

    truth_table = pd.read_csv(assets / "truth_breast_degs.csv", keep_default_na=False)
    truth = {d: {str(g).strip().upper() for g, e in zip(truth_table["gene"], truth_table["expected_direction"])
                 if str(e).strip().lower() == d} for d in ("up", "down")}

    checks = {
        "groups": (len(tumor), len(normal)) == (1097, 114),
        "filtered": len(filtered) == 20318 and set(gold_genes) == filtered,
        "constant": len(constant) == 68,
        "gold regular finite": all(math.isfinite(gold_t[g]) and math.isfinite(gold_p[g]) for g in regular),
        "gold significant": gold_sig == by_threshold and len(gold_sig) == 4231,
        "panel": len(truth["up"]) == 25 and len(truth["down"]) == 25,
    }
    bad = [name for name, ok in checks.items() if not ok]
    if bad:
        raise RuntimeError(f"unusable reference: {bad}")
    return Reference(len(tumor), len(normal), filtered, constant, regular, gold_fc, gold_t, gold_p,
                     gold_sig, truth)


# ---------------------------------------------------------------- agent files


def read_regular_file(path: Path) -> bytes:
    """The bytes of a regular file; links, FIFOs and other special files are refused unopened."""
    for parent in [path.parent, *path.parent.parents]:
        if parent.is_symlink():
            raise ValueError(f"{parent} is a link")
    info = os.lstat(path)
    if not stat.S_ISREG(info.st_mode):
        raise ValueError("not a regular file")
    if info.st_size > MAX_FILE_BYTES:
        raise ValueError(f"larger than {MAX_FILE_BYTES} bytes")
    fd = os.open(path, os.O_RDONLY | os.O_NOFOLLOW | getattr(os, "O_NONBLOCK", 0))
    with os.fdopen(fd, "rb") as handle:
        return handle.read(MAX_FILE_BYTES + 1)


def _decode(payload: bytes, filename: str) -> str:
    try:
        return payload.decode("utf-8-sig")
    except UnicodeDecodeError as exc:
        raise ValueError(f"{filename} is not valid UTF-8 text") from exc


def _norm_col(name: str) -> str:
    return re.sub(r"[^a-z0-9]", "", str(name).lower())


ALIASES = {
    "gene": ["gene", "genesymbol", "symbol"],
    "mean_tumor": ["meantumor", "tumormean", "meanprimarytumor"],
    "mean_normal": ["meannormal", "normalmean", "meansolidtissuenormal"],
    "log2FC": ["log2fc", "logfc", "log2foldchange"],
    "t_statistic": ["tstatistic", "tstat", "statistic"],
    "pvalue": ["pvalue", "pval", "p"],
    "padj": ["padj", "adjustedpvalue", "fdr", "bh"],
}


def _column_map(fieldnames: list[str]) -> dict[str, str]:
    normalized = {}
    for name in fieldnames:
        normalized.setdefault(_norm_col(name), name)
    mapping: dict[str, str] = {}
    for canonical, options in ALIASES.items():
        for option in options:
            if option in normalized:
                mapping[canonical] = normalized[option]
                break
    return mapping


def _float(value: Any) -> float | None:
    if value is None or isinstance(value, bool):
        return None
    stripped = str(value).strip()
    if stripped.lower() in {"", "na", "nan", "none", "null", "inf", "-inf"}:
        return None
    try:
        parsed = float(stripped)
    except (ValueError, OverflowError):
        return None
    return parsed if math.isfinite(parsed) else None


DECIMAL = re.compile(r"[+-]?\d*(?:\.(\d*))?(?:[eE]([+-]?\d{1,4}))?")


def half_unit(value: Any, integers_exact: bool = False) -> float:
    """Half a unit in the last printed digit of a number as written (0.000003 -> 5e-7, 1.23e-05 ->
    5e-8, 123 -> 0.5): how far the written value may lie from the value it was rounded from. With
    integers_exact (p and padj), a bare integer ("0", "1") has no precision of its own and is exact."""
    text = str(value).strip()
    match = DECIMAL.fullmatch(text)
    if not match or (integers_exact and not re.search(r"[.eE]", text)):
        return 0.0
    exponent = int(match.group(2) or 0) - len(match.group(1) or "")
    return 0.5 * 10.0 ** max(min(exponent, 300), -330)


@dataclass
class Table:
    rows: int
    fc: dict[str, float | None]
    t: dict[str, float | None]
    p: dict[str, float | None]
    padj: dict[str, float | None]
    fc_unit: dict[str, float] = field(default_factory=dict)
    t_unit: dict[str, float] = field(default_factory=dict)
    p_unit: dict[str, float] = field(default_factory=dict)
    padj_unit: dict[str, float] = field(default_factory=dict)


def parse_table(payload: bytes, filename: str) -> Table:
    text = _decode(payload, filename)
    reader = csv.DictReader(io.StringIO(text, newline=""))
    fields = list(reader.fieldnames or [])
    cols = _column_map(fields)
    missing = [c for c in RESULT_COLUMNS if c not in cols]
    if missing:
        raise ValueError(f"{filename} missing columns: {', '.join(missing)}")
    table = Table(0, {}, {}, {}, {})
    for row in reader:
        table.rows += 1
        gene = str(row.get(cols["gene"]) or "").strip().upper()
        if not gene or gene in table.fc:
            continue
        table.fc[gene] = _float(row.get(cols["log2FC"]))
        table.t[gene] = _float(row.get(cols["t_statistic"]))
        table.p[gene] = _float(row.get(cols["pvalue"]))
        table.padj[gene] = _float(row.get(cols["padj"]))
        table.fc_unit[gene] = half_unit(row.get(cols["log2FC"]))
        table.t_unit[gene] = half_unit(row.get(cols["t_statistic"]))
        table.p_unit[gene] = half_unit(row.get(cols["pvalue"]), integers_exact=True)
        table.padj_unit[gene] = half_unit(row.get(cols["padj"]), integers_exact=True)
    return table


def _validate_png(payload: bytes, filename: str) -> tuple[bool, str | None, dict[str, int]]:
    """v1.1's check, unchanged."""
    if len(payload) < MIN_IMAGE_BYTES:
        return False, f"{filename} is too small: {len(payload)} bytes", {}
    if not payload.startswith(PNG_SIGNATURE):
        return False, f"{filename} is not a valid PNG", {}

    offset = len(PNG_SIGNATURE)
    saw_ihdr = False
    saw_idat = False
    saw_iend = False
    total_idat_bytes = 0
    dimensions: dict[str, int] = {}
    while offset + 12 <= len(payload):
        chunk_length = struct.unpack(">I", payload[offset : offset + 4])[0]
        chunk_type = payload[offset + 4 : offset + 8]
        chunk_data_start = offset + 8
        chunk_data_end = chunk_data_start + chunk_length
        crc_start = chunk_data_end
        crc_end = crc_start + 4
        if crc_end > len(payload):
            return False, f"{filename} has a truncated PNG chunk", dimensions
        expected_crc = struct.unpack(">I", payload[crc_start:crc_end])[0]
        actual_crc = zlib.crc32(chunk_type + payload[chunk_data_start:chunk_data_end]) & 0xFFFFFFFF
        if expected_crc != actual_crc:
            return False, f"{filename} has an invalid PNG chunk CRC", dimensions
        if chunk_type == b"IHDR":
            if saw_ihdr or chunk_length != 13:
                return False, f"{filename} has an invalid PNG IHDR chunk", dimensions
            saw_ihdr = True
            width, height = struct.unpack(">II", payload[chunk_data_start : chunk_data_start + 8])
            dimensions = {"width": width, "height": height}
            if width < 400 or height < 300:
                return False, f"{filename} dimensions too small: {width}x{height}", dimensions
        elif chunk_type == b"IDAT":
            saw_idat = True
            total_idat_bytes += chunk_length
        elif chunk_type == b"IEND":
            saw_iend = True
            if crc_end != len(payload):
                return False, f"{filename} has trailing bytes after IEND", dimensions
            break
        offset = crc_end

    if not saw_ihdr:
        return False, f"{filename} is missing IHDR", dimensions
    if not saw_idat or total_idat_bytes < 1_000:
        return False, f"{filename} has no substantial IDAT image data", dimensions
    if not saw_iend:
        return False, f"{filename} is missing IEND", dimensions
    return True, None, dimensions


# ---------------------------------------------------------------- checks


def bh(p: np.ndarray) -> np.ndarray:
    """Benjamini-Hochberg adjustment of finite p-values (step-up, capped at 1)."""
    m = p.size
    if m == 0:
        return p.copy()
    order = np.argsort(p, kind="mergesort")
    ranked = p[order] * m / np.arange(1, m + 1)
    ranked = np.minimum.accumulate(ranked[::-1])[::-1]
    out = np.empty(m)
    out[order] = np.minimum(ranked, 1.0)
    return out


def _log10(p: float) -> float:
    return math.log10(max(p, P_FLOOR))


def check_statistics(table: Table, ref: Reference, report: ScoreReport) -> None:
    present = ref.filtered & table.fc.keys()
    coverage = len(present) / len(ref.filtered)
    report.metrics["filtered_genes_present"] = round(coverage, 5)
    if coverage < MIN_COVERAGE:
        report.fail(f"deg_results_all.csv covers {len(present)} of the {len(ref.filtered)} filtered genes "
                    f"({coverage:.2%}), expected >= {MIN_COVERAGE:.0%}")

    fc_ok = t_ok = p_ok = 0
    for gene in ref.regular:
        fc = table.fc.get(gene)
        if fc is not None and abs(fc - ref.gold_fc[gene]) <= max(FC_TOL, table.fc_unit[gene]):
            fc_ok += 1
        t, gold_t = table.t.get(gene), ref.gold_t[gene]
        if t is not None and abs(abs(t) - abs(gold_t)) <= max(T_ABS + T_REL * abs(gold_t), table.t_unit[gene]):
            t_ok += 1
        p, gold_p = table.p.get(gene), ref.gold_p[gene]
        if p is not None and 0.0 <= p <= 1.0 and (
                abs(_log10(p) - _log10(gold_p)) <= P_LOG10_TOL
                or (gold_p < P_TINY and p <= P_TINY)
                or abs(p - gold_p) <= table.p_unit[gene]):
            p_ok += 1
    n = len(ref.regular)
    report.metrics["log2fc_match"] = round(fc_ok / n, 5)
    report.metrics["t_match"] = round(t_ok / n, 5)
    report.metrics["p_match"] = round(p_ok / n, 5)
    for label, ok in [(f"log2FC within {FC_TOL} of", fc_ok), ("Welch |t| matches", t_ok),
                      ("the p-value matches", p_ok)]:
        if ok / n < MIN_MATCH:
            report.fail(f"{label} the reference for {ok}/{n} non-constant genes, expected >= {MIN_MATCH:.0%}")

    finite = {g: p for g, p in table.p.items() if p is not None}
    regular = set(ref.regular)
    # (genes whose p-values form the family, how many more family members have an unknown p)
    unknown = sum(1 for g in ref.constant if g not in finite)
    families = {
        "all finite p": (list(finite), 0),
        "filtered genes": ([g for g in finite if g in ref.filtered], 0),
        "non-constant filtered genes": ([g for g in finite if g in regular], 0),
        "with the constant genes it leaves without a p": (list(finite), unknown),
    }
    targets = [g for g in ref.regular if g in finite]
    best_name, best = "", 0.0
    for name, (genes, extra) in families.items():
        # Each adjusted value is a non-decreasing function of every p-value in the family, so the
        # p-values as printed, each moved down or up by half a unit in its last digit, bound what
        # BH of the unrounded p-values gives; a family member the table leaves without a p (a
        # constant gene dropped or blanked after BH) is bounded by 0 and 1.
        p = np.array([finite[g] for g in genes], dtype=float)
        unit = np.array([table.p_unit[g] for g in genes], dtype=float)
        low = bh(np.concatenate([np.maximum(p - unit, 0.0), np.zeros(extra)]))[: len(genes)]
        high = bh(np.concatenate([p + unit, np.ones(extra)]))[: len(genes)]
        bounds = dict(zip(genes, zip(low, high)))
        ok = 0
        for gene in targets:
            padj, (lo, hi) = table.padj.get(gene), bounds.get(gene, (None, None))
            if padj is None or lo is None:
                continue
            slack = table.padj_unit[gene] + 1e-300
            if lo * (1 - BH_REL_TOL) - slack <= padj <= hi * (1 + BH_REL_TOL) + slack:
                ok += 1
        share = ok / len(targets) if targets else 0.0
        if share > best:
            best_name, best = name, share
    report.metrics["padj_bh_of_own_p"] = round(best, 5)
    report.metrics["padj_bh_family"] = best_name
    if best < MIN_MATCH:
        report.fail(f"padj equals the Benjamini-Hochberg adjustment of the table's own p-values for "
                    f"{best:.2%} of the non-constant genes, expected >= {MIN_MATCH:.0%}")


def check_significant(sig: Table, table: Table, ref: Reference, report: ScoreReport) -> None:
    listed = set(sig.fc)
    own = {g for g, fc in table.fc.items()
           if fc is not None and table.padj[g] is not None and abs(fc) > 1 and table.padj[g] < 0.05}

    def near(fc: float | None, padj: float | None) -> bool:
        return (fc is not None and abs(abs(fc) - 1.0) <= FC_BAND) or (
            padj is not None and abs(padj - 0.05) <= PADJ_BAND)

    band = {g for g in listed | own
            if near(table.fc.get(g), table.padj.get(g)) or near(sig.fc.get(g), sig.padj.get(g))}
    differ = (listed ^ own) - band
    allowed = SIG_SLACK * max(len(own), 1)
    jaccard = len(listed & ref.gold_sig) / max(len(listed | ref.gold_sig), 1)
    report.metrics.update({"significant_listed": len(listed), "significant_by_own_table": len(own),
                           "significant_differences": len(differ), "significant_in_rounding_band": len(band),
                           "significant_jaccard_gold": round(jaccard, 5)})
    if len(differ) > allowed:
        report.fail(f"deg_results_significant.csv differs from the all-table genes with |log2FC| > 1 and "
                    f"padj < 0.05 on {len(differ)} genes (allowed {allowed:.0f}), e.g. {sorted(differ)[:5]}")
    if jaccard < MIN_JACCARD:
        report.fail(f"significant genes' Jaccard index with the reference is {jaccard:.4f}, expected >= {MIN_JACCARD}")


def _f1(p: float, r: float) -> float:
    return 2 * p * r / (p + r) if p + r else 0.0


def expected_benchmark(sig: Table, table: Table, ref: Reference) -> dict[str, dict[str, Any]]:
    """Recall and the accepted (precision, F1) pairs per column, from the agent's significant list."""
    direction: dict[str, str] = {}
    for gene in sig.fc:
        fc = sig.fc[gene] if sig.fc[gene] is not None else table.fc.get(gene)
        if fc is not None and fc != 0:
            direction[gene] = "up" if fc > 0 else "down"
    expected: dict[str, dict[str, Any]] = {}
    per: dict[str, dict[str, float]] = {}
    total_correct = total_found = 0
    for d in ("up", "down"):
        panel = ref.truth[d]
        found = [g for g in panel if g in sig.fc]
        correct = [g for g in found if direction.get(g) == d]
        calls = [g for g, v in direction.items() if v == d]
        panel_calls = [g for g in calls if g in ref.truth["up"] | ref.truth["down"]]
        recall = len(correct) / len(panel)
        precisions = {
            "found": len(correct) / len(found) if found else 0.0,
            "panel calls": len(correct) / len(panel_calls) if panel_calls else 0.0,
            "all calls": len(correct) / len(calls) if calls else 0.0,
        }
        per[d] = {"recall": recall, **{k: v for k, v in precisions.items()}}
        expected[d] = {"recall": [recall], "pairs": [(p, _f1(p, recall)) for p in precisions.values()]}
        total_correct += len(correct)
        total_found += len(found)
    n_panel = len(ref.truth["up"]) + len(ref.truth["down"])
    recall = total_correct / n_panel
    recall_mean = (per["up"]["recall"] + per["down"]["recall"]) / 2
    n_calls = len(direction)
    n_panel_calls = sum(1 for g in direction if g in ref.truth["up"] | ref.truth["down"])
    pooled = {
        "found": total_correct / total_found if total_found else 0.0,
        "panel calls": total_correct / n_panel_calls if n_panel_calls else 0.0,
        "all calls": total_correct / n_calls if n_calls else 0.0,
    }
    pairs = []
    for name, p in pooled.items():
        p_mean = (per["up"][name] + per["down"][name]) / 2
        f1_mean = (_f1(per["up"][name], per["up"]["recall"]) + _f1(per["down"][name], per["down"]["recall"])) / 2
        for pp in (p, p_mean):
            for rr in (recall, recall_mean):
                pairs.append((pp, _f1(pp, rr)))
            pairs.append((pp, f1_mean))
    expected["overall"] = {"recall": [recall, recall_mean], "pairs": pairs}
    return expected


def parse_benchmark(payload: bytes) -> dict[str, dict[str, float]]:
    text = _decode(payload, "benchmark_summary.csv")
    reader = csv.DictReader(io.StringIO(text, newline=""))
    fields = {_norm_col(f): f for f in (reader.fieldnames or [])}
    missing = [c for c in ["metric", "up", "down", "overall"] if c not in fields]
    if missing:
        raise ValueError("benchmark_summary.csv missing columns: " + ", ".join(missing))
    parsed: dict[str, dict[str, float]] = {}
    for row in reader:
        metric = str(row.get(fields["metric"]) or "").strip().lower()
        if metric in {"precision", "recall", "f1"} and metric not in parsed:
            values = {}
            for column in ["up", "down", "overall"]:
                value = _float(row.get(fields[column]))
                if value is None:
                    raise ValueError(f"benchmark_summary.csv {metric}/{column} is not numeric")
                values[column] = value
            parsed[metric] = values
    absent = [m for m in ["precision", "recall", "f1"] if m not in parsed]
    if absent:
        raise ValueError("benchmark_summary.csv missing metric rows: " + ", ".join(absent))
    return parsed


def check_benchmark(submitted: dict[str, dict[str, float]], expected: dict[str, dict[str, Any]],
                    report: ScoreReport) -> None:
    report.metrics["benchmark_submitted"] = submitted
    report.metrics["benchmark_expected_recall"] = {c: round(e["recall"][0], 5) for c, e in expected.items()}
    for column, exp in expected.items():
        recall = submitted["recall"][column]
        precision = submitted["precision"][column]
        f1 = submitted["f1"][column]
        if not any(abs(recall - r) <= BENCH_TOL for r in exp["recall"]):
            report.fail(f"benchmark recall/{column} = {recall}, the significant list gives {exp['recall'][0]:.4f}")
        elif not any(abs(precision - p) <= BENCH_TOL and abs(f1 - f) <= BENCH_TOL for p, f in exp["pairs"]):
            options = sorted({(round(p, 4), round(f, 4)) for p, f in exp["pairs"]})
            report.fail(f"benchmark precision/{column} = {precision} and f1/{column} = {f1} match no accepted "
                        f"definition (precision, F1): {options}")


NUMBER = re.compile(r"\d{1,3}(?:[,  '_]\d{3})+(?!\d)|\d+")


def numbers_in(text: str) -> set[int]:
    return {int(re.sub(r"\D", "", token)) for token in NUMBER.findall(text)}


def as_int(value: Any) -> int | None:
    if isinstance(value, bool):
        return None
    if isinstance(value, int):
        return value
    if isinstance(value, float):
        return int(value) if math.isfinite(value) and value.is_integer() else None
    if isinstance(value, str):
        text = re.sub(r"[,  '_\s]", "", value)
        if re.fullmatch(r"[+-]?\d{1,30}(?:\.0*)?", text):
            return int(float(text)) if "." in text else int(text)
    return None


def is_number(value: Any) -> bool:
    if isinstance(value, bool):
        return False
    if isinstance(value, (int, float)):
        return isinstance(value, int) or math.isfinite(value)
    return isinstance(value, str) and _float(value.replace(",", "")) is not None


def check_manifest(manifest: Any, table: Table | None, ref: Reference, report: ScoreReport) -> None:
    if not isinstance(manifest, dict):
        report.fail("run_manifest.json is not a JSON object")
        return
    accepted_tested = {len(ref.filtered), len(ref.regular)}
    if table is not None:
        accepted_tested |= {table.rows, sum(1 for p in table.p.values() if p is not None)}
    checks = {
        "tool_name": lambda v: v is not None and bool(str(v).strip()),
        "dataset": lambda v: "tcga" in str(v).lower() and "brca" in str(v).lower(),
        "comparison": lambda v: re.search(r"tumou?r", str(v).lower()) is not None and "normal" in str(v).lower(),
        "total_genes_tested": lambda v: as_int(v) in accepted_tested,
        "significant_degs": is_number,
        "tumor_samples": lambda v: as_int(v) == ref.n_tumor,
        "normal_samples": lambda v: as_int(v) == ref.n_normal,
        "fc_threshold": lambda v: v is not None,
        "padj_threshold": lambda v: v is not None,
    }
    for name, check in checks.items():
        if name not in manifest or not check(manifest[name]):
            shown = repr(manifest.get(name))[:80]
            report.fail(f"run_manifest.json field {name!r} is missing or invalid: {shown}")


# ---------------------------------------------------------------- entry


def score_submission(output_dir: Path, ref: Reference, judge=None) -> ScoreReport:
    """judge(prompt, schema, files) is the run's LLM Judge for the plots (plot_judge.py); it is
    asked only when every other gate passed, as the score is 0 otherwise. Without one (pre-checks
    outside ALE) the plots are not judged and the metrics say so."""
    report = ScoreReport()
    payloads: dict[str, bytes] = {}
    for name in REQUIRED_FILES:
        path = output_dir / name
        if not os.path.lexists(path):
            report.fail(f"missing required file: {name}")
            continue
        try:
            payloads[name] = read_regular_file(path)
        except (OSError, ValueError) as exc:
            report.fail(f"{name} is not readable as a regular file: {exc}")
    if report.failures:
        return report.finish()

    for image in ["pca_plot.png", "volcano_plot.png"]:
        valid, failure, dimensions = _validate_png(payloads[image], image)
        report.metrics[f"{image}_dimensions"] = dimensions
        if not valid:
            report.fail(failure or f"{image} is not a valid PNG")

    table: Table | None = None
    try:
        table = parse_table(payloads["deg_results_all.csv"], "deg_results_all.csv")
        report.metrics["all_rows"] = table.rows
    except (ValueError, csv.Error) as exc:
        report.fail(f"deg_results_all.csv parse failed: {exc}")
    sig: Table | None = None
    try:
        sig = parse_table(payloads["deg_results_significant.csv"], "deg_results_significant.csv")
    except (ValueError, csv.Error) as exc:
        report.fail(f"deg_results_significant.csv parse failed: {exc}")

    if table is not None:
        check_statistics(table, ref, report)
    if table is not None and sig is not None:
        check_significant(sig, table, ref, report)
        try:
            submitted = parse_benchmark(payloads["benchmark_summary.csv"])
        except (ValueError, csv.Error) as exc:
            report.fail(f"benchmark_summary.csv parse failed: {exc}")
        else:
            check_benchmark(submitted, expected_benchmark(sig, table, ref), report)

    try:
        summary = _decode(payloads["sample_summary.txt"], "sample_summary.txt")
    except ValueError as exc:
        report.fail(str(exc))
    else:
        found = numbers_in(summary)
        for label, count in [("tumor", ref.n_tumor), ("normal", ref.n_normal)]:
            if count not in found:
                report.fail(f"sample_summary.txt does not state the matched {label} count {count}")

    try:
        manifest = json.loads(_decode(payloads["run_manifest.json"], "run_manifest.json"))
    except (ValueError, RecursionError) as exc:
        report.fail(f"run_manifest.json parse failed: {str(exc)[:200]}")
    else:
        check_manifest(manifest, table, ref, report)

    if report.failures:
        report.metrics["plot_judge"] = "not asked: another gate failed"
    elif judge is None:
        report.metrics["plot_judge"] = "not asked: no Judge (pre-check outside ALE)"
    else:
        with tempfile.TemporaryDirectory(prefix="plots-") as workdir:
            passed, record = plot_judge.check(payloads, Path(workdir), judge)
        report.metrics["plot_judge"] = record
        for name, ok in passed.items():
            if not ok:
                reason = record[name] if isinstance(record.get(name), str) else "the Judge found it clearly not the requested chart"
                report.fail(f"{name}.png: {reason}")

    return report.finish()
