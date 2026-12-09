# Writes assets/expected_stats.json, the statistics the scorer compares with: computed from the
# reference cohort (assets/reference_cohort.csv, v1.1's frozen 486-patient cohort) with the
# survival package of this Task's image (R 4.5.3, survival 3.8-6), for both Efron (R's default)
# and Breslow ties. Not run by the verifier; kept to show where the numbers come from.
# usage (in the Task image): Rscript make_expected.R assets/reference_cohort.csv assets/expected_stats.json
suppressPackageStartupMessages({ library(survival); library(jsonlite) })
args <- commandArgs(trailingOnly = TRUE)
cohort <- read.csv(args[1], stringsAsFactors = FALSE)
model <- data.frame(time_days = cohort$time_days, status = cohort$status,
                    kras_group = factor(cohort$kras_group, levels = c("low", "high")),
                    age_at_diagnosis_years = cohort$age_at_diagnosis_years,
                    stage_group = factor(cohort$stage_group, levels = c("early", "advanced")))
log_rank <- survdiff(Surv(time_days, status) ~ kras_group, data = model)
terms <- c(kras_group_high = "kras_grouphigh", age_at_diagnosis_years = "age_at_diagnosis_years",
           stage_group_advanced = "stage_groupadvanced")
ph_terms <- c(kras_group_high = "kras_group", age_at_diagnosis_years = "age_at_diagnosis_years",
              stage_group_advanced = "stage_group")
cox <- list(); ph <- list()
for (ties in c("efron", "breslow")) {
  fit <- coxph(Surv(time_days, status) ~ kras_group + age_at_diagnosis_years + stage_group,
               data = model, ties = ties)
  s <- summary(fit)
  zph <- cox.zph(fit)
  cox[[ties]] <- lapply(terms, function(t) list(
    hazard_ratio = s$conf.int[t, "exp(coef)"], ci_lower_95 = s$conf.int[t, "lower .95"],
    ci_upper_95 = s$conf.int[t, "upper .95"], p_value = s$coefficients[t, "Pr(>|z|)"]))
  ph[[ties]] <- lapply(ph_terms, function(t) list(test_statistic = zph$table[t, "chisq"],
                                                  p_value = zph$table[t, "p"]))
}
median_kras <- median(cohort$kras_expression_selected)
expected <- list(
  source = sprintf("%s; survival %s; computed from the reference cohort", R.version.string,
                   format(packageVersion("survival"))),
  cohort_summary = list(n_patients = nrow(cohort), n_events = sum(cohort$status),
                        n_kras_high = sum(cohort$kras_group == "high"),
                        n_kras_low = sum(cohort$kras_group == "low"),
                        median_kras_expression = median_kras),
  log_rank = list(test_statistic = unname(log_rank$chisq),
                  p_value = pchisq(unname(log_rank$chisq), df = 1, lower.tail = FALSE)),
  cox = cox,
  ph_test = ph)
stopifnot(all(ifelse(cohort$kras_expression_selected >= median_kras, "high", "low") == cohort$kras_group))
write_json(expected, args[2], auto_unbox = TRUE, digits = NA, pretty = TRUE)
