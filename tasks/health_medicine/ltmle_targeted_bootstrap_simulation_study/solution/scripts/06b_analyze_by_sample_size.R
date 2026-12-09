analyze_results_by_sample_size <- function(summary_df, output_dir='.') {
 raw <- read.csv(file.path(output_dir,'raw_results.csv'),stringsAsFactors=FALSE)
 meta <- unique(raw[c('scenario','n')]); if(anyDuplicated(meta$scenario)) stop('Scenario has multiple sample sizes')
 idx <- match(summary_df$scenario,meta$scenario); if(anyNA(idx)) stop('Scenario missing from raw metadata')
 x <- summary_df; x$n <- meta$n[idx]
 split(x,x$n,drop=TRUE)
}
