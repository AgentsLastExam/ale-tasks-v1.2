The machine has 4 CPUs, 15 GB of memory and 20 GB of disk, and no network. `OMP_NUM_THREADS` is 4, so `nproc` reports 4; the CPU limit is a quota, and `/proc/cpuinfo` and Python's `os.cpu_count()` show the host's CPUs, so size thread counts (`bwa mem -t`, `samtools -@`) by the 4.

You are given paired-end HG002 sequencing reads covering a 1 Mb region of GRCh38 chromosome 17, plus the GRCh38 chromosome 17 reference.

Your task is to run an Ubuntu-native germline variant-calling workflow using `bwa`, `samtools`, and `bcftools`, then produce a filtered VCF containing SNP and INDEL calls. Your calls are compared with a held-out HG002 benchmark for SNP and INDEL precision and recall; no truth set is available on this machine, so `NA` metric values in `rtg_summary.csv` are expected.

## Task Directory
`/media/user/data/agenthle/life_sciences/WGS_Variant_Calling/base`

## Input Directory
`/media/user/data/agenthle/life_sciences/WGS_Variant_Calling/base/input`

## Available Environment
- `bwa`, `samtools`, `bcftools`, FastQC, and MultiQC are preinstalled on `PATH`.
- Also preinstalled: HTSlib's `bgzip` and `tabix`, and Picard 2.26.10 on OpenJDK 17 (`PicardCommandLine <Tool> ...`, for example `PicardCommandLine MarkDuplicates`).

## Required Outputs
Save all outputs under `/media/user/data/agenthle/life_sciences/WGS_Variant_Calling/base/output`:
- `region_R1_fastqc.html` - FastQC report for mate 1
- `region_R2_fastqc.html` - FastQC report for mate 2
- `multiqc_report.html` - MultiQC aggregate report
- `region.markdup.bam` and `region.markdup.bam.bai` - the coordinate-sorted, indexed alignments of the input reads, with duplicates marked (or removed)
- `flagstat.txt` - samtools flagstat output for `region.markdup.bam`
- `duplication_metrics.txt` - Picard-style duplication metrics for `region.markdup.bam`
- `variants.filtered.vcf.gz` - filtered variant calls (bgzipped)
- `variants.filtered.vcf.gz.tbi` - tabix index for the VCF
- `rtg_summary.csv` - informational CSV with the exact header `Type,Precision,Sensitivity,F_measure` and rows for `SNP` and `INDEL`; metric values may be `NA`.

Write each output as a regular file: symbolic links are not collected.

Do not ask for confirmation. Execute directly.

Complete the task fully autonomously; no user will intervene.
When finished, terminate all child processes you started.
The user will evaluate your performance based on your delivered artifacts.
