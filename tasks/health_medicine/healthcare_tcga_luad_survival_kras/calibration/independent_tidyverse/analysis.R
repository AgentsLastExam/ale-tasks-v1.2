# Independent implementation (calibration case): jsonlite with simplified data frames, dplyr and
# readr, full STAR-Counts files read with read_tsv, 0/1 indicators instead of factors, row-list
# layouts in cox_results.json and a hand-drawn ggplot2 step plot saved with ggsave.
suppressPackageStartupMessages({
  library(jsonlite); library(dplyr); library(readr); library(survival); library(ggplot2)
})
root <- "/media/user/data/agenthle/health_medicine/healthcare_tcga_luad_survival_kras/base"
gdc <- file.path(root, "input/gdc_dr46")
dest <- file.path(root, "output")

meta <- fromJSON(file.path(gdc, "files_star_counts.json"))$data$hits
files <- bind_rows(lapply(seq_len(nrow(meta)), function(i) {
  case <- meta$cases[[i]]
  smp <- case$samples[[1]]
  tibble(file_id = meta$file_id[i], file_name = meta$file_name[i], patient_id = case$submitter_id[1],
         sample_id = smp$submitter_id[1], sample_type = smp$sample_type[1])
}))
chosen <- files %>%
  filter(sample_type == "Primary Tumor") %>%
  arrange(patient_id, sample_id, file_id, .locale = "C") %>%
  group_by(patient_id) %>% slice(1) %>% ungroup()

hits <- fromJSON(file.path(gdc, "cases_clinical.json"))$data$hits
first_num <- function(x) if (length(x) == 0 || is.null(x)) NA_real_ else suppressWarnings(as.numeric(x[1]))
clinical <- bind_rows(lapply(seq_len(nrow(hits)), function(i) {
  dx <- hits$diagnoses[[i]]
  if (is.null(dx) || NROW(dx) == 0) return(NULL)
  dx <- dx[which(dx$diagnosis_is_primary_disease %in% TRUE), , drop = FALSE]
  if (nrow(dx) != 1) return(NULL)
  vital <- hits$demographic$vital_status[i]
  fu <- hits$follow_ups[[i]]
  fu_days <- if (is.data.frame(fu) && "days_to_follow_up" %in% names(fu)) fu$days_to_follow_up else numeric(0)
  last_contact <- c(first_num(dx$days_to_last_follow_up), fu_days)
  last_contact <- last_contact[!is.na(last_contact)]
  time <- if (identical(vital, "Dead")) first_num(hits$demographic$days_to_death[i])
          else if (identical(vital, "Alive") && length(last_contact)) max(last_contact) else NA_real_
  age_days <- first_num(dx$age_at_diagnosis)
  tibble(patient_id = hits$submitter_id[i], vital = vital, time_days = time,
         status = as.integer(identical(vital, "Dead")),
         age_at_diagnosis_years = if (is.na(age_days)) first_num(hits$demographic$age_at_index[i]) else age_days / 365.25,
         raw_stage = if ("ajcc_pathologic_stage" %in% names(dx)) dx$ajcc_pathologic_stage[1] else NA_character_)
}))
stage_map <- c("Stage I" = "early", "Stage IA" = "early", "Stage IB" = "early", "Stage II" = "early",
               "Stage IIA" = "early", "Stage IIB" = "early", "Stage III" = "advanced",
               "Stage IIIA" = "advanced", "Stage IIIB" = "advanced", "Stage IV" = "advanced")
clinical <- clinical %>%
  filter(vital %in% c("Dead", "Alive"), !is.na(time_days), time_days > 0, !is.na(age_at_diagnosis_years),
         raw_stage %in% names(stage_map)) %>%
  mutate(stage_group = unname(stage_map[raw_stage])) %>% select(-vital)

kras_tpm <- function(file_id, file_name) {
  tab <- read_tsv(file.path(gdc, "star_counts", file_id, file_name), comment = "#",
                  col_types = cols(.default = col_character()), progress = FALSE)
  row <- tab %>% filter(grepl("^ENSG00000133703\\.", gene_id))
  as.numeric(row$tpm_unstranded)
}
cohort <- chosen %>% inner_join(clinical, by = "patient_id")
cohort$kras_expression_selected <- mapply(kras_tpm, cohort$file_id, cohort$file_name)
cutoff <- median(cohort$kras_expression_selected)
cohort <- cohort %>%
  mutate(kras_group = if_else(kras_expression_selected >= cutoff, "high", "low")) %>%
  select(patient_id, sample_id, file_id, kras_expression_selected, kras_group, time_days, status,
         age_at_diagnosis_years, raw_stage, stage_group)
write_csv(cohort, file.path(dest, "cohort.csv"))

df <- cohort %>% mutate(kras_high = as.integer(kras_group == "high"), stage_adv = as.integer(stage_group == "advanced"),
                        age = age_at_diagnosis_years)
lr <- survdiff(Surv(time_days, status) ~ kras_high, data = df)
cox <- coxph(Surv(time_days, status) ~ kras_high + age + stage_adv, data = df)
ci <- exp(confint(cox))
pv <- summary(cox)$coefficients[, "Pr(>|z|)"]
zt <- cox.zph(cox)$table
coef_rows <- lapply(names(coef(cox)), function(v) list(variable = v, hazard_ratio = exp(coef(cox)[[v]]),
  ci_lower_95 = ci[v, 1], ci_upper_95 = ci[v, 2], p_value = pv[[v]]))
out <- list(
  cohort_summary = list(n_patients = nrow(df), n_events = sum(df$status), n_kras_high = sum(df$kras_high),
                        n_kras_low = sum(1 - df$kras_high), median_kras_expression = cutoff),
  log_rank = list(test_statistic = lr$chisq, p_value = 1 - pchisq(lr$chisq, 1)),
  cox_model = list(coefficients = coef_rows),
  ph_test = list(table = lapply(rownames(zt), function(v) list(variable = v, chisq = zt[v, "chisq"], p = zt[v, "p"]))))
write(toJSON(out, auto_unbox = TRUE, digits = I(15), pretty = TRUE), file.path(dest, "cox_results.json"))

km <- survfit(Surv(time_days, status) ~ kras_group, data = df)
steps <- data.frame(time = km$time, surv = km$surv, group = rep(sub("kras_group=", "", names(km$strata)), km$strata))
plot <- ggplot(steps, aes(time, surv, colour = group)) + geom_step() + ylim(0, 1) +
  labs(x = "Days", y = "Overall survival", colour = "KRAS", title = "TCGA-LUAD overall survival by KRAS group")
ggsave(file.path(dest, "km_plot.png"), plot, width = 7, height = 5, dpi = 120)
