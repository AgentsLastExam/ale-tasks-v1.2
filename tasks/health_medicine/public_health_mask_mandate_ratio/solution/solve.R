# Reference solution: the analysis input/task_prompt.md specifies, step by step. Its output is
# also the verifier's reference (tests/assets/reference.json), at full precision.
suppressPackageStartupMessages({
  library(MASS); library(nlme); library(splines); library(dplyr); library(jsonlite)
})
base <- "/media/user/data/agenthle/health_medicine/public_health_mask_mandate_ratio/base"
panel <- read.csv(file.path(base, "input/county_panel.csv"))
pairs <- read.csv(file.path(base, "input/matched_pairs.csv"))
panel$date <- as.Date(panel$date)
pairs$mask_time <- as.Date(pairs$mask_time)

# Step 3: backward means over lags 4..14 on each county's full series (one row per day).
backmean <- function(x) {
  sapply(seq_along(x), function(i) {
    if (i <= 4) return(NA_real_)
    v <- x[max(1, i - 14):(i - 4)]
    if (all(is.na(v))) NA_real_ else mean(v, na.rm = TRUE)
  })
}
panel <- panel %>% group_by(fips) %>% arrange(date, .by_group = TRUE) %>%
  mutate(temp_mean = backmean(wet_bulb_temp_F), visit_mean = backmean(daily_visitation_diff)) %>%
  ungroup()

# Step 2: the stacked frame; step 3: the per-(pair, county) baseline over days -14..-1.
joined <- inner_join(pairs, panel, by = "fips", relationship = "many-to-many") %>%
  mutate(conti_time = as.numeric(date - mask_time), inc_s = inc / TotPop * 100000)
baseline <- joined %>% filter(conti_time >= -14, conti_time <= -1) %>%
  group_by(group_id, fips) %>% summarise(baseinc_s = mean(inc_s, na.rm = TRUE), .groups = "drop")
d <- joined %>% left_join(baseline, by = c("group_id", "fips")) %>%
  filter(conti_time >= -14, conti_time <= 42, !is.na(R))
# Step 4: percentiles over the remaining rows of the analysis frame.
q <- quantile(d$R, c(0.025, 0.975))
d <- d %>% filter(R >= q[1], R <= q[2]) %>%
  mutate(temp2 = pmax(temp_mean - 55, 0), baseinc_s_log = log(baseinc_s + 0.05)) %>%
  as.data.frame()

# Step 5.
fml <- inc_s ~ bs(conti_time, df = 3) * mask_grp + temp_mean + temp2 + visit_mean +
  popdens_s + DIABETES + PovRatioLT2 + baseinc_s_log
fit <- glmmPQL(fml, random = ~ 1 + conti_time | group_id / fips,
               family = quasipoisson(link = "log"), data = d, verbose = FALSE)

# Steps 6-9: the interaction contrast on the fitted basis, and log-scale Wald intervals.
fe <- fixef(fit)
beta <- fe[grep(":mask_grp$", names(fe))]
V <- vcov(fit)[names(beta), names(beta)]
pv <- attr(terms(model.frame(fml, data = d)), "predvars")
spline_call <- Filter(function(e) is.call(e) && identical(e[[1]], as.name("bs")), as.list(pv))[[1]]
B <- eval(spline_call, list(conti_time = 1:42))
eta <- as.vector(B %*% beta)
se <- sqrt(rowSums((B %*% V) * B))
ratio <- exp(eta)
ci <- function(day) exp(eta[day] + c(-1, 1) * qnorm(0.975) * se[day])

out <- list(
  n_pairs = length(unique(pairs$group_id)),
  n_unique_counties = length(unique(pairs$fips)),
  ratio_week2 = ratio[14], ratio_week4 = ratio[28], ratio_week6 = ratio[42],
  ratio_avg_6wk = mean(ratio),
  ci_week2 = ci(14), ci_week4 = ci(28), ci_week6 = ci(42)
)
writeLines(toJSON(out, auto_unbox = TRUE, digits = NA, pretty = TRUE),
           file.path(base, "output/results.json"))
