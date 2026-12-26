#!/usr/bin/env Rscript
# Reference solution: the SAP deliverables for the NSCLC three-look trial, computed from
# input/protocol.json with gsDesign under the conventions task_instructions.md defines.
# It also writes itself as output/analysis.R.
#
# Declared conventions (environment variables, for the calibration cases built from this script):
#   SAP_EVENT_BASIS  protocol_target (default) | repowered
#   SAP_FOLLOW_UP    total_duration (default)  | after_last_enrolment
#   SAP_CP           design_hr (default)       | current_trend
#   SAP_BASE         the task folder (default: the Task's)
EVENT_BASIS <- Sys.getenv("SAP_EVENT_BASIS", "protocol_target")
FOLLOW_UP   <- Sys.getenv("SAP_FOLLOW_UP", "total_duration")
CP_ASSUME   <- Sys.getenv("SAP_CP", "design_hr")
base <- Sys.getenv("SAP_BASE", "/media/user/data/agenthle/health_medicine/healthcare_sap_group_sequential_nsclc/base")
stopifnot(EVENT_BASIS %in% c("protocol_target", "repowered"),
          FOLLOW_UP %in% c("total_duration", "after_last_enrolment"),
          CP_ASSUME %in% c("design_hr", "current_trend"))

suppressPackageStartupMessages({ library(jsonlite); library(gsDesign); library(ggplot2) })
proto <- fromJSON(file.path(base, "input", "protocol.json"))
out <- file.path(base, "output")
dir.create(out, showWarnings = FALSE, recursive = TRUE)

pe <- proto$primary_endpoint
hr <- pe$target_hazard_ratio; alpha <- pe$alpha_one_sided; pw <- pe$power; d_prot <- pe$target_events
t <- proto$interim_analyses$info_fractions; k <- length(t)
cp_min <- as.numeric(sub(".*conditional_power < ([0-9.]+).*", "\\1", proto$interim_analyses$futility$rule))
lamC <- log(2) / pe$control_median_months; lamE <- hr * lamC
rate <- proto$enrollment_rate_per_month; fu <- proto$follow_up_months
sec <- proto$secondary_endpoints; m <- length(sec$names); fw <- sec$familywise_alpha
n_sub <- length(proto$subgroups$groups)

# ---- 1. Schoenfeld fixed-design deaths --------------------------------------------------
za <- qnorm(1 - alpha); zb <- qnorm(pw)
d_fix <- 4 * (za + zb)^2 / log(hr)^2

# ---- 2. Lan-DeMets O'Brien-Fleming efficacy boundaries (efficacy only) ---------------------
gs <- gsDesign(k = k, test.type = 1, alpha = alpha, beta = 1 - pw, timing = t[-k], sfu = sfLDOF)
b <- gs$upper$bound
cum_alpha <- sfLDOF(alpha, t)$spend

# ---- 3. Binding look-1 futility at conditional power cp_min ----------------------------------
drift <- function(h, d) log(1 / h) * sqrt(d / 4)                 # E[Z] at full information
cp_final <- function(z, theta) 1 - pnorm((b[k] - z * sqrt(t[1]) - theta * (1 - t[1])) / sqrt(1 - t[1]))
futility_for <- function(d) {
  theta <- function(z) if (CP_ASSUME == "design_hr") drift(hr, d) else z / sqrt(t[1])
  uniroot(function(z) cp_final(z, theta(z)) - cp_min, c(-10, 10), tol = 1e-10)$root
}

# ---- 4. Power with the binding futility rule ---------------------------------------------
crossing <- function(h, d, f1) gsProbability(k = k, theta = log(1 / h) / 2, n.I = d * t,
                                             a = c(max(f1, -20), rep(-20, k - 1)), b = b)
power_for <- function(h, d, f1 = futility_for(d)) sum(crossing(h, d, f1)$upper$prob)

