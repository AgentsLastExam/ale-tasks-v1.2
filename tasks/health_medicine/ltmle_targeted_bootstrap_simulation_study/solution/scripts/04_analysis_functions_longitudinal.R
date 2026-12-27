summarize_longitudinal <- function(raw) {
 required <- c('method','scenario','estimate','std_error','conf_low','conf_high','tau_true')
 stopifnot(all(required %in% names(raw)),all(is.finite(as.matrix(raw[c('estimate','std_error','conf_low','conf_high','tau_true')]))))
 keys <- unique(raw[c('method','scenario')]); keys <- keys[order(keys$scenario,keys$method),,drop=FALSE]
 out <- lapply(seq_len(nrow(keys)),function(i) {
  x <- raw[raw$method==keys$method[i] & raw$scenario==keys$scenario[i],,drop=FALSE]
  es <- sd(x$estimate); stopifnot(nrow(x)>=2L,is.finite(es))
  data.frame(method=keys$method[i],scenario=keys$scenario[i],bias=mean(x$estimate-x$tau_true),empirical_se=es,estimated_se=mean(x$std_error),se_ratio=if(es==0) 0 else mean(x$std_error)/es,coverage=mean(x$conf_low<=x$tau_true & x$tau_true<=x$conf_high),ci_width=mean(x$conf_high-x$conf_low))
 })
 ans <- do.call(rbind,out); ans[,-(1:2)] <- lapply(ans[,-(1:2),drop=FALSE],round,6); rownames(ans) <- NULL; ans
}

