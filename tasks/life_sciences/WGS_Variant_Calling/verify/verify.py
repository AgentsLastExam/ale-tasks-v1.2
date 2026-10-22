"""Apply the v1.1 checkpoints and independently recomputed truth metrics."""

from dataclasses import asdict
from pathlib import Path
import re
from ale_verify import write
from scoring import (
    MAX_COMPRESSED_VCF_BYTES,
    score_vcf_bytes,
    validate_summary_csv,
    validate_tabix_index,
)

OUTPUT = Path("/home/user/WGS_Variant_Calling/base/output")
REFERENCE = Path("assets/reference")


def read(name: str) -> bytes:
    try:
        return (OUTPUT / name).read_bytes()
    except OSError:
        return b''


def parse_mapping_rate(flagstat_text: str) -> float | None:
    for line in flagstat_text.splitlines():
        if 'mapped (' in line and 'primary' not in line:
            match = re.search(r'\(([\d.]+)%', line)
            if match:
                return float(match.group(1))
    return None


def parse_duplication_rate(metrics_text: str) -> float | None:
    lines = [line for line in metrics_text.strip().splitlines() if line.strip()]
    for idx, line in enumerate(lines):
        if line.startswith('LIBRARY') and idx + 1 < len(lines):
            headers = line.split('\t')
            values = lines[idx + 1].split('\t')
            try:
                return float(values[headers.index('PERCENT_DUPLICATION')]) * 100
            except (ValueError, IndexError):
                continue
        if line.lower().startswith('percent_duplication'):
            try:
                return float(line.split()[-1]) * 100
            except ValueError:
                continue
    read_total = None
    dup_total = None
    for line in lines:
        if line.startswith('READ:'):
            try:
                read_total = int(line.split(':')[-1])
            except ValueError:
                pass
        elif line.startswith('DUPLICATE TOTAL:'):
            try:
                dup_total = int(line.split(':')[-1])
            except ValueError:
                pass
    if read_total and dup_total is not None:
        return dup_total / read_total * 100
    return None


def main() -> None:
    result = 0.0
    checkpoints = {}
    qc = [
        read(name)
        for name in ("region_R1_fastqc.html", "region_R2_fastqc.html", "multiqc_report.html")
    ]
    checkpoints["qc"] = all((data and len(data) >= 100 for data in qc))
    try:
        rate = parse_mapping_rate(read("flagstat.txt").decode())
        checkpoints["mapping"] = rate is not None and rate >= 95.0
    except Exception:
        checkpoints["mapping"] = False
    try:
        rate = parse_duplication_rate(read("duplication_metrics.txt").decode())
        checkpoints["duplicates"] = rate is not None and rate <= 20.0
    except Exception:
        checkpoints["duplicates"] = False
    vcf = read("variants.filtered.vcf.gz")
    checkpoints["vcf_format"] = bool(
        vcf
        and len(vcf) > 50
        and (len(vcf) <= MAX_COMPRESSED_VCF_BYTES)
        and validate_tabix_index(read("variants.filtered.vcf.gz.tbi"))
        and validate_summary_csv(read("rtg_summary.csv"))
    )
    for passed in checkpoints.values():
        if passed:
            result += 0.1
    report = None
    if vcf:
        report = score_vcf_bytes(vcf, REFERENCE)
        for value, threshold in (
            (report.snp.f1, 0.99),
            (report.snp.precision, 0.99),
            (report.snp.recall, 0.99),
            (report.indel.f1, 0.94),
            (report.indel.precision, 0.97),
            (report.indel.recall, 0.91),
        ):
            if value >= threshold:
                result += 0.1
    verification = {}
    verification["v1_1_score"] = {
        "score": result,
        "raw_value": {
            "score": result,
            "checkpoints": checkpoints,
            "report": asdict(report) if report is not None else None,
        },
    }
    verification["overall"] = verification["v1_1_score"]["score"]
    write(verification)


if __name__ == "__main__":
    main()