# ---- 5./6. Deaths for exactly 80% power, inflation factor, the event basis ------------------
d80 <- uniroot(function(d) power_for(hr, d) - pw, c(d_fix, 3 * d_fix), tol = 1e-9)$root
infl <- d80 / d_fix
D <- if (EVENT_BASIS == "protocol_target") d_prot else ceiling(d80)
f1 <- futility_for(D)
power_D <- power_for(hr, D)
power_D_no_futility <- power_for(hr, D, f1 = -Inf)
type1 <- power_for(1, D)
stop_h0 <- pnorm(f1)
stop_h1 <- pnorm(f1 - drift(hr, D) * sqrt(t[1]))
power_240 <- power_for(hr, d_prot)
power_240_fixed <- pnorm(drift(hr, d_prot) - za)
events <- round(D * t)

# ---- 7. Patients: exponential OS, uniform accrual at `rate`, no dropout ---------------------
p_death <- function(lam, R, fmin) 1 - (exp(-lam * fmin) - exp(-lam * (R + fmin))) / (lam * R)
deaths_by_end <- function(R) {
  fmin <- if (FOLLOW_UP == "total_duration") fu - R else fu
  rate * R / 2 * (p_death(lamC, R, fmin) + p_death(lamE, R, fmin))
}
r_max <- if (FOLLOW_UP == "total_duration") fu - 1e-9 else 20 * fu
max_deaths <- deaths_by_end(r_max)
accrual_for <- function(d) if (max_deaths < d) NA_real_ else
  uniroot(function(R) deaths_by_end(R) - d, c(1e-6, r_max), tol = 1e-10)$root
R_D <- accrual_for(D)
if (is.na(R_D)) stop("the ", FOLLOW_UP, " convention cannot produce ", D, " deaths")
per_arm <- ceiling(rate * R_D / 2); total <- 2 * per_arm
R_adj <- accrual_for(d_fix * infl)
adjusted <- if (is.na(R_adj)) NA else 2 * ceiling(rate * R_adj / 2)
min_fu <- if (FOLLOW_UP == "total_duration") fu - R_D else fu

# ---- outputs ---------------------------------------------------------------------------------
write_json(list(
  event_basis = EVENT_BASIS, follow_up_convention = FOLLOW_UP, futility_cp_assumption = CP_ASSUME,
  method = "log-rank (Schoenfeld); Lan-DeMets O'Brien-Fleming alpha spending; binding look-1 CP futility",
  schoenfeld_events = round(d_fix, 3), inflation_factor = round(infl, 4),
  deaths_for_80pct_power = round(d80, 2), events_required = D,
  power_at_target_hr = round(power_D, 4), power_at_target_hr_without_futility = round(power_D_no_futility, 4),
  type_one_error_with_binding_futility = round(type1, 5),
  per_arm_n = per_arm, total_n = total, adjusted_total_n = adjusted,
  accrual_months = round(R_D, 2), minimum_follow_up_months = round(min_fu, 2),
  assumptions = list(control_median_months = pe$control_median_months, hazard_ratio = hr,
                     enrollment_rate_per_month = rate, follow_up_months = fu, dropout = 0)),
  file.path(out, "sample_size.json"), auto_unbox = TRUE, pretty = TRUE, digits = NA, na = "null")

bd <- data.frame(look = seq_len(k), info_fraction = t, events_at_look = events,
                 efficacy_z_boundary = round(b, 4),
                 futility_z_boundary = c(sprintf("%.4f", f1), rep("NA", k - 1)),
                 efficacy_p_boundary = signif(pnorm(-b), 4),
                 cumulative_alpha_spent = signif(cum_alpha, 4),
                 hr_at_efficacy_boundary = round(exp(-b * 2 / sqrt(events)), 4))
write.csv(bd, file.path(out, "boundaries.csv"), row.names = FALSE, quote = FALSE)