# The study report: design, the results of every method and scenario, and an interpretation
# written from the numbers of this run (any plan), so 05/06 regenerate it on any plan.
write_study_report <- function(raw, summary, diagnostics, path) {
 pdf(path,width=11,height=8.5,onefile=TRUE)
 on.exit(dev.off())
 # Each element is a paragraph, wrapped to the page; "" is a blank line, "|..." a verbatim line.
 page <- function(paragraphs, title) {
  lines <- unlist(lapply(paragraphs,function(p) {
   if (startsWith(p,'|')) return(substring(p,2))
   if (!nzchar(p)) return('')
   lead <- nchar(p)-nchar(sub('^ +','',p))
   strwrap(sub('^ +','',p),width=112-lead,indent=lead,exdent=lead+2)
  }))
  chunks <- split(lines,ceiling(seq_along(lines)/44))
  for (k in seq_along(chunks)) {
   plot.new(); title(main=if(k==1) title else paste(title,'(continued)'),cex.main=1.15)
   text(0,1,paste(chunks[[k]],collapse='\n'),adj=c(0,1),family='mono',cex=.66)
  }
 }
 f3 <- function(x) sprintf('%.3f',x); f4 <- function(x) sprintf('%.4f',x)
 scen <- unique(raw$scenario)
 info <- do.call(rbind,lapply(scen,function(sc) {rr <- raw[raw$scenario==sc,,drop=FALSE]
  data.frame(scenario=sc,n=rr$n[1],tau=rr$tau[1],R=length(unique(rr$replicate_id)),B=rr$bootstrap_B[1],folds=rr$folds[1],truth=rr$tau_true[1],lo=rr$learners_outcome[1],lt=rr$learners_trt[1],stringsAsFactors=FALSE)}))
 info <- info[order(info$n),,drop=FALSE]
 methods <- c('Standard LMTP Contrast (EIF)','Full-Data Targeting Contrast (EIF)','Targeted Bootstrap (Wald)','Targeted Bootstrap (Quantile)')
 short <- c('standard EIF','full-data EIF','bootstrap Wald','bootstrap quantile')
 get <- function(sc,m,col) summary[summary$scenario==sc & summary$method==m,col]
 listing <- function(values) paste(sprintf('%s %s',short,values),collapse=', ')

 design <- c('Estimand: E[Y(always treat)] - E[Y(never treat)], both arms estimated on the same simulated subjects.',
  'Data: the supplied nonlinear, reversible binary-treatment longitudinal DGP (baseline W1, W2; time-varying L1, L2 and A; binary final Y). Truth: compute_true_effect_mc(n_mc = 100000) under the plan\'s tau_true_seed, with the surrounding RNG state preserved.',
  'Nuisance models: SuperLearner with the plan\'s learner libraries; cross-fitting and inner folds both set to the plan\'s folds.',
  '','Methods:',
  '  Standard EIF: lmtp_tmle(boot = FALSE) per arm; paired contrast; SE = sd(EIF_target - EIF_control) / sqrt(n).',
  '  Full-data EIF: cf_r density ratios and cf_sub held-out initial regressions per arm; cumulative weights H[,t] = prod(r[,1:t]); intercept targeting from t = tau down to 1 on the whole data; paired EIF SE.',
  '  Bootstrap Wald: the full-data point; B joint subject-index draws re-targeted from the fixed initial fits; SE = SD of the B contrasts; point +- qnorm(.975) * SE.',
  '  Bootstrap quantile: the same point, SE and draws; type-7 .025 / .975 quantiles of the draws as the interval.',
  'Boundary rules: initial predictions bounded to [1e-5, 1 - 1e-5]; epsilon searched in [-80, 80] (tolerance 1e-12), the endpoint taken when the score has no interior root, epsilon = 0 when the step\'s weights sum to zero.',
  '','Design by scenario:')
 for (i in seq_len(nrow(info))) design <- c(design, sprintf('  %s: n = %d, tau = %d, R = %d replications, B = %d, folds = %d, outcome / treatment learners %s / %s, truth = %.6f.',
  info$scenario[i],info$n[i],info$tau[i],info$R[i],info$B[i],info$folds[i],info$lo[i],info$lt[i],info$truth[i]))
 design <- c(design,'','Model misspecification: the SL.glm working models are main-effects logistic regressions while the DGP is nonlinear, so the outcome and treatment models are both misspecified by design; the double robustness of the targeted estimators does not protect them, and nominal coverage is not guaranteed. Positivity is moderately violated, so the density ratios can be large.')
 page(design,'Longitudinal TMLE variance study: design')

 res <- character()
 for (i in seq_len(nrow(info))) {
  sc <- info$scenario[i]
  res <- c(res,sprintf('|Scenario %s (n = %d, R = %d, B = %d, truth %.6f)',sc,info$n[i],info$R[i],info$B[i],info$truth[i]),
   sprintf('|  %-36s %9s %9s %9s %9s %9s %9s','Method','Bias','Emp SE','Est SE','SE ratio','Coverage','CI width'))
  for (m in methods) res <- c(res,sprintf('|  %-36s %9s %9s %9s %9s %9s %9s',m,f4(get(sc,m,'bias')),f4(get(sc,m,'empirical_se')),f4(get(sc,m,'estimated_se')),f4(get(sc,m,'se_ratio')),f3(get(sc,m,'coverage')),f4(get(sc,m,'ci_width'))))
  res <- c(res,'')
 }
 res <- c(res,'Bias = mean(estimate - truth); Emp SE = SD of the estimates over replications; Est SE = mean reported SE; SE ratio = Est SE / Emp SE; coverage = share of 95% intervals containing the truth (ends inclusive); CI width = mean interval width. The two bootstrap rows share the full-data point, so their bias and empirical SE equal the full-data row\'s.')
 page(res,'Results (rounded from summary.csv)')

 interp <- character()
 for (i in seq_len(nrow(info))) {
  sc <- info$scenario[i]; R <- info$R[i]
  b <- sapply(methods,function(m) get(sc,m,'bias')); es <- sapply(methods,function(m) get(sc,m,'empirical_se'))
  ratio <- sapply(methods,function(m) get(sc,m,'se_ratio')); cov <- sapply(methods,function(m) get(sc,m,'coverage'))
  w <- sapply(methods,function(m) get(sc,m,'ci_width')); nominal <- sqrt(.95*.05/R)
  interp <- c(interp,sprintf('Scenario %s (n = %d):',sc,info$n[i]),
   sprintf('  Bias: %s, that is %s to %s empirical SDs. A mean over %d replications has a Monte Carlo SE of about Emp SE / sqrt(R), %s to %s here.',
    listing(f4(b)),sprintf('%.2f',min(b/es)),sprintf('%.2f',max(b/es)),R,f4(min(es)/sqrt(R)),f4(max(es)/sqrt(R))),
   sprintf('  Variance calibration: SE ratios %s. Below 1 the mean SE understates the between-replication SD; above 1 it overstates it. This comparison alone does not establish interval coverage.',listing(sprintf('%.3f',ratio))),
   sprintf('  Coverage: %s, against nominal 0.95. With R = %d the coverage Monte Carlo SE evaluated at nominal 95%% coverage is %s, so these coverages lie %s such SEs from 0.95; at the observed coverages the Monte Carlo SE is %s to %s.',
    listing(f3(cov)),R,f4(nominal),paste(sprintf('%.1f',(cov-.95)/nominal),collapse=', '),f4(min(sqrt(cov*(1-cov)/R))),f4(max(sqrt(cov*(1-cov)/R)))),
   sprintf('  Interval width: %s. Wald widths follow the estimated SEs; quantile widths use the empirical tails. A narrower interval is only an improvement when its coverage holds.',listing(f4(w))),
   '')
 }
 if (nrow(info)>=2) {
  lo <- info$scenario[1]; hi <- info$scenario[nrow(info)]
  interp <- c(interp,sprintf('Across sample sizes (n = %d to %d): the full-data bias goes from %s to %s while its empirical SE goes from %s to %s. With both working models misspecified, bias can persist as SEs shrink and impair coverage. These simulations alone do not identify the cause of bias or its large-sample limit.',
   info$n[1],info$n[nrow(info)],f4(get(lo,methods[2],'bias')),f4(get(hi,methods[2],'bias')),f4(get(lo,methods[2],'empirical_se')),f4(get(hi,methods[2],'empirical_se'))),'')
 }
 interp <- c(interp,'Monte Carlo precision:',
  sprintf('  For R independent simulation replications the Monte Carlo SE of an estimated coverage p is sqrt(p(1 - p) / R). It is largest at p = 0.5, where it equals 0.5 / sqrt(R) (%s), and it is %s at p = 0.95. Only the number of simulation replications sets it, not the subjects per dataset or the B bootstrap draws (B changes each replication\'s interval, not how precisely its coverage is estimated). Coverages within about two Monte Carlo SEs of 0.95 cannot be distinguished from nominal, and none of these results establishes precise nominal coverage; the biases and empirical SEs above are likewise estimates from R replications.',
   paste(sprintf('%s for R = %d',f4(.5/sqrt(unique(info$R))),unique(info$R)),collapse=', '),paste(sprintf('%s for R = %d',f4(sqrt(.95*.05/unique(info$R))),unique(info$R)),collapse=', ')))
 page(interp,'Interpretation')

 if (is.null(diagnostics) || !nrow(diagnostics)) dl <- 'The diagnostics file of this run is missing; rerun 05 to regenerate it.' else {
  per <- aggregate(cbind(boundary,zero_weight,full_boundary,full_zero,warning_count)~scenario,data=diagnostics,FUN=sum)
  dl <- c(sprintf('Replications run: %d. None was dropped and no bootstrap draw was discarded or replaced; a non-finite fit aborts the run.',nrow(diagnostics)),
   sprintf('Targeting boundary steps (epsilon at the endpoint -80 or 80): %d, in %d replications. Zero-weight steps (epsilon = 0): %d. Both are counted over both arms, every time step, the full-data fit and all B bootstrap re-targetings.',sum(diagnostics$boundary),sum(diagnostics$boundary>0),sum(diagnostics$zero_weight)))
  for (k in seq_len(nrow(per))) dl <- c(dl,sprintf('  %s: full data %d endpoint and %d zero-total-weight steps; bootstrap %d endpoint and %d zero-total-weight steps; %d warnings.',per$scenario[k],per$full_boundary[k],per$full_zero[k],per$boundary[k]-per$full_boundary[k],per$zero_weight[k]-per$full_zero[k],per$warning_count[k]))
  dl <- c(dl,sprintf('Largest absolute full-data mean weighted residual after targeting: %.3g (the contract requires below 1e-6).',max(diagnostics$max_full_residual)),
   sprintf('Numerical and model warnings captured: %d.',sum(diagnostics$warning_count)))
  wv <- as.character(diagnostics$warnings); wv <- wv[!is.na(wv) & nzchar(wv)]
  ws <- unlist(strsplit(wv,' | ',fixed=TRUE))
  if (length(ws)) {tab <- sort(table(ws),decreasing=TRUE); dl <- c(dl,'Distinct warnings, with the number of replications that raised each:',sprintf('  %s (%d replications)',substr(names(tab),1,100),as.integer(tab)))}
  dl <- c(dl,'','A boundary step is a time step whose targeting score has no root in [-80, 80] (the weighted residuals all have one sign), resolved by the contract\'s endpoint convention rather than by discarding the simulation. Fitted probabilities of 0 or 1 in glm indicate near-separation in some nuisance fits under the moderate positivity violation.')
 }
 page(dl,'Numerical diagnostics')
}
