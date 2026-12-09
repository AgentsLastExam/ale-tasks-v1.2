# Build check, run as the agent account with a scratch HOME. usage: Rscript smoke_test.R <task dir> <scratch dir>
args <- commandArgs(trailingOnly = TRUE)
base <- args[1]
scratch <- args[2]
suppressPackageStartupMessages({
  library(survival); library(survminer); library(ggplot2); library(jsonlite)
  library(data.table); library(dplyr); library(readr)
})
stopifnot(getDTthreads() == 4)
fit <- coxph(Surv(time, status) ~ age + sex, data = lung)
zph <- cox.zph(fit)
stopifnot(all(c("age", "sex", "GLOBAL") %in% rownames(zph$table)))
km <- survfit(Surv(time, status) ~ sex, data = lung)
plot <- ggsurvplot(km, data = lung, risk.table = TRUE, pval = TRUE)
png(file.path(scratch, "km.png"), width = 1200, height = 900, res = 120, type = "cairo")
print(plot)
invisible(dev.off())
ggsave(file.path(scratch, "km_ggsave.png"), plot$plot, width = 6, height = 4, dpi = 100)
gdc <- file.path(base, "input", "gdc_dr46")
hits <- fromJSON(file.path(gdc, "files_star_counts.json"), simplifyVector = FALSE)$data$hits
path <- file.path(gdc, "star_counts", hits[[1]]$file_id, hits[[1]]$file_name)
counts <- fread(path, skip = "gene_id")
stopifnot(nrow(counts) == 60664, "tpm_unstranded" %in% names(counts))
counts2 <- read_tsv(path, comment = "#", show_col_types = FALSE)
stopifnot(nrow(counts2) == 60664)
kras <- counts %>% filter(startsWith(gene_id, "ENSG00000133703."))
cases <- fromJSON(file.path(gdc, "cases_clinical.json"), simplifyVector = FALSE)$data$hits
stopifnot(length(cases) == 585, nrow(kras) == 1)
cat("smoke ok:", R.version.string, "KRAS", kras$gene_id, "tpm", kras$tpm_unstranded,
    "zph rows", paste(rownames(zph$table), collapse = ","), "\n")
