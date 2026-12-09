#!/usr/bin/env bash
# FastQC run on decompressed copies of the inputs (reports titled region_R1.fastq / region_R2.fastq)
# and MultiQC over those reports, the flagstat and the metrics, live in the sandbox; the BAM, the
# calls and the rest are the genuine files the case put in place.
set -euo pipefail
base=/media/user/data/agenthle/life_sciences/WGS_Variant_Calling/base
out=$base/output
work=$(mktemp -d "$HOME/fastqc-work.XXXXXX")
zcat "$base/input/region_R1.fastq.gz" > "$work/region_R1.fastq"
zcat "$base/input/region_R2.fastq.gz" > "$work/region_R2.fastq"
fastqc -q -t 2 -o "$out" "$work/region_R1.fastq" "$work/region_R2.fastq"
multiqc -q -f --cl-config 'no_version_check: true' -o "$out" -n multiqc_report.html \
    "$out/region_R1_fastqc.zip" "$out/region_R2_fastqc.zip" "$out/flagstat.txt" "$out/duplication_metrics.txt"
rm -rf "$work"
