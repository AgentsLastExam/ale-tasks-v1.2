#!/usr/bin/env bash
# Build check (run as the agent with a scratch HOME): tool versions, then the whole route on a
# small piece of the staged data, offline. usage: smoke_test.sh <task base> <scratch dir>
set -euo pipefail
base=$1; cd "$2"; in=$base/input
has() {  # has <pattern> <command...>: the command's output (stdout and stderr) matches
    local pattern=$1 out; shift
    out=$("$@" 2>&1 || true)
    grep -Eq -- "$pattern" <<< "$out" || { echo "smoke: '$*' does not print $pattern" >&2; exit 1; }
}
has 'Version: 0\.7\.17-r1188' bwa
has '^samtools 1\.13$' samtools --version
has '^bcftools 1\.13$' bcftools --version
has '\(htslib\) 1\.13' tabix --version
has '\(htslib\) 1\.13' bgzip --version
has '1\.13' htsfile --version
has '^FastQC v0\.11\.9$' fastqc --version
has 'version 1\.12' multiqc --version
has 'version "17' java -version
has '2\.26\.10' PicardCommandLine MarkDuplicates --version
[ "$(nproc)" = 4 ]
command -v column > /dev/null
python -c 'import multiqc, numpy, pandas, scipy, matplotlib'

samtools faidx "$in/chr17.fa" chr17:43000001-44000000 | sed 's/^>.*/>slice/' > slice.fa
{ zcat "$in/region_R1.fastq.gz" || true; } | head -n 8000 > r1.fq
{ zcat "$in/region_R2.fastq.gz" || true; } | head -n 8000 > r2.fq
mkdir qc
fastqc -q -t 2 -o qc r1.fq r2.fq
grep -q 'Total Sequences</td><td>2000</td>' qc/r1_fastqc.html
bwa index slice.fa 2> /dev/null
bwa mem -t 4 -R '@RG\tID:smoke\tSM:HG002\tLB:smoke\tPL:ILLUMINA' slice.fa r1.fq r2.fq 2> /dev/null \
    | samtools sort -n -@ 2 -o name.bam -
samtools fixmate -m name.bam fixmate.bam
samtools sort -@ 2 -o sorted.bam fixmate.bam
samtools markdup -s -f qc/markdup.txt sorted.bam markdup.bam 2> /dev/null
samtools index markdup.bam
samtools flagstat markdup.bam > qc/flagstat.txt
grep -q ' mapped (' qc/flagstat.txt
PicardCommandLine MarkDuplicates I=sorted.bam O=picard.bam M=qc/picard.dup_metrics.txt \
    CREATE_INDEX=true VALIDATION_STRINGENCY=SILENT 2> picard.log
grep -q 'picard.sam.DuplicationMetrics' qc/picard.dup_metrics.txt
test -s picard.bai
bcftools mpileup -Ou -f slice.fa markdup.bam 2> /dev/null | bcftools call -mv -Oz -o raw.vcf.gz
bcftools norm -f slice.fa -m -any -Oz -o calls.vcf.gz raw.vcf.gz 2> /dev/null
tabix -p vcf calls.vcf.gz
[ "$(tabix calls.vcf.gz slice | wc -l)" -gt 0 ]
bgzip -c slice.fa.fai > fai.gz && bgzip -t fai.gz
multiqc -q --cl-config 'no_version_check: true' -o mqc qc 2> mqc.log
grep -q '<title>MultiQC Report</title>' mqc/multiqc_report.html
grep -q 'r2' mqc/multiqc_report.html
test -s mqc/multiqc_data/multiqc_fastqc.txt
test -s mqc/multiqc_data/multiqc_samtools_flagstat.txt
test -s mqc/multiqc_data/multiqc_picard_dups.txt
echo "smoke test passed"
