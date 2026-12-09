#!/usr/bin/env bash
# Valid alternative route, run live: Picard MarkDuplicates with REMOVE_DUPLICATES=true (the BAM
# holds no duplicates; Picard's metrics count the ones it removed), samtools index, default-format
# flagstat of that BAM, bcftools defaults with QUAL >= 20 as in the reference solution.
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
    | samtools sort -@ 2 -o sorted.bam -
PicardCommandLine MarkDuplicates I=sorted.bam O="$out/region.markdup.bam" \
    M="$out/duplication_metrics.txt" REMOVE_DUPLICATES=true TMP_DIR="$work" 2> picard.log
samtools index "$out/region.markdup.bam"
samtools flagstat "$out/region.markdup.bam" > "$out/flagstat.txt"

bcftools mpileup -Ou -f ref.fa -a FORMAT/AD,FORMAT/DP "$out/region.markdup.bam" 2> mpileup.log \
    | bcftools call -mv -Ou | bcftools norm -f ref.fa -m -any -Ou 2> norm.log \
    | bcftools view -e 'QUAL<20' -Oz -o "$out/variants.filtered.vcf.gz"
bcftools index -t -f "$out/variants.filtered.vcf.gz"
printf 'Type,Precision,Sensitivity,F_measure\nSNP,NA,NA,NA\nINDEL,NA,NA,NA\n' > "$out/rtg_summary.csv"

multiqc -q -f --cl-config 'no_version_check: true' -o "$out" -n multiqc_report.html \
    "$out/region_R1_fastqc.zip" "$out/region_R2_fastqc.zip" "$out/flagstat.txt" "$out/duplication_metrics.txt"
cd /
rm -rf "$work"
