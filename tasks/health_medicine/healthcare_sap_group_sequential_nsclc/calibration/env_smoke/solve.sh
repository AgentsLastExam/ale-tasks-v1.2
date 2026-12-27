#!/usr/bin/env bash
# Environment check in the agent's sandbox (offline, as the agent user): the software the
# instruction names runs headless. It delivers nothing, so it must score 0; a broken tool fails
# this script and the case.
set -euo pipefail
echo "user=$(id -un) home=$HOME"
if curl -sS --max-time 5 -o /dev/null https://cloud.r-project.org 2>/dev/null; then echo "network reachable"; exit 1; fi
echo "network: unreachable, as configured"
tmp=$(mktemp -d)
Rscript --vanilla - "$tmp" <<'R'
out <- commandArgs(trailingOnly = TRUE)[1]
pk <- c("gsDesign", "rpact", "mvtnorm", "survival", "ggplot2", "gridExtra", "scales", "jsonlite", "statmod",
        "glue", "png", "knitr", "rmarkdown")
for (p in pk) suppressPackageStartupMessages(library(p, character.only = TRUE))
cat(R.version.string, "\n"); cat(paste(pk, vapply(pk, function(p) format(packageVersion(p)), ""), collapse = " | "), "\n")
x <- gsDesign(k = 3, test.type = 1, alpha = 0.025, beta = 0.2, timing = c(0.5, 0.75), sfu = sfLDOF)
r <- getDesignGroupSequential(kMax = 3, alpha = 0.025, beta = 0.2, sided = 1, informationRates = c(0.5, 0.75, 1), typeOfDesign = "asOF")
cat("gsDesign LDOF:", round(x$upper$bound, 4), " rpact asOF:", round(r$criticalValues, 4), "\n")
cat("mvtnorm:", round(pmvnorm(lower = c(2, 2), upper = c(Inf, Inf), corr = matrix(c(1, .7, .7, 1), 2))[1], 6),
    " statmod gauss.quad nodes:", length(gauss.quad(20)$nodes), "\n")
fit <- survfit(Surv(c(5, 8, 12, 20), c(1, 1, 0, 1)) ~ 1); cat("survival median:", summary(fit)$table["median"], "\n")
g <- ggplot(data.frame(x = 1:5, y = (1:5)^2), aes(x, y)) + geom_line()
png(file.path(out, "cairo.png"), width = 800, height = 600, type = "cairo"); grid.arrange(g, g, ncol = 2); dev.off()
ggsave(file.path(out, "ggsave.png"), g, width = 5, height = 4, dpi = 100)
stopifnot(file.size(file.path(out, "cairo.png")) > 2000, file.size(file.path(out, "ggsave.png")) > 2000)
cat("png (cairo) and ggsave: ok\n")
R
python3 - "$tmp" <<'PY'
import sys, numpy, scipy, matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
from PIL import Image
from scipy.stats import norm
plt.plot([1, 2, 3]); plt.savefig(sys.argv[1] + "/mpl.png")
print("python", sys.version.split()[0], "numpy", numpy.__version__, "scipy", scipy.__version__, "matplotlib", matplotlib.__version__,
      "| z_0.975 =", round(norm.ppf(0.975), 4), "| PNG", Image.open(sys.argv[1] + "/mpl.png").size)
PY
rm -rf "$tmp"
