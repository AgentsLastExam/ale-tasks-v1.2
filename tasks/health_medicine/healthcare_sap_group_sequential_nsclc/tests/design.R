# The verifier's recomputation of one declared design with gsDesign (definitions in
# task_instructions.md, section 2). Reads a request and the protocol, prints JSON.
#
# usage: Rscript --vanilla design.R <request.json> <protocol.json>
# request: futility_cp_assumption, follow_up_convention, event_basis (any may be null),
#          deaths (the bundle's events_required, or null), events_rel_tol (the relative tolerance
#          on deaths under `repowered`) and hazard_ratios (the power-curve rows to evaluate).
# The bundle's deaths set the design only when they pass their own check (the protocol's
# target_events under protocol_target, within events_rel_tol of D80 under repowered); otherwise
# the declared basis's own value is used (target_events, or the smallest whole number >= D80).
# Without a valid event basis there are no deaths, and nothing that needs them is computed.
suppressPackageStartupMessages({ library(jsonlite); library(gsDesign) })
args <- commandArgs(trailingOnly = TRUE)
req <- fromJSON(args[1], simplifyVector = TRUE)
proto <- fromJSON(args[2])
pe <- proto$primary_endpoint
hr <- pe$target_hazard_ratio; alpha <- pe$alpha_one_sided; pw <- pe$power
t <- proto$interim_analyses$info_fractions; k <- length(t)
lamC <- log(2) / pe$control_median_months
rate <- proto$enrollment_rate_per_month; fu <- proto$follow_up_months
cp_threshold <- 0.20                                     # "stop if conditional_power < 0.20"
za <- qnorm(1 - alpha); zb <- qnorm(pw); zcp <- qnorm(1 - cp_threshold)
nz <- function(x) !is.null(x) && length(x) == 1 && !is.na(x)

# 1. Schoenfeld fixed-design deaths; 2. LDOF efficacy boundaries computed without futility.
d_fix <- 4 * (za + zb)^2 / log(hr)^2
gs <- gsDesign(k = k, test.type = 1, alpha = alpha, beta = 1 - pw, timing = t[-k], sfu = sfLDOF)
b <- gs$upper$bound

# 3. Look-1 futility: Z1 where CP (final-analysis rejection) equals 0.20.
futility <- function(d, cp) {
  if (identical(cp, "current_trend")) return(sqrt(t[1]) * (b[k] - zcp * sqrt(1 - t[1])))
  theta <- log(1 / hr) * sqrt(d / 4)                    # E[Z] at full information, HR 0.73
  (b[k] - theta * (1 - t[1]) - zcp * sqrt(1 - t[1])) / sqrt(t[1])
}
# 4. Power: rejection at any look, binding stop when Z1 < futility.
power_at <- function(h, d, cp) {
  f1 <- max(futility(d, cp), -20)
  sum(gsProbability(k = k, theta = log(1 / h) / 2, n.I = d * t, a = c(f1, rep(-20, k - 1)), b = b)$upper$prob)
}
# 5./6. Deaths for exactly 80% power (futility recomputed for each D) and the inflation factor.
d80 <- function(cp) uniroot(function(d) power_at(hr, d, cp) - pw, c(0.9 * d_fix, 4 * d_fix), tol = 1e-10)$root

# 7. Patients for d deaths: exponential OS, uniform accrual at `rate`, no dropout.
p_death <- function(lam, R, fmin) 1 - (exp(-lam * fmin) - exp(-lam * (R + fmin))) / (lam * R)
deaths_for <- function(R, conv) {
  fmin <- if (identical(conv, "total_duration")) fu - R else fu
  rate * R * 0.5 * (p_death(lamC, R, fmin) + p_death(hr * lamC, R, fmin))
}
patients <- function(d, conv) {
  hi <- if (identical(conv, "total_duration")) fu - 1e-9 else 50 * fu
  if (!is.finite(d) || d <= 0 || deaths_for(hi, conv) < d) return(NA_real_)
  rate * uniroot(function(R) deaths_for(R, conv) - d, c(1e-6, hi), tol = 1e-10)$root
}

cp <- req$futility_cp_assumption; conv <- req$follow_up_convention; basis <- req$event_basis
out <- list(efficacy_bounds = b, schoenfeld_events = d_fix, efficacy_only_inflation = max(gs$n.I),
            nominal_cp_threshold = cp_threshold, target_events = pe$target_events)
if (nz(cp) && cp %in% c("design_hr", "current_trend")) {
  D80 <- d80(cp)
  out$d80 <- D80
  out$inflation_factor <- D80 / d_fix
  out$repowered_events <- ceiling(D80)
  stated <- if (nz(req$deaths)) as.numeric(req$deaths) else NA_real_
  deaths <- NULL
  if (identical(basis, "protocol_target")) {
    out$events_ok <- !is.na(stated) && abs(stated - pe$target_events) <= 0.5
    deaths <- if (out$events_ok) stated else pe$target_events
  } else if (identical(basis, "repowered")) {
    out$events_ok <- !is.na(stated) && abs(stated - D80) <= req$events_rel_tol * D80
    deaths <- if (out$events_ok) stated else ceiling(D80)
  }
  if (!is.null(deaths)) {
    out$deaths_used <- deaths
    out$futility_z <- futility(deaths, cp)
    out$power_at_target <- power_at(hr, deaths, cp)
    out$type_one_error <- power_at(1, deaths, cp)
    hrs <- as.numeric(req$hazard_ratios)
    out$power_curve <- I(vapply(hrs, function(h) power_at(h, deaths, cp), numeric(1)))
  }
  if (nz(conv) && conv %in% c("total_duration", "after_last_enrolment")) {
    out$max_deaths <- if (identical(conv, "total_duration")) deaths_for(fu - 1e-9, conv) else NA
    if (!is.null(deaths)) out$total_n <- patients(deaths, conv)
    out$adjusted_total_n <- patients(D80, conv)            # Schoenfeld deaths x inflation factor
  }
}
cat(toJSON(out, auto_unbox = TRUE, digits = NA, na = "null"))
