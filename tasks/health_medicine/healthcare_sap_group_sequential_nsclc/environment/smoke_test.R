# Build check: every locked R package loads at its pinned version, gsDesign and rpact give the
# Lan-DeMets O'Brien-Fleming bounds, mvtnorm integrates, and headless PNG output works with
# the cairo device, base graphics and ggplot2.
args <- commandArgs(trailingOnly = TRUE)
lock <- jsonlite::fromJSON(args[1])$packages
for (i in seq_len(nrow(lock))) {
  actual <- as.character(packageVersion(lock$name[i]))
  wanted <- as.character(package_version(lock$version[i]))
  if (!identical(actual, wanted)) stop(lock$name[i], ": expected ", wanted, ", got ", actual)
  suppressPackageStartupMessages(library(lock$name[i], character.only = TRUE))
}
stopifnot(getRversion() == "4.5.3", capabilities("cairo"), capabilities("png"))
x <- gsDesign::gsDesign(k = 3, test.type = 1, alpha = 0.025, beta = 0.2, timing = c(0.5, 0.75), sfu = gsDesign::sfLDOF)
stopifnot(isTRUE(all.equal(x$upper$bound, c(2.9626, 2.3590, 2.0141), tolerance = 1e-3)))
r <- rpact::getDesignGroupSequential(kMax = 3, alpha = 0.025, beta = 0.2, sided = 1,
                                     informationRates = c(0.5, 0.75, 1), typeOfDesign = "asOF")
stopifnot(isTRUE(all.equal(r$criticalValues, x$upper$bound, tolerance = 1e-3)))
p <- mvtnorm::pmvnorm(upper = c(0, 0), corr = diag(2))
stopifnot(abs(p - 0.25) < 1e-6)
out <- tempfile(fileext = ".png")
png(out, width = 600, height = 400, type = "cairo"); plot(1:10); dev.off()
stopifnot(file.size(out) > 1000)
g <- ggplot2::ggplot(data.frame(x = 1:3, y = 1:3), ggplot2::aes(x, y)) + ggplot2::geom_line()
ggplot2::ggsave(out, g, width = 4, height = 3, dpi = 100)
png(out, width = 600, height = 800, type = "cairo"); gridExtra::grid.arrange(g, g); dev.off()
stopifnot(file.size(out) > 1000)
cat(R.version.string, "| gsDesign", format(packageVersion("gsDesign")), "| rpact", format(packageVersion("rpact")),
    "| mvtnorm", format(packageVersion("mvtnorm")), "|", nrow(lock), "packages\n")
