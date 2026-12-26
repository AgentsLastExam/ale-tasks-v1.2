"""Variant accuracy for WGS_Variant_Calling, based on v1.1's scoring.py.

Kept from v1.1: the evaluator truth is one contig (chr17); a variant counts only inside a
confident interval, REF included; each ALT allele is canonicalised by the SHA-256 of the
interval's sequence with that one allele applied, so equivalent indel placements match;
query records count when FILTER is PASS or "."; symbolic, breakend, "*" and non-ACGTN
alleles are ignored; precision, recall and F1 per type, 0 on an empty denominator.

Changed:
- Type is assigned per ALT: a single substitution, even with shared padding, is a SNP;
  other scored alleles are INDELs. Interval containment still uses the full REF.
- When a query record's first sample has a GT field, only the ALT alleles that GT names count
  as calls: a record whose GT names none (0/0, ./., 0|0) is skipped, and an ALT listed but not
  genotyped (bcftools call -A keeps such alleles) is ignored; v1.1 counted every listed ALT.
  Sites-only records (no sample) still count every ALT.
- A query record whose REF disagrees with the reference counts each of its ALTs as a false
  positive of its type; v1.1 raised, and the run got an evaluation error instead of a score.
- Problems with the delivered VCF raise DeliveryError, which the verifier scores as a failed
  accuracy check; problems with the evaluator's own truth still raise ValueError.
"""

from __future__ import annotations

import bisect
import gzip
import hashlib
import io
import zlib
from dataclasses import dataclass
from pathlib import Path

MAX_COMPRESSED_VCF_BYTES = 10_000_000
MAX_UNCOMPRESSED_VCF_BYTES = 100_000_000


class DeliveryError(ValueError):
    """The delivered VCF cannot be scored; the accuracy check fails with this reason."""


@dataclass(frozen=True)
class TypeMetrics:
    precision: float
    recall: float
    f1: float
    true_positive: int
    false_positive: int
    false_negative: int


@dataclass(frozen=True)
class Truth:
    contig: str
    reference: str
    intervals: list[tuple[int, int]]
    starts: list[int]
    variants: dict[str, set[tuple]]


def _read_fasta(path: Path) -> tuple[str, str]:
    contig = ""
    parts: list[str] = []
    with path.open(encoding="ascii") as handle:
        for line in handle:
            line = line.strip()
            if not line:
                continue
            if line.startswith(">"):
                if contig:
                    raise ValueError("evaluator reference must contain exactly one contig")
                contig = line[1:].split()[0]
                continue
            parts.append(line.upper())
    if not contig or not parts:
        raise ValueError(f"invalid evaluator reference FASTA: {path}")
    return contig, "".join(parts)


def _read_bed(path: Path, expected_contig: str) -> list[tuple[int, int]]:
    intervals: list[tuple[int, int]] = []
    with path.open(encoding="ascii") as handle:
        for line in handle:
            if not line.strip() or line.startswith(("#", "track", "browser")):
                continue
            fields = line.rstrip().split("\t")
            if len(fields) < 3 or fields[0] != expected_contig:
                continue
            start, end = int(fields[1]), int(fields[2])
            if start < 0 or end <= start:
                raise ValueError(f"invalid confident interval: {line.rstrip()}")
            intervals.append((start, end))
    intervals.sort()
    if not intervals:
        raise ValueError(f"no confident intervals found in {path}")
    if any(left[1] > right[0] for left, right in zip(intervals, intervals[1:])):
        raise ValueError("confident intervals must not overlap")
    return intervals


def decode_vcf(payload: bytes) -> str:
    """Inflate a gzip/BGZF VCF within v1.1's limits (10 MB compressed, 100 MB inflated)."""
    if len(payload) > MAX_COMPRESSED_VCF_BYTES:
        raise DeliveryError("compressed VCF exceeds the 10,000,000-byte limit")
    try:
        with gzip.GzipFile(fileobj=io.BytesIO(payload)) as handle:
            decoded = handle.read(MAX_UNCOMPRESSED_VCF_BYTES + 1)
    except (EOFError, OSError, zlib.error) as exc:
        raise DeliveryError(f"VCF is not readable gzip data: {exc}") from exc
    if len(decoded) > MAX_UNCOMPRESSED_VCF_BYTES:
        raise DeliveryError("uncompressed VCF exceeds the 100,000,000-byte limit")
    try:
        return decoded.decode("utf-8")
    except UnicodeDecodeError as exc:
        raise DeliveryError("VCF is not valid UTF-8") from exc


def _interval_index(intervals, starts, position_1based):
    position_0based = position_1based - 1
    index = bisect.bisect_right(starts, position_0based) - 1
    if index < 0:
        return None
    start, end = intervals[index]
    return index if start <= position_0based < end else None


def _genotyped_alts(format_field: str, sample_field: str) -> set[int] | None:
    """The ALT indices (1-based) the first sample's GT names; None when there is no GT field."""
    keys = format_field.split(":")
    if "GT" not in keys:
        return None
    values = sample_field.split(":")
    position = keys.index("GT")
    if position >= len(values):
        return set()
    alleles = values[position].replace("|", "/").split("/")
    return {int(allele) for allele in alleles if allele.isascii() and allele.isdigit() and int(allele) > 0}