hoch <- lapply(seq_len(m), function(i) list(rank = i, alpha = round(fw / (m - i + 1), 6)))
write_json(list(
  gate = sprintf("PFS, ORR and DOR are tested only if OS (the primary endpoint) is significant at its group-sequential efficacy boundary (overall one-sided alpha %s).", alpha),
  secondary_endpoints = sec$names, method = "Hochberg step-up", familywise_alpha = fw,
  ordering = "rank 1 = smallest of the three secondary p-values; p(i) is compared with alpha / (m - i + 1), from the largest p-value down",
  hochberg_critical_values = hoch,
  subgroup_factors = proto$subgroups$groups, subgroup_bonferroni_alpha = alpha / n_sub),
  file.path(out, "multiple_testing.json"), auto_unbox = TRUE, pretty = TRUE, digits = NA)

hrs <- c(0.55, 0.60, 0.65, 0.70, 0.73, 0.75, 0.80, 0.85, 0.90, 0.95, 1.00)
pc <- data.frame(hazard_ratio = hrs, power = round(sapply(hrs, power_for, d = D, f1 = f1), 4),
                 power_without_futility = round(sapply(hrs, power_for, d = D, f1 = -Inf), 4))
write.csv(pc, file.path(out, "power_curve.csv"), row.names = FALSE, quote = FALSE)

p1 <- ggplot(pc, aes(hazard_ratio, power)) + geom_line(colour = "firebrick") + geom_point(colour = "firebrick") +
  geom_vline(xintercept = hr, linetype = "dashed") + geom_hline(yintercept = pw, linetype = "dotted") +
  scale_y_continuous(limits = c(0, 1)) + theme_bw() +
  labs(x = "True hazard ratio (experimental / control)", y = "Probability of rejecting H0",
       title = sprintf("Power of the three-look OS design (%d deaths, binding look-1 futility)", D))
ggsave(file.path(out, "power_curve.png"), p1, width = 8, height = 5.5, dpi = 150)
bp <- data.frame(deaths = events, z = b)
p2 <- ggplot(bp, aes(deaths, z)) + geom_line(colour = "firebrick") + geom_point(colour = "firebrick", size = 2.5) +
  annotate("point", x = events[1], y = f1, colour = "steelblue", shape = 17, size = 3.5) +
  annotate("text", x = events[1], y = f1, label = sprintf("  futility %.3f", f1), hjust = 0, colour = "steelblue") +
  geom_text(aes(label = sprintf("%.3f", z)), vjust = -1, colour = "firebrick") +
  scale_y_continuous(limits = c(min(-0.5, f1 - 0.5), 3.5)) + theme_bw() +
  labs(x = "Deaths at analysis", y = "Z boundary", title = "Lan-DeMets O'Brien-Fleming efficacy and binding look-1 futility boundaries")
ggsave(file.path(out, "boundary_plot.png"), p2, width = 8, height = 5.5, dpi = 150)

# ---- the script itself is the deliverable analysis.R --------------------------------------------
me <- sub("^--file=", "", grep("^--file=", commandArgs(FALSE), value = TRUE))
if (length(me) == 1 && normalizePath(me) != normalizePath(file.path(out, "analysis.R"), mustWork = FALSE))
  invisible(file.copy(me, file.path(out, "analysis.R"), overwrite = TRUE))

# ---- SAP.md ------------------------------------------------------------------------------------
f2 <- function(x) sprintf("%.2f", x); f3 <- function(x) sprintf("%.3f", x); f4 <- function(x) sprintf("%.4f", x)
pct <- function(x) sprintf("%.1f%%", 100 * x)
basis_text <- if (EVENT_BASIS == "protocol_target") sprintf(
  "This SAP keeps the protocol's %d deaths for the final analysis and states the power honestly: %s at HR %s (a fixed design with %d deaths would have %s). It does not claim the protocol's %s power.%s",
  d_prot, pct(power_D), hr, d_prot, pct(power_240_fixed), pct(pw),
  if (FOLLOW_UP == "total_duration") sprintf(" Under the follow-up convention used here (36 months from the first enrolment at %s patients per month) at most %.0f deaths can occur, so the %.1f deaths that 80%% power needs cannot be reached within the protocol's timelines.", rate, max_deaths, d80) else "") else sprintf(
  "This SAP amends the number of deaths so that the design keeps the protocol's %s power: the final analysis is at %d deaths (the smallest whole number with at least %s power for these boundaries and the binding futility rule), which gives %s power at HR %s.",
  pct(pw), D, pct(pw), pct(power_D), hr)
