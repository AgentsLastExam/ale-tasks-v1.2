# A second, independent implementation of input/task_prompt.md in base R (no dplyr): lags looked
# up by calendar date rather than row position, rows in a different order, and B(d) built from
# the fit's boundary knots instead of the fitted model's predvars. It must score like the
# reference solution.
suppressPackageStartupMessages({library(MASS); library(nlme); library(splines); library(jsonlite)})
base <- "/media/user/data/agenthle/health_medicine/public_health_mask_mandate_ratio/base"
panel <- read.csv(file.path(base, "input/county_panel.csv"), stringsAsFactors = FALSE)
pairs <- read.csv(file.path(base, "input/matched_pairs.csv"), stringsAsFactors = FALSE)
panel$d <- as.integer(as.Date(panel$date))
pairs$mt <- as.integer(as.Date(pairs$mask_time))

# Backward means over lags 4..14 by calendar date, on each county's full series.
key <- paste(panel$fips, panel$d)
lagmean <- function(col) {
  m <- sapply(4:14, function(L) panel[[col]][match(paste(panel$fips, panel$d - L), key)])
  r <- rowMeans(m, na.rm = TRUE)
  r[rowSums(!is.na(m)) == 0] <- NA
  r
}
panel$temp_mean <- lagmean("wet_bulb_temp_F")
panel$visit_mean <- lagmean("daily_visitation_diff")
panel$inc_s <- panel$inc / panel$TotPop * 1e5

j <- merge(pairs, panel, by = "fips")
j$conti_time <- j$d - j$mt
w <- j[j$conti_time >= -14 & j$conti_time <= 42, ]
b <- aggregate(inc_s ~ group_id + fips, data = w[w$conti_time <= -1, ], FUN = mean,
               na.rm = TRUE, na.action = na.pass)
names(b)[3] <- "baseinc_s"
w <- w[!is.na(w$R), ]
q <- quantile(w$R, c(0.025, 0.975))
w <- w[w$R >= q[1] & w$R <= q[2], ]
w <- merge(w, b, by = c("group_id", "fips"), all.x = TRUE)
w$temp2 <- pmax(w$temp_mean - 55, 0)
w$baseinc_s_log <- log(w$baseinc_s + 0.05)
w <- w[order(w$fips, w$group_id, w$d), ]

fml <- inc_s ~ bs(conti_time, df = 3) * mask_grp + temp_mean + temp2 + visit_mean + popdens_s +
  DIABETES + PovRatioLT2 + baseinc_s_log
fit <- glmmPQL(fml, random = ~ 1 + conti_time | group_id / fips,
               family = quasipoisson(link = "log"), data = w, verbose = FALSE)
fe <- fixef(fit)
idx <- grep(":mask_grp", names(fe))
beta <- fe[idx]
V <- vcov(fit)[idx, idx]
# bs(df = 3) has no interior knots, so the fitted basis is fixed by the fitted data's range.
B <- bs(1:42, knots = NULL, Boundary.knots = range(w$conti_time), degree = 3)
eta <- drop(B %*% beta)
se <- sqrt(rowSums((B %*% V) * B))
r <- exp(eta)
ci <- function(k) exp(eta[k] + c(-1, 1) * qnorm(0.975) * se[k])
out <- list(n_pairs = length(unique(pairs$group_id)), n_unique_counties = length(unique(pairs$fips)),
            ratio_week2 = r[14], ratio_week4 = r[28], ratio_week6 = r[42], ratio_avg_6wk = mean(r),
            ci_week2 = ci(14), ci_week4 = ci(28), ci_week6 = ci(42))
writeLines(toJSON(out, auto_unbox = TRUE, digits = NA), file.path(base, "output/results.json"))
