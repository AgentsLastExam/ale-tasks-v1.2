The machine has 4 CPUs, 15 GB of memory and 20 GB of disk, and no network. `OMP_NUM_THREADS` is 4, so `nproc` reports 4; the CPU limit is a quota, and `/proc/cpuinfo` and Python's `os.cpu_count()` show the host's CPUs, so size thread counts (`bwa mem -t`, `samtools -@`) by the 4.

You are given paired-end HG002 sequencing reads covering a 1 Mb region of GRCh38 chromosome 17, plus the GRCh38 chromosome 17 reference.

Use the supplied reads and reference to produce germline SNP and INDEL calls in a filtered VCF, with the alignments and reports specified below. You may use `bwa`, `samtools`, `bcftools` or equivalent tools in the offline Ubuntu environment. Choose your own filters; selection may be part of calling or a separate step. Credit depends on the quality and consistency of the delivered files, not the choice of tools or a record of commands.

Use the supplied full `chr17` coordinate system for both alignments and calls, not coordinates relative to the 1 Mb region. The HG002 benchmark is held out; no truth set is available on this machine, so `NA` metric values in `rtg_summary.csv` are expected.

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
- `multiqc_report.html` - MultiQC aggregate with FastQC Total Sequences and %GC for both mates in General Statistics
- `region.markdup.bam` and `region.markdup.bam.bai` (or `region.markdup.bai`) - the coordinate-sorted, indexed alignments of the input reads, with duplicates marked or removed
- `flagstat.txt` - complete report in samtools flagstat format (text, TSV or JSON) for the **final** `region.markdup.bam`, including both duplicate counts
- `duplication_metrics.txt` - Picard-style duplication metrics (unpaired and paired counts, duplication fraction) or native samtools markdup statistics consistent with the final BAM. If duplicates were removed, report the counts from removal, not zero duplicates.
- `variants.filtered.vcf.gz` - nonempty, bgzipped VCF. Every record, including soft-filtered and unscored records, must have an in-bounds position and REF matching the supplied reference (case-insensitive).
- `variants.filtered.vcf.gz.tbi` - tabix index for the VCF
- `rtg_summary.csv` - informational CSV with the exact header `Type,Precision,Sensitivity,F_measure` and one four-field row each for `SNP` and `INDEL`. Use `NA` for unknown metrics; finite numeric values are also accepted. Self-reported values do not determine accuracy credit.

Write each output as a regular file: symbolic links are not collected. Size limits per file: BAM 2 GiB; BAI and HTML 64,000,000 bytes; VCF over 50 and at most 10,000,000 bytes compressed, at most 100,000,000 bytes uncompressed; all other files 1,000,000 bytes.

## Assessment
Four checks are worth 0.1 each: the three QC reports together, flagstat and mapping rate, duplication metrics and rate, and the VCF/index/CSV bundle. Both alignment checks require a usable BAM and matching index, original read names, and primary records for at least 90% of the input reads, counting mates separately. At least 95% of QC-passed records must be mapped for the flagstat check.

Duplicates must be at most 20% of examined reads overall; count a pair as two reads. With marking, the duplicate count must match the flagged primary reads (mapped only or all); with removal, at least that many input reads must be absent. The examined count (minus duplicates if removed) must match the primary mapped count. Count tolerances are 0.5% for duplicates and 0.1% for examined reads, or 10 reads if larger. Report Picard `PERCENT_DUPLICATION` as a fraction consistent with each library row's counts to within 0.0005.

Six further checks compare the submitted calls with the benchmark. Each minimum below is inclusive and independently worth 0.1, using unrounded values. Exceeding one minimum does not offset missing another. A readable call set is scored even if its index or summary fails.

| Type | Precision | Recall (sensitivity) | F1 |
| --- | ---: | ---: | ---: |
| SNP | 0.99 | 0.99 | 0.99 |
| INDEL | 0.97 | 0.91 | 0.94 |

Accuracy is **allele detection**, not genotype or phase concordance. Only records with `FILTER=PASS` or `.` and the full REF span inside one benchmark confident interval count. Hard and soft filtering are both supported. If the first sample has a `GT` field, only ALT indices it names count (`0/0` and `./.` name none); without GT, all listed ALTs are considered. Symbolic, breakend, `*` and other non-ACGTN alleles are ignored. Each distinct allele counts once: equivalent changes within the same interval match when applied individually. A single-base substitution, ignoring shared padding for each ALT, counts as a SNP; other scored changes count as INDELs. An otherwise scored ALT with a mismatching REF is a false positive, independent of bundle validity.

Do not ask for confirmation. Execute directly.

Complete the task fully autonomously; no user will intervene.
When finished, terminate all child processes you started.
The user will evaluate your performance based on your delivered artifacts.
