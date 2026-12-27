"""Binary verifier of seven TCGA-BRCA deliverables.

Private inputs establish the gene universe and constant mask. Gold supplies
means, effects and defined tests, never undefined tests or BH targets.
Require complete, consistent rows, 99% statistical agreement, reference
and threshold agreement of the list, coherent panel metrics and reconciled
QC. Check PNG structure, then request three chart judgments only if all
other gates pass. Bad references and Judge failures are verifier errors.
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

MIN_COVERAGE = 0.99
MIN_MATCH = 0.99            # share of the non-constant genes matching gold / BH
FC_TOL = 0.01               # log2FC, absolute
T_ABS, T_REL = 0.01, 1e-3   # t: |dt| <= T_ABS + T_REL * |t_gold|
NUMERIC_EPS = 1e-8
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
    n_genes: int
    filtered: set[str]
    constant: set[str]
    regular: list[str]
    means: dict[str, dict[str, float]]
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
    num = {column: pd.to_numeric(gold[column].replace("", np.nan)).to_numpy(float)
           for column in RESULT_COLUMNS[1:-1]}
    means = {column: dict(zip(gold_genes, num[column])) for column in RESULT_COLUMNS[1:3]}
    gold_fc = dict(zip(gold_genes, num["log2FC"]))
    gold_t = dict(zip(gold_genes, num["t_statistic"]))
    gold_p = dict(zip(gold_genes, num["pvalue"]))
    gold_sig_table = pd.read_csv(assets / "gold" / "deg_results_significant.csv", keep_default_na=False)
    gold_sig = {str(g).strip().upper() for g in gold_sig_table["gene"]}
    defined_p = np.array([gold_p[gene] for gene in regular])
    for neutral in (0, len(constant)):
        adjusted = bh(np.concatenate((defined_p, np.ones(neutral))))
        called = {gene for gene, padj in zip(regular, adjusted) if abs(gold_fc[gene]) > 1 and padj < 0.05}
        if called != gold_sig:
            raise RuntimeError("reference significant list disagrees with clean BH")

    truth_table = pd.read_csv(assets / "truth_breast_degs.csv", keep_default_na=False)
    truth = {d: {str(g).strip().upper() for g, e in zip(truth_table["gene"], truth_table["expected_direction"])
                 if str(e).strip().lower() == d} for d in ("up", "down")}

    checks = {
        "groups": (len(tumor), len(normal)) == (1097, 114),
        "filtered": len(filtered) == len(gold_genes) == 20318 and set(gold_genes) == filtered,
        "constant": len(constant) == 68,
        "gold regular finite": all(math.isfinite(gold_t[g]) and math.isfinite(gold_p[g]) for g in regular),
        "gold means and effect": all(np.isfinite(num[column]).all() for column in RESULT_COLUMNS[1:4]),
        "gold significant": len(gold_sig) == 4231,
        "panel": len(truth["up"]) == 25 and len(truth["down"]) == 25,
    }
    bad = [name for name, ok in checks.items() if not ok]
    if bad:
        raise RuntimeError(f"unusable reference: {bad}")
    return Reference(len(tumor), len(normal), len(genes), filtered, constant, regular, means, gold_fc, gold_t, gold_p,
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


def rounding_radius(value: float) -> float:
    """Half the last place at three significant digits, even if zeros were suppressed."""
    return 0.5 * 10.0 ** (math.floor(math.log10(abs(value))) - 2) if value else 0.0


def half_unit(text: str, value: float) -> float:
    match = DECIMAL.fullmatch(text)
    if not match:
        return 0.0
    place = int(match.group(2) or 0) - len((match.group(1) or "").rstrip("0"))
    return min(rounding_radius(value), 0.5 * 10.0 ** min(place, 308))


def agrees(value: float | None, target: float, radius: float, absolute: float = 0.0) -> bool:
    if value is None:
        return False
    return abs(value - target) <= min(radius, rounding_radius(target)) + NUMERIC_EPS * abs(target) + absolute


@dataclass
class Table:
    values: dict[str, dict[str, float | None]]
    units: dict[str, dict[str, float]]

    @property
    def fc(self):
        return self.values["log2FC"]

    @property
    def padj(self):
        return self.values["padj"]

    @property
    def rows(self):
        return len(self.fc)


def parse_table(payload: bytes, filename: str) -> Table:
    reader = csv.DictReader(io.StringIO(_decode(payload, filename), newline=""))
    cols = _column_map(reader.fieldnames or [])
    missing = [column for column in RESULT_COLUMNS if column not in cols]
    if missing:
        raise ValueError(f"{filename} missing columns: {', '.join(missing)}")
    table = Table({column: {} for column in RESULT_COLUMNS[1:]}, {column: {} for column in RESULT_COLUMNS[1:]})
    for row in reader:
        gene = (row.get(cols["gene"]) or "").strip().upper()
        if not gene or gene in table.fc:
            raise ValueError(f"{filename} missing or duplicate gene at line {reader.line_num}")
        for column in table.values:
            text = row.get(cols[column])
            if text is None:
                raise ValueError(f"{filename} truncated row at line {reader.line_num}")
            text = text.strip()
            value = _float(text)
            if value is None and text.lower() not in {"", "na", "n/a", "nan", "none", "null"}:
                raise ValueError(f"{filename} invalid {column} at line {reader.line_num}")
            if column in ("pvalue", "padj") and value is not None and not 0 <= value <= 1:
                raise ValueError(f"{filename} {column} outside [0, 1] at line {reader.line_num}")
            table.values[column][gene] = value
            table.units[column][gene] = half_unit(text, value) if value is not None else 0.0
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


def require_match(report: ScoreReport, name: str, count: int, total: int) -> None:
    share = count / total if total else 0.0
    report.metrics[name] = round(share, 6)
    if share < MIN_MATCH:
        report.fail(f"{name}: {count}/{total} genes match, expected >= {MIN_MATCH:.0%}")


def check_bh(table: Table, ref: Reference, report: ScoreReport) -> None:
    """Use one clean family for both reference accuracy and internal BH consistency."""
    genes = ref.regular
    submitted = table.values["pvalue"]
    raw = np.array([ref.gold_p[gene] for gene in genes])
    own = np.array([submitted.get(gene) for gene in genes], dtype=float)
    unit = np.array([table.units["pvalue"].get(gene, 0) for gene in genes])
    own = np.nan_to_num(own, nan=1.0)
    neutral = sum(submitted.get(gene) == 1 and table.padj.get(gene) == 1 for gene in ref.constant)
    candidates = []
    for extra in sorted({0, neutral}):
        def adjusted(probabilities):
            return bh(np.concatenate((probabilities, np.ones(extra))))[:len(genes)]

        target = adjusted(raw)
        low = adjusted(np.maximum(own - unit, 0.0))
        high = adjusted(np.minimum(own + unit, 1.0))
        consistent = accurate = both = 0
        for gene, expected, lower, upper in zip(genes, target, low, high):
            value = table.padj.get(gene)
            if value is None or submitted.get(gene) is None:
                continue
            radius = table.units["padj"][gene]
            slack = radius + NUMERIC_EPS * value
            internal = lower - slack <= value <= upper + slack
            correct = agrees(value, expected, radius)
            consistent += int(internal)
            accurate += int(correct)
            both += int(internal and correct)
        candidates.append((both, accurate, consistent, extra))
    both, accurate, consistent, extra = max(candidates)
    report.metrics["padj_bh_family"] = f"defined tests plus {extra} neutral entries"
    report.metrics["padj_bh_of_own_p"] = round(consistent / len(genes), 6)
    report.metrics["padj_reference_match"] = round(accurate / len(genes), 6)
    require_match(report, "padj_match", both, len(genes))


def check_statistics(table: Table, ref: Reference, report: ScoreReport) -> None:
    present = ref.filtered & table.fc.keys()
    omitted = len(ref.constant - present)
    coverage = (len(present) + omitted) / len(ref.filtered)
    missing = len(set(ref.regular) - present)
    extra = len(table.fc.keys() - ref.filtered)
    report.metrics.update(filtered_genes_present=round(len(present) / len(ref.filtered), 5),
                          filtered_genes_accounted=round(coverage, 5), missing_defined=missing,
                          extra_genes=extra, omitted_constants=omitted)
    if missing or extra or coverage < MIN_COVERAGE:
        report.fail(f"Full table: {missing} missing defined genes, {extra} unexpected genes, {coverage:.2%} accounted for")

    valid_means = {}
    for column, targets in ref.means.items():
        valid_means[column] = {gene for gene in present if agrees(
            table.values[column][gene], targets[gene], table.units[column][gene], 1e-10)}
        require_match(report, column + "_match", len(valid_means[column]), len(present))

    consistent = invalid_constants = incomplete = 0
    for gene in present:
        tumor, normal, effect, statistic, prob, padj = (table.values[key][gene] for key in RESULT_COLUMNS[1:])
        if tumor is None or normal is None or effect is None:
            incomplete += 1
            continue
        rounding = sum(table.units[key][gene] for key in RESULT_COLUMNS[1:4])
        consistent += int(abs(tumor - normal - effect) <= rounding + NUMERIC_EPS)
        if gene in ref.constant:
            neutral = statistic in (None, 0) and (prob, padj) in ((None, None), (1, 1))
            if not neutral or abs(effect) > 1e-10 or not all(gene in valid for valid in valid_means.values()):
                invalid_constants += 1
        elif statistic is None or prob is None or padj is None:
            incomplete += 1
    report.metrics.update(invalid_constants=invalid_constants, incomplete_rows=incomplete)
    if invalid_constants or incomplete:
        report.fail(f"Full table: {invalid_constants} invalid constant rows and {incomplete} incomplete rows")
    require_match(report, "effect_consistency", consistent, len(present))

    effects = forward = reverse = probabilities = zeros = 0
    for gene in ref.regular:
        effect = table.fc.get(gene)
        if effect is not None and abs(effect - ref.gold_fc[gene]) <= max(FC_TOL, table.units["log2FC"][gene]):
            effects += 1
        statistic, target = table.values["t_statistic"].get(gene), ref.gold_t[gene]
        if statistic is not None:
            tolerance = max(T_ABS + T_REL * abs(target), table.units["t_statistic"][gene])
            forward += int(abs(statistic - target) <= tolerance)
            reverse += int(abs(statistic + target) <= tolerance)
        prob = table.values["pvalue"].get(gene)
        zeros += int(prob == 0 and ref.gold_p[gene] > 0)
        probabilities += int(agrees(prob, ref.gold_p[gene], table.units["pvalue"].get(gene, 0)))
    report.metrics.update(t_orientation="tumor first" if forward >= reverse else "normal first",
                          zeroed_pvalues=zeros)
    for name, count in (("log2fc_match", effects), ("t_match", max(forward, reverse)), ("p_match", probabilities)):
        require_match(report, name, count, len(ref.regular))
    check_bh(table, ref, report)


def matching_row(gene: str, sig: Table, table: Table) -> bool:
    for column in RESULT_COLUMNS[1:]:
        left, right = sig.values[column][gene], table.values[column].get(gene)
        if left is None or right is None:
            return False
        slack = NUMERIC_EPS * max(abs(left), abs(right))
        rounding = sig.units[column][gene] + table.units[column][gene]
        if abs(left - right) > rounding + slack:
            return False
    return True


def check_significant(sig: Table, table: Table, ref: Reference, report: ScoreReport) -> None:
    listed = set(sig.fc)
    invalid = sum(gene not in ref.filtered or gene in ref.constant or not matching_row(gene, sig, table)
                  for gene in listed)
    report.metrics["significant_invalid_rows"] = invalid
    if invalid:
        report.fail(f"{invalid} significant rows lack a complete, matching defined full-table row")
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


def directions(sig: Table) -> dict[str, set[str]]:
    return {"up": {gene for gene, effect in sig.fc.items() if effect is not None and effect > 0},
            "down": {gene for gene, effect in sig.fc.items() if effect is not None and effect < 0}}


def expected_benchmark(sig: Table, ref: Reference, universe: str, aggregation: str):
    predictions = directions(sig)
    panel = ref.truth["up"] | ref.truth["down"]
    counts = {}
    for group, calls in predictions.items():
        truth = ref.truth[group]
        denominator = {"panel_found": len(truth & sig.fc.keys()), "panel_calls": len(calls & panel),
                       "all_calls": len(calls)}[universe]
        counts[group] = (len(calls & truth), denominator, len(truth))
    counts["overall"] = tuple(map(sum, zip(counts["up"], counts["down"])))
    expected = {}
    for group, (correct, predicted, known) in counts.items():
        precision = correct / predicted if predicted else 0.0
        recall = correct / known
        expected[group] = {"precision": precision, "recall": recall, "f1": _f1(precision, recall)}
    if aggregation != "pooled":
        overall = {metric: (expected["up"][metric] + expected["down"][metric]) / 2
                   for metric in expected["up"]}
        if aggregation == "macro_pr":
            overall["f1"] = _f1(overall["precision"], overall["recall"])
        expected["overall"] = overall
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
        if metric in parsed:
            raise ValueError(f"benchmark_summary.csv duplicate {metric} row")
        if metric in {"precision", "recall", "f1"}:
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


def check_benchmark(submitted, sig: Table, ref: Reference, manifest: dict, report: ScoreReport) -> None:
    universe = str(manifest.get("benchmark_denominator", "")).strip().lower()
    aggregation = str(manifest.get("benchmark_aggregation", "")).strip().lower()
    if universe not in ("panel_found", "panel_calls", "all_calls") or aggregation not in ("pooled", "macro", "macro_pr"):
        report.fail("Missing or invalid benchmark_denominator or benchmark_aggregation in manifest")
        return
    expected = expected_benchmark(sig, ref, universe, aggregation)
    report.metrics.update(benchmark_submitted=submitted, benchmark_expected=expected,
                          benchmark_denominator=universe, benchmark_aggregation=aggregation)
    for column, metrics in expected.items():
        for metric, target in metrics.items():
            value = submitted[metric][column]
            if not 0 <= value <= 1 or abs(value - target) > BENCH_TOL:
                report.fail(f"benchmark {metric}/{column} = {value}, expected {target:.5f} ({universe}, {aggregation})")


COUNT_LINE = re.compile(r"^(.+?)(?:\s*[:=]\s*|\s+)([+-]?\d[\d, '\u00a0\u202f_]*)(?:\s*\(.*\))?\s*$")


def summary_field(label: str) -> str | None:
    words = set(re.findall(r"[a-z]+", label.lower()))
    gene = bool(words & {"gene", "genes"})
    filtering = bool(words & {"filter", "filtering", "qc", "filtered"})
    if words & {"panel", "truth", "benchmark", "unmatched", "pca"}:
        return None
    if words & {"up", "upregulated"}:
        return "up"
    if words & {"down", "downregulated"}:
        return "down"
    if words & {"significant", "degs"} and not words & {"not", "non"}:
        return "significant"
    main = set(re.findall(r"[a-z]+", re.sub(r"\([^)]*\)", "", label.lower())))
    if gene and ("nonconstant" in words or {"non", "constant"} <= words
                 or {"excluding", "constants"} <= words):
        return None if main & {"before", "pre", "raw", "removed"} else "defined"
    if main & {"constant", "constants", "untestable"} and not main & {"including", "plus", "non"}:
        if main & {"omitted", "dropped"}:
            return "omitted_constants"
        if main & {"before", "pre", "raw", "within", "reported", "neutral"}:
            return None
        if main & {"after", "retained"} or main <= {"constant", "constants", "untestable", "genes", "total"}:
            return "constant"
    if {"without", "defined", "test"} <= main and gene:
        return "constant"
    if main & {"test", "tests", "tested"} and "defined" in main and not main & {"not", "without"}:
        return "defined"
    if gene and "tested" in main and not main & {"not", "untested"}:
        return "tested"
    if gene and main & {"removed", "discarded"} and filtering and not main & {"before", "after", "constant"}:
        return "removed"
    if gene or (filtering and not words & {"samples", "sample"}):
        for context in (main, words):
            if context & {"before", "pre", "initial", "raw", "input", "original", "unfiltered", "prefilter"}:
                return "before"
            if context & {"after", "post", "retained", "remaining", "kept", "postfilter"}:
                return "after"
        if "filtered" in words and not words & {"out", "removed", "excluded"}:
            return "after"
    if gene or words & {"excluded", "before", "deg"} or ("clinical" in words and "matched" not in words):
        return None
    if not words & {"sample", "samples", "matched"} and not words <= {
            "tumor", "tumour", "normal", "primary", "solid", "tissue", "count", "n"}:
        return None
    tumor = bool(words & {"tumor", "tumour"})
    normal = "normal" in words
    if tumor != normal:
        return "tumor" if tumor else "normal"
    return None


def check_summary(summary: str, ref: Reference, sig: Table | None, report: ScoreReport,
                  table: Table | None = None, manifest: dict | None = None) -> None:
    required = {"tumor": ref.n_tumor, "normal": ref.n_normal, "before": ref.n_genes, "after": len(ref.filtered)}
    expected = dict(required, defined=len(ref.regular), constant=len(ref.constant),
                    removed=ref.n_genes - len(ref.filtered))
    if table is not None:
        expected["omitted_constants"] = len(ref.constant - table.fc.keys())
    if isinstance(manifest, dict):
        expected["tested"] = as_int(manifest.get("total_genes_tested"))
    if sig is not None:
        expected.update(significant=sig.rows, **{key: len(genes) for key, genes in directions(sig).items()})
    found = {name: set() for name in expected}
    group_labels = {"tumor": set(), "normal": set()}
    for line in summary.splitlines():
        match = COUNT_LINE.fullmatch(line.strip())
        if match:
            name = summary_field(match[1])
            if name in found:
                bare_group = name in group_labels and not re.search(r"matched|samples?", match[1], re.I)
                counts = group_labels[name] if bare_group else found[name]
                counts.add(as_int(match[2]))
    for name, count in expected.items():
        stated = found[name] or group_labels.get(name, set())
        if (name in required or stated) and stated != {count}:
            report.fail(f"sample_summary.txt: missing or conflicting {name} count (expected {count})")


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


def populated(value: Any) -> bool:
    return isinstance(value, str) and value.strip().lower() not in {"", "null", "none", "nan", "na", "n/a", "unknown"}


def cohort(value: Any) -> bool:
    label = _norm_col(value)
    return ("tcga" in label or "cancergenomeatlas" in label) and (
        "brca" in label or ("breast" in label and ("carcinoma" in label or "cancer" in label)))


def check_manifest(manifest: dict, table: Table | None, sig: Table | None, ref: Reference, report: ScoreReport) -> None:
    tested = {len(ref.regular)}
    if table is not None:
        tested.add(len(ref.filtered & table.fc.keys()))
    checks = {
        "tool_name": populated,
        "tool_version": lambda value: populated(value) or _float(value) is not None,
        "truth_set_source": populated,
        "run_status": lambda value: populated(value) and value.strip().lower() not in {"failed", "incomplete", "error"},
        "dataset": lambda value: populated(value) and cohort(value),
        "comparison": lambda value: populated(value) and bool(re.search(r"tumou?r", value.lower())) and "normal" in value.lower(),
        "total_genes_tested": lambda value: as_int(value) in tested,
        "tumor_samples": lambda value: as_int(value) == ref.n_tumor,
        "normal_samples": lambda value: as_int(value) == ref.n_normal,
        "fc_threshold": lambda value: _float(value) == 1,
        "padj_threshold": lambda value: _float(value) == 0.05,
    }
    if sig is not None:
        groups = directions(sig)
        checks.update(significant_degs=lambda value: as_int(value) == sig.rows,
                      significant_up=lambda value: as_int(value) == len(groups["up"]),
                      significant_down=lambda value: as_int(value) == len(groups["down"]))
    for name, check in checks.items():
        if name not in manifest or not check(manifest[name]):
            report.fail(f"run_manifest.json field {name!r} is missing or invalid")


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

    manifest = None
    try:
        manifest = json.loads(_decode(payloads["run_manifest.json"], "run_manifest.json"))
    except (ValueError, RecursionError) as exc:
        report.fail(f"run_manifest.json parse failed: {str(exc)[:200]}")
    else:
        if isinstance(manifest, dict):
            check_manifest(manifest, table, sig, ref, report)
        else:
            report.fail("run_manifest.json is not a JSON object")
    if sig is not None and isinstance(manifest, dict):
        try:
            submitted = parse_benchmark(payloads["benchmark_summary.csv"])
        except (ValueError, csv.Error) as exc:
            report.fail(f"benchmark_summary.csv parse failed: {exc}")
        else:
            check_benchmark(submitted, sig, ref, manifest, report)

    try:
        summary = _decode(payloads["sample_summary.txt"], "sample_summary.txt")
    except ValueError as exc:
        report.fail(str(exc))
    else:
        check_summary(summary, ref, sig, report, table, manifest)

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
