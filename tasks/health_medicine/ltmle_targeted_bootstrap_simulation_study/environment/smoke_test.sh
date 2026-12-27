#!/usr/bin/env bash
# Build check, run as the agent account with a scratch HOME (Dockerfile): the R runtime the
# contract pins, a small lmtp fit on the supplied DGP under mclapply forks, R's pdf() device,
# and pdflatex with the packages v1.1's full-score runs used.
set -euo pipefail
BASE=$1
work=$(mktemp -d)
cd "$work"

for tool in R Rscript pdflatex xelatex latexmk pdftotext pdfinfo pdftoppm column; do
  command -v "$tool" >/dev/null || { echo "missing on PATH: $tool" >&2; exit 1; }
done
test "$(readlink -f "$(command -v Rscript)")" = /opt/R/4.3.2/bin/Rscript

# Package versions and lmtp fingerprints, exactly as runtime_manifest.json lists them.
python3 - "$BASE/input/public_benchmark/runtime_manifest.json" > checks.R <<'PY'
import json, sys
m = json.load(open(sys.argv[1]))
print('stopifnot(as.character(getRversion()) == "%s")' % m["r_version"])
for name, version in sorted(m["package_versions"].items()):
    print('stopifnot(utils::compareVersion(as.character(packageVersion("%s")), "%s") == 0)' % (name, version))
for name, digest in sorted(m["lmtp_function_fingerprints"].items()):
    print('stopifnot(digest::digest(paste(deparse(getFromNamespace("%s", "lmtp"), width.cutoff = 500L), '
          'collapse = "\\n"), algo = "sha256", serialize = FALSE) == "%s")' % (name, digest))
print('stopifnot(grepl("openblas-pthread/libopenblasp-r0.3.20.so", La_library(), fixed = TRUE))')
print('stopifnot(!requireNamespace("jsonlite", quietly = TRUE))')
print('cat(R.version.string, "| lmtp", format(packageVersion("lmtp")), "| SuperLearner",'
      ' format(packageVersion("SuperLearner")), "| data.table", format(packageVersion("data.table")),'
      ' "|", La_library(), "\\n")')
PY
/opt/R/4.3.2/bin/Rscript checks.R

cat > fit.R <<'R'
Sys.setlocale("LC_ALL", "C"); RNGkind("Mersenne-Twister", "Inversion", "Rejection")
future::plan(future::sequential)
source(file.path(commandArgs(TRUE)[1], "input/LTMLE_Targeted_Bootstrap_Task_INPUT/01_data_generation_longitudinal.R"))
fit <- function(seed) {
  set.seed(seed)
  sim <- generate_longitudinal_data(n = 150, tau = 2, treatment_effect = "moderate",
                                    positivity_violation = "moderate")
  sim$data$obs_id <- seq_len(nrow(sim$data))
  arm <- function(shift) lmtp::lmtp_tmle(
    data = sim$data, trt = sim$trt, outcome = sim$outcome, baseline = sim$baseline,
    time_vary = sim$time_vary, shift = shift, k = Inf, mtp = FALSE, boot = FALSE,
    outcome_type = "binomial", id = "obs_id", learners_outcome = "SL.glm",
    learners_trt = "SL.glm", folds = 2, control = lmtp::lmtp_control(
      .learners_outcome_folds = 2, .learners_trt_folds = 2))
  arm(sim$shift_always_treat)$theta - arm(sim$shift_never_treat)$theta
}
est <- unlist(parallel::mclapply(1:2, function(i) suppressWarnings(fit(100 + i)), mc.cores = 2L))
stopifnot(length(est) == 2L, all(is.finite(est)), abs(est[1] - est[2]) > 0)
pdf("plot.pdf"); plot(1:10, main = "pdf device"); dev.off()
stopifnot(file.size("plot.pdf") > 1000)
cat("lmtp contrasts:", format(est, digits = 6), "\n")
R
/opt/R/4.3.2/bin/Rscript fit.R "$BASE"
pdfinfo plot.pdf | grep -q '^Pages: *1'

cat > check.tex <<'TEX'
\documentclass{article}
\usepackage[margin=1in]{geometry}
\usepackage{amsmath,booktabs,graphicx,float,caption,hyperref,longtable,xcolor,siunitx}
\begin{document}
\section{Results}
\begin{table}[H]\centering\caption{Check}
\begin{tabular}{lr}\toprule Method & Coverage\\\midrule EIF & \num{0.93}\\\bottomrule\end{tabular}
\end{table}
$\widehat{\mathrm{SE}}=\sqrt{p(1-p)/R}$
\includegraphics[width=2in]{plot.pdf}
\end{document}
TEX
pdflatex -interaction=nonstopmode -halt-on-error check.tex >/dev/null
pdftotext check.pdf - | grep -q Coverage
cd / && rm -rf "$work"
echo "smoke test passed"
