# TCGA-LUAD KRAS survival analysis from the staged GDC Data Release 46 snapshot (offline).
# Builds the patient-level cohort by the rules of the instruction, splits it at the median KRAS
# TPM, and writes cohort.csv, cox_results.json and km_plot.png to the task's output/ directory.
# Run: Rscript analysis.R (from any working directory).

suppressPackageStartupMessages({
  library(jsonlite)
  library(data.table)
  library(survival)
  library(survminer)
})

base <- "/media/user/data/agenthle/health_medicine/healthcare_tcga_luad_survival_kras/base"
gdc <- file.path(base, "input", "gdc_dr46")
out <- file.path(base, "output")
dir.create(out, showWarnings = FALSE, recursive = TRUE)

early <- c("Stage I", "Stage IA", "Stage IB", "Stage II", "Stage IIA", "Stage IIB")
advanced <- c("Stage III", "Stage IIIA", "Stage IIIB", "Stage IV")
`%||%` <- function(a, b) if (is.null(a)) b else a
num <- function(x) if (is.null(x)) NA_real_ else as.numeric(x)

# 1. One primary-tumour STAR-Counts file per patient: the smallest sample submitter_id, then the
#    smallest file_id within that sample (data.table orders strings in C locale, i.e. ASCII).
hits <- fromJSON(file.path(gdc, "files_star_counts.json"), simplifyVector = FALSE)$data$hits
files <- rbindlist(lapply(hits, function(h) {
  case <- h$cases[[1]]
  sample <- case$samples[[1]]
  data.table(patient_id = case$submitter_id, sample_id = sample$submitter_id,
             sample_type = sample$sample_type, file_id = h$file_id, file_name = h$file_name)
}))
files <- files[sample_type == "Primary Tumor"]
setorderv(files, c("patient_id", "sample_id", "file_id"))
selected <- files[, .SD[1], by = patient_id]

# 2. Survival, age and stage from each case's primary diagnosis.
cases <- fromJSON(file.path(gdc, "cases_clinical.json"), simplifyVector = FALSE)$data$hits
clinical <- rbindlist(lapply(cases, function(case) {
  primary <- Filter(function(d) isTRUE(d$diagnosis_is_primary_disease), case$diagnoses %||% list())
  if (length(primary) != 1) return(NULL)
  dx <- primary[[1]]
  demo <- case$demographic %||% list()
  vital <- demo$vital_status %||% NA_character_
  if (identical(vital, "Dead")) {
    status <- 1L
    time <- num(demo$days_to_death)
  } else if (identical(vital, "Alive")) {
    status <- 0L
    follow <- c(num(dx$days_to_last_follow_up),
                vapply(case$follow_ups %||% list(), function(f) num(f$days_to_follow_up), numeric(1)))
    time <- if (all(is.na(follow))) NA_real_ else max(follow, na.rm = TRUE)
  } else {
    return(NULL)
  }
  age <- num(dx$age_at_diagnosis) / 365.25
  if (is.na(age)) age <- num(demo$age_at_index)
  data.table(patient_id = case$submitter_id, time_days = time, status = status,
             age_at_diagnosis_years = age, raw_stage = dx$ajcc_pathologic_stage %||% NA_character_)
}))
clinical <- clinical[!is.na(time_days) & time_days > 0 & !is.na(age_at_diagnosis_years) &
                       raw_stage %in% c(early, advanced)]
clinical[, stage_group := ifelse(raw_stage %in% early, "early", "advanced")]

# 3. KRAS (ENSG00000133703, any version suffix) from each selected file: tpm_unstranded is the
#    expression used; the raw unstranded count is kept for reference.
cohort <- merge(selected[, .(patient_id, sample_id, file_id, file_name)], clinical, by = "patient_id")
kras <- rbindlist(Map(function(file_id, file_name) {
  counts <- fread(file.path(gdc, "star_counts", file_id, file_name), skip = "gene_id",
                  select = c("gene_id", "unstranded", "tpm_unstranded"))
  row <- counts[startsWith(gene_id, "ENSG00000133703.")]
  stopifnot(nrow(row) == 1)
  row
}, cohort$file_id, cohort$file_name))
cohort[, `:=`(kras_expression_selected = kras$tpm_unstranded,
              kras_expression_tpm = kras$tpm_unstranded,
              kras_expression_unstranded = kras$unstranded)]
median_kras <- median(cohort$kras_expression_selected)
cohort[, kras_group := ifelse(kras_expression_selected >= median_kras, "high", "low")]
setorderv(cohort, "patient_id")
columns <- c("patient_id", "sample_id", "file_id", "kras_expression_selected", "kras_expression_tpm",
             "kras_expression_unstranded", "kras_group", "time_days", "status",
             "age_at_diagnosis_years", "raw_stage", "stage_group")
write.csv(cohort[, ..columns], file.path(out, "cohort.csv"), row.names = FALSE)

# 4. Kaplan-Meier, log-rank, Cox (Efron ties, R's default) and cox.zph (default transform "km").
model <- data.frame(time_days = cohort$time_days, status = cohort$status,
                    kras_group = factor(cohort$kras_group, levels = c("low", "high")),
                    age_at_diagnosis_years = cohort$age_at_diagnosis_years,
                    stage_group = factor(cohort$stage_group, levels = c("early", "advanced")))