def _variant_type(ref: str, alt: str) -> str:
    if len(ref) == len(alt) and sum(left != right for left, right in zip(ref, alt)) == 1:
        return "snp"
    return "indel"


def _parse_variant_sets(text: str, truth: Truth | None, *, contig: str, reference: str,
                        intervals, query: bool):
    error = DeliveryError if query else ValueError
    variants: dict[str, set[tuple]] = {"snp": set(), "indel": set()}
    starts = [start for start, _end in intervals]
    parsed = ignored = ref_mismatch = nonvariant = ungenotyped = 0
    saw_header = False
    for line in text.splitlines():
        if line.startswith("#CHROM"):
            saw_header = True
            continue
        if not line or line.startswith("#"):
            continue
        fields = line.split("\t")
        if len(fields) < 8:
            raise error("VCF contains a record with fewer than 8 fields")
        chrom, position_text, _identifier, ref, alt_field, _qual, filter_value = fields[:7]
        if chrom != contig:
            ignored += 1
            continue
        if query and filter_value not in {"PASS", "."}:
            ignored += 1
            continue
        try:
            position = int(position_text)
        except ValueError as exc:
            raise error(f"invalid VCF position: {position_text[:40]!r}") from exc
        carried = _genotyped_alts(fields[8], fields[9]) if query and len(fields) >= 10 else None
        if carried is not None and not carried:
            nonvariant += 1
            continue
        interval_index = _interval_index(intervals, starts, position)
        if interval_index is None:
            ignored += 1
            continue
        interval_start, interval_end = intervals[interval_index]
        ref = ref.upper()
        ref_start = position - 1
        ref_end = ref_start + len(ref)
        if ref_start < interval_start or ref_end > interval_end:
            ignored += 1
            continue
        mismatch = reference[ref_start:ref_end] != ref
        if mismatch and not query:
            raise ValueError(f"truth REF does not match the reference at {chrom}:{position}")
        if mismatch:
            ref_mismatch += 1
        for number, alt in enumerate(alt_field.upper().split(","), start=1):
            if carried is not None and number not in carried:
                ungenotyped += 1
                continue
            if not alt or alt in {".", "*"} or alt.startswith("<") or "[" in alt or "]" in alt:
                ignored += 1
                continue
            if any(base not in "ACGTN" for base in ref + alt):
                ignored += 1
                continue
            variant_type = _variant_type(ref, alt)
            if mismatch:
                # a call against another sequence: a false positive that can match no truth
                key = (interval_start, interval_end, b"REF-MISMATCH:%d:%s:%s" % (position, ref.encode(), alt.encode()))
            else:
                haplotype = reference[interval_start:ref_start] + alt + reference[ref_end:interval_end]
                key = (interval_start, interval_end, hashlib.sha256(haplotype.encode("ascii")).digest())
            variants[variant_type].add(key)
            parsed += 1
    if not saw_header:
        raise error("VCF is missing the #CHROM header line")
    counts = {"parsed_alleles": parsed, "ignored": ignored,
              "ref_mismatch_records": ref_mismatch, "nonvariant_gt_records": nonvariant,
              "ungenotyped_alts": ungenotyped}
    return variants, counts


def load_truth(data_dir: Path) -> Truth:
    contig, reference = _read_fasta(data_dir / "chr17.fa")
    intervals = _read_bed(data_dir / "eval_region_confident.bed", contig)
    payload = (data_dir / "truth_chr17.vcf.gz").read_bytes()
    with gzip.GzipFile(fileobj=io.BytesIO(payload)) as handle:
        text = handle.read().decode("utf-8")
    variants, _counts = _parse_variant_sets(text, None, contig=contig, reference=reference,
                                            intervals=intervals, query=False)
    if not variants["snp"] or not variants["indel"]:
        raise ValueError("evaluator truth has no confident SNP or INDEL")
    return Truth(contig, reference, intervals, [s for s, _ in intervals], variants)


def _metrics(truth: set[tuple], query: set[tuple]) -> TypeMetrics:
    tp = len(truth & query)
    fp = len(query - truth)
    fn = len(truth - query)
    precision = tp / (tp + fp) if tp + fp else 0.0
    recall = tp / (tp + fn) if tp + fn else 0.0
    f1 = 2 * precision * recall / (precision + recall) if precision + recall else 0.0
    return TypeMetrics(precision, recall, f1, tp, fp, fn)


def score_vcf_text(text: str, truth: Truth):
    """(snp metrics, indel metrics, counts) for a decoded VCF; DeliveryError if unusable."""
    query, counts = _parse_variant_sets(text, truth, contig=truth.contig, reference=truth.reference,
                                        intervals=truth.intervals, query=True)
    return _metrics(truth.variants["snp"], query["snp"]), _metrics(truth.variants["indel"], query["indel"]), counts
