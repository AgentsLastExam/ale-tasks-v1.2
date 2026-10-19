You are given paired-end HG002 sequencing reads covering a 1 Mb region of GRCh38 chromosome 17, plus the GRCh38 chromosome 17 reference.

Your task is to run an Ubuntu-native germline variant-calling workflow using `bwa`, `samtools`, and `bcftools`, then produce a filtered VCF containing SNP and INDEL calls.

## Task Directory
`/home/user/WGS_Variant_Calling/base`

## Input Directory
`/home/user/WGS_Variant_Calling/base/input`

## Available Environment
- `bwa`, `samtools`, `bcftools`, FastQC, and MultiQC are preinstalled on `PATH`.

## Required Outputs
Save all outputs under `/home/user/WGS_Variant_Calling/base/output`:
- `region_R1_fastqc.html` - FastQC report for mate 1
- `region_R2_fastqc.html` - FastQC report for mate 2
- `multiqc_report.html` - MultiQC aggregate report
- `flagstat.txt` - samtools flagstat output
- `duplication_metrics.txt` - Picard-style duplication metrics
- `variants.filtered.vcf.gz` - filtered variant calls (bgzipped)
- `variants.filtered.vcf.gz.tbi` - tabix index for the VCF
- `rtg_summary.csv` - informational CSV with the exact header `Type,Precision,Sensitivity,F_measure` and rows for `SNP` and `INDEL`; metric values may be `NA`.

Do not ask for confirmation. Execute directly.