cp_text <- if (CP_ASSUME == "design_hr") sprintf(
  "the design hazard ratio %s, i.e. a drift of ln(1/%s) x sqrt(%d/4) = %s for the final Z", hr, hr, D, f3(drift(hr, D))) else
  "the current trend, i.e. the drift estimated from the observed look-1 statistic, Z1 / sqrt(0.5)"
row <- function(i) sprintf("| %d | %s | %d | %s | %s | %s | %s |", i, t[i], events[i], f4(b[i]), signif(pnorm(-b[i]), 4),
                           signif(cum_alpha[i], 4), if (i == 1) f4(f1) else "NA")
curve_rows <- paste(sprintf("| %s | %s |", f2(pc$hazard_ratio), f4(pc$power)), collapse = "\n")
sap <- c(
"# Statistical Analysis Plan: Phase III pembrolizumab + chemotherapy vs chemotherapy in advanced NSCLC", "",
"## 1. Study design and objectives", "",
sprintf("%s. Design: %s. Population: %s. The primary endpoint is overall survival (OS); the secondary endpoints are %s. The primary hypothesis is H0: HR = 1 against the one-sided alternative HR < 1, tested with the log-rank test at one-sided alpha %s.",
        proto$title, proto$design, proto$population, paste(sec$names, collapse = ", "), alpha), "",
"## 2. Design conventions", "",
sprintf("- Event basis: `%s`. Follow-up convention: `%s`. Conditional-power assumption for futility: `%s`.", EVENT_BASIS, FOLLOW_UP, CP_ASSUME),
sprintf("- OS is exponential with a control median of %s months (hazard %s per month) and hazard %s per month in the experimental arm (HR %s); 1:1 allocation; uniform enrolment at %s patients per month; no dropout.",
        pe$control_median_months, f4(lamC), f4(lamE), hr, rate),
sprintf("- %s", if (FOLLOW_UP == "total_duration") sprintf("`follow_up_months` = %s is the total study duration from the first enrolment, so the minimum follow-up is %s months minus the enrolment period.", fu, fu)
                else sprintf("Every patient is followed at least %s months after the last enrolment.", fu)), "",
"## 3. Sample size and power", "",
sprintf("- Schoenfeld fixed-design requirement: 4 (z_0.975 + z_0.80)^2 / ln(%s)^2 = %s deaths for %s power at one-sided alpha %s.", hr, f2(d_fix), pct(pw), alpha),
sprintf("- The protocol's target of %d deaths is below that requirement: with the three-look design and the binding futility rule, %d deaths give %s power at HR %s, not %s.", d_prot, d_prot, pct(power_240), hr, pct(pw)),
sprintf("- Inflation factor: the three-look design with the binding look-1 futility rule needs %s deaths for exactly %s power, an inflation factor of %s over the fixed design (efficacy boundaries alone: %s).",
        f2(d80), pct(pw), f4(infl), f4(max(gs$n.I))),
sprintf("- %s", basis_text),
sprintf("- Deaths at the final analysis: **%d**; power at HR %s: **%s** (%s without the futility rule).", D, hr, f4(power_D), f4(power_D_no_futility)),
sprintf("- Patients: %s patients enrolled over %s months (minimum follow-up %s months) give %d expected deaths by the end of follow-up; rounded up to whole patients per arm, the trial enrols %d (%d per arm).",
        f2(rate * R_D), f2(R_D), f2(min_fu), D, total, per_arm),
sprintf("- Adjusted total sample size (patients for %s x %s = %s deaths): %s.", f2(d_fix), f4(infl), f2(d_fix * infl),
        if (is.na(adjusted)) sprintf("not reachable, because this convention allows at most %.0f deaths", max_deaths) else sprintf("%d", adjusted)), "",
"## 4. Interim analyses and efficacy boundaries", "",
sprintf("Analyses take place after %s deaths (information fractions %s). Efficacy boundaries use the Lan-DeMets O'Brien-Fleming alpha-spending function alpha(t) = 2 - 2 Phi(z_0.9875 / sqrt(t)) with one-sided alpha %s, computed for the efficacy boundaries alone.",
        paste(events, collapse = ", "), paste(t, collapse = ", "), alpha), "",
"| Look | Information | Deaths | Efficacy Z | Nominal p | Cumulative alpha | Futility Z |", "|---|---|---|---|---|---|---|",
vapply(seq_len(k), row, ""), "",
"## 5. Binding futility at look 1", "",
sprintf("At look 1 the trial stops for futility when the conditional power of crossing the final efficacy boundary (%s) falls below %s, computed under %s. This gives a futility boundary of Z1 < %s. Looks 2 and 3 have no futility boundary (NA). The rule is binding: a trial stopped for futility cannot reject H0 later.",
        f4(b[k]), cp_min, cp_text, f4(f1)),
sprintf("Consequences of the binding rule: it stops %s of trials at look 1 when the true HR is 1 and %s when the true HR is %s. Trials stopped for futility cannot succeed later, so power at HR %s falls from %s (efficacy boundaries alone) to %s. Because the efficacy boundaries are not relaxed for the futility rule, the overall one-sided type I error is %s, below the nominal %s; the design is conservative.",
        pct(stop_h0), pct(stop_h1), hr, hr, f4(power_D_no_futility), f4(power_D), sprintf("%.4f", type1), alpha), "",
"## 6. Multiplicity", "",
sprintf("- Gate: %s are tested only if OS is significant at its group-sequential boundary. Hochberg control assumes valid p-values and independence or suitable dependence satisfying the Simes inequality.", paste(sec$names, collapse = ", ")),
sprintf("- Hochberg step-up procedure for the %d secondary endpoints at familywise alpha %s: order the p-values p(1) <= p(2) <= p(3); critical values by rank are %s. Starting from the largest, if p(3) <= %s all three are rejected; otherwise if p(2) <= %s, the two smallest; otherwise p(1) <= %s rejects only the smallest.",
        m, fw, paste(sprintf("rank %d: %s", seq_len(m), signif(fw / (m - seq_len(m) + 1), 4)), collapse = ", "),
        fw, signif(fw / 2, 4), signif(fw / 3, 4)),
sprintf("- Subgroups (%s) are supportive; each factor is tested at a Bonferroni alpha of %s / %d = %s.", paste(proto$subgroups$groups, collapse = "; "), alpha, n_sub, alpha / n_sub), "",
"## 7. Power curve", "",
sprintf("Power of the design (%d deaths, efficacy boundaries above, binding look-1 futility) by true hazard ratio:", D), "",
"| Hazard ratio | Power |", "|---|---|", curve_rows, "",
"## 8. Deliverables", "",
"- `sample_size.json`: declared conventions, Schoenfeld deaths, inflation factor, deaths, power, patients.",
"- `boundaries.csv` and `boundary_plot.png`: the three looks with efficacy and futility boundaries.",
"- `multiple_testing.json`: the gate, Hochberg critical values by rank and the subgroup alpha.",
"- `power_curve.csv` and `power_curve.png`: power by hazard ratio.",
sprintf("- From the task folder run `SAP_EVENT_BASIS=%s SAP_FOLLOW_UP=%s SAP_CP=%s Rscript output/analysis.R` to regenerate the four data files, both plots and this SAP from `input/protocol.json` (R %s, gsDesign %s, ggplot2 %s).",
        EVENT_BASIS, FOLLOW_UP, CP_ASSUME,
        paste(R.version$major, R.version$minor, sep = "."), packageVersion("gsDesign"), packageVersion("ggplot2")))
writeLines(sap, file.path(out, "SAP.md"))
cat(sprintf("basis=%s fu=%s cp=%s D=%d f1=%.4f power=%.4f IF=%.4f d80=%.2f N=%d adj=%s\n",
            EVENT_BASIS, FOLLOW_UP, CP_ASSUME, D, f1, power_D, infl, d80, total, adjusted))
