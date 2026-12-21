args <- commandArgs(trailingOnly = TRUE)
grouped <- readRDS(args[1])
kind <- if (is.data.frame(grouped)) "data.frame" else if (is.list(grouped)) "list" else "other"
tables <- if (kind == "list") grouped else list(grouped)
target <- file(args[2], open = "wt", encoding = "UTF-8")
emit <- function(fields) write.table(matrix(fields, nrow = 1), target, sep = "\t",
                                      row.names = FALSE, col.names = FALSE, qmethod = "double")
emit(c(kind, length(tables)))
for (index in seq_along(tables)) {
  label <- if (is.null(names(tables))) "" else names(tables)[index]
  block <- tables[[index]]
  size <- attr(block, "n", exact = TRUE)
  if (length(size) != 1L) size <- ""
  rows <- as.data.frame(block, stringsAsFactors = FALSE)
  emit(c(label, size, nrow(rows)))
  if (!ncol(rows)) { emit(""); next }
  emit(names(rows))
  write.table(as.data.frame(lapply(rows, as.character)), target, sep = "\t",
              row.names = FALSE, col.names = FALSE, qmethod = "double")
}
close(target)