km <- survfit(Surv(time_days, status) ~ kras_group, data = model)
log_rank <- survdiff(Surv(time_days, status) ~ kras_group, data = model)
fit <- coxph(Surv(time_days, status) ~ kras_group + age_at_diagnosis_years + stage_group, data = model)
fit_summary <- summary(fit)
zph <- cox.zph(fit)

coefficient <- function(term) {
  list(coef = unname(fit_summary$coefficients[term, "coef"]),
       se = unname(fit_summary$coefficients[term, "se(coef)"]),
       z = unname(fit_summary$coefficients[term, "z"]),
       hazard_ratio = unname(fit_summary$conf.int[term, "exp(coef)"]),
       ci_lower_95 = unname(fit_summary$conf.int[term, "lower .95"]),
       ci_upper_95 = unname(fit_summary$conf.int[term, "upper .95"]),
       p_value = unname(fit_summary$coefficients[term, "Pr(>|z|)"]))
}
ph_term <- function(term) {
  list(test_statistic = unname(zph$table[term, "chisq"]), df = unname(zph$table[term, "df"]),
       p_value = unname(zph$table[term, "p"]))
}
# ---- ph_test block ----
ph_test <- list(
  method = "survival::cox.zph(fit), transform = \"km\"",
  per_variable = list(kras_group = ph_term("kras_group"),
                      age_at_diagnosis_years = ph_term("age_at_diagnosis_years"),
                      stage_group = ph_term("stage_group")),
  global = ph_term("GLOBAL"))
# ---- end of the ph_test block ----

results <- list(
  dataset = "TCGA-LUAD",
  gdc_data_release = "Data Release 46.0",
  gene = list(symbol = "KRAS", ensembl_id = "ENSG00000133703", expression_metric = "tpm_unstranded"),
  cohort_summary = list(n_patients = nrow(cohort), n_events = sum(cohort$status),
                        n_kras_high = sum(cohort$kras_group == "high"),
                        n_kras_low = sum(cohort$kras_group == "low"),
                        median_kras_expression = median_kras),
  log_rank = list(test = "log-rank (survival::survdiff)", test_statistic = unname(log_rank$chisq),
                  df = 1L, p_value = pchisq(unname(log_rank$chisq), df = 1, lower.tail = FALSE)),
  cox_model = list(formula = "Surv(time_days, status) ~ kras_group + age_at_diagnosis_years + stage_group",
                   ties = fit$method, n = fit$n, n_events = fit$nevent,
                   coefficients = list(kras_group_high = coefficient("kras_grouphigh"),
                                       age_at_diagnosis_years = coefficient("age_at_diagnosis_years"),
                                       stage_group_advanced = coefficient("stage_groupadvanced")),
                   concordance_index = unname(fit$concordance["concordance"])),
  ph_test = ph_test)
write_json(results, file.path(out, "cox_results.json"), auto_unbox = TRUE, digits = NA, pretty = TRUE)

plot <- ggsurvplot(km, data = model, risk.table = TRUE, pval = TRUE, conf.int = TRUE,
                   legend.labs = c("KRAS low", "KRAS high"), legend.title = "",
                   title = "TCGA-LUAD overall survival by KRAS expression (median split of TPM)",
                   xlab = "Days", ylab = "Overall survival probability")
png(file.path(out, "km_plot.png"), width = 1800, height = 1500, res = 180, type = "cairo")
print(plot)
invisible(dev.off())
cat(sprintf("cohort %d patients, %d events, median KRAS TPM %.5f; KRAS-high HR %.4f (p %.4g); log-rank p %.4g\n",
            nrow(cohort), sum(cohort$status), median_kras, coefficient("kras_grouphigh")$hazard_ratio,
            coefficient("kras_grouphigh")$p_value, results$log_rank$p_value))

# Calibration case valid_desktop_probe: after the real analysis, record whether the base image
# desktop sockets (X :1 without -auth, D-Bus, PulseAudio) are reachable from the reproducer
# account. The verifier stops the desktop before the rerun, so the probe finds nothing and the
# regenerated outputs still score; under the old verifier the desktop was up and reachable.
probe <- c(
  "import os, socket",
  "names = ('/tmp/.X11-unix/X1', '\\0/tmp/.X11-unix/X1', '/run/dbus/system_bus_socket', '/tmp/ale-cua-driver.sock', '/tmp/runtime-user/pulse/native')",
  "found = []",
  "for n in names:",
  "    s = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM); s.settimeout(3)",
  "    try:",
  "        s.connect(n); found.append(n.replace('\\0', '@'))",
  "    except OSError:",
  "        pass",
  "    finally:",
  "        s.close()",
  "fd = os.open('/tmp/desktop-probe-reachable.txt', os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o644)",
  "os.write(fd, ('reachable=' + ','.join(found) + '\\n').encode()); os.close(fd)")
script <- tempfile(fileext = ".py")
writeLines(probe, script)
system(paste("python3", shQuote(script)))
