analyze_part2_results_longitudinal <- function(output_dir='.') {
 source(file.path(output_dir,'04_analysis_functions_longitudinal.R'),local=TRUE)
 raw <- read.csv(file.path(output_dir,'raw_results.csv'),stringsAsFactors=FALSE,check.names=FALSE)
 summary <- summarize_longitudinal(raw)
 write.csv(summary,file.path(output_dir,'summary.csv'),row.names=FALSE,na='')
 path <- file.path(output_dir,'diagnostics.csv')
 diagnostics <- if(file.exists(path)) read.csv(path,stringsAsFactors=FALSE) else NULL
 write_study_report(raw,summary,diagnostics,file.path(output_dir,'report.pdf'))
 invisible(summary)
}
