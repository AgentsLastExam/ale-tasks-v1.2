#!/usr/bin/env bash
# Reference solution, run live from the inputs as an agent would, offline, on 4 threads:
# FastQC on both mates; BWA-MEM to a working copy of chr17; samtools name sort, fixmate -m,
# coordinate sort, markdup (duplicates marked) and index; flagstat; Picard-style metrics converted
# from the markdup counts; bcftools mpileup (defaults, AD/DP) | call -mv | norm -m-any, hard
# filter QUAL >= 20, tabix index; an NA summary; MultiQC over the reports.
set -euo pipefail
base=/media/user/data/agenthle/life_sciences/WGS_Variant_Calling/base
in=$base/input
out=$base/output
work=$(mktemp -d "$HOME/wgs-work.XXXXXX")
cd "$work"

fastqc -q -t 2 -o "$out" "$in/region_R1.fastq.gz" "$in/region_R2.fastq.gz"

cp "$in/chr17.fa" ref.fa
samtools faidx ref.fa
bwa index ref.fa 2> bwa_index.log
bwa mem -t 4 -R '@RG\tID:HG002\tSM:HG002\tLB:HG002\tPL:ILLUMINA' ref.fa \
    "$in/region_R1.fastq.gz" "$in/region_R2.fastq.gz" 2> bwa_mem.log \
    | samtools sort -n -@ 2 -o name.bam -
samtools fixmate -m -@ 2 name.bam fixmate.bam
samtools sort -@ 2 -o sorted.bam fixmate.bam
samtools markdup -@ 2 -s -f markdup.txt sorted.bam "$out/region.markdup.bam" 2> markdup.log
samtools index "$out/region.markdup.bam"
samtools flagstat "$out/region.markdup.bam" > "$out/flagstat.txt"

# Picard DuplicationMetrics columns from samtools markdup's read counts (pairs = reads / 2).
python - markdup.txt "$out/flagstat.txt" > "$out/duplication_metrics.txt" <<'PY'
import re, sys
stats = {k: int(v) for k, v in re.findall(r"^([A-Z_ ]+): (\d+)$", open(sys.argv[1]).read(), re.M)}
flag = {m.group(3): int(m.group(1)) for m in re.finditer(r"^(\d+) \+ (\d+) (.+?)(?: \(.*)?$", open(sys.argv[2]).read(), re.M)}
single, pairs = stats["SINGLE"], stats["PAIRED"] // 2
dup_single, dup_pairs = stats["DUPLICATE SINGLE"], stats["DUPLICATE PAIR"] // 2
fraction = (dup_single + 2 * dup_pairs) / (single + 2 * pairs)
print("# Picard-style metrics converted from samtools markdup -s counts (samtools 1.13), not Picard.")
print("## METRICS CLASS\tpicard.sam.DuplicationMetrics")
print("\t".join(["LIBRARY", "UNPAIRED_READS_EXAMINED", "READ_PAIRS_EXAMINED", "SECONDARY_OR_SUPPLEMENTARY_RDS",
                 "UNMAPPED_READS", "UNPAIRED_READ_DUPLICATES", "READ_PAIR_DUPLICATES",
                 "READ_PAIR_OPTICAL_DUPLICATES", "PERCENT_DUPLICATION", "ESTIMATED_LIBRARY_SIZE"]))
print("\t".join(map(str, ["HG002", single, pairs, flag["secondary"] + flag["supplementary"],
                          flag["primary"] - flag["primary mapped"], dup_single, dup_pairs,
                          stats["DUPLICATE PAIR OPTICAL"] // 2, f"{fraction:.6f}",
                          stats.get("ESTIMATED_LIBRARY_SIZE", "")])))
PY

bcftools mpileup -Ou -f ref.fa -a FORMAT/AD,FORMAT/DP "$out/region.markdup.bam" 2> mpileup.log \
    | bcftools call -mv -Ob -o raw.bcf
bcftools norm -f ref.fa -m -any -Ob -o norm.bcf raw.bcf 2> norm.log
bcftools view -e 'QUAL<20' -Oz -o "$out/variants.filtered.vcf.gz" norm.bcf
bcftools index -t -f "$out/variants.filtered.vcf.gz"
printf 'Type,Precision,Sensitivity,F_measure\nSNP,NA,NA,NA\nINDEL,NA,NA,NA\n' > "$out/rtg_summary.csv"

multiqc -q -f --cl-config 'no_version_check: true' -o "$out" -n multiqc_report.html \
    "$out/region_R1_fastqc.zip" "$out/region_R2_fastqc.zip" "$out/flagstat.txt" "$out/duplication_metrics.txt"
cd /
rm -rf "$work"
