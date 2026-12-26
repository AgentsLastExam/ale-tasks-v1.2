run_replication <- function(p, r, truth) {
 s <- as.integer(p$base_seed)+r-1L; n <- as.integer(p$n); B <- as.integer(p$bootstrap_B); folds <- as.integer(p$folds)
 warns <- character(); draws <- rep(NA_real_,B); completed <- 0L
 tryCatch(withCallingHandlers({
  set.seed(s)
  sim <- generate_longitudinal_data(n=n,tau=as.integer(p$tau),treatment_effect=p$treatment_effect,positivity_violation=p$positivity_violation)
  sim$data$obs_id <- seq_len(n)
  lo <- strsplit(p$learners_outcome,'|',fixed=TRUE)[[1]]; lt <- strsplit(p$learners_trt,'|',fixed=TRUE)[[1]]
  ctl <- lmtp::lmtp_control(.learners_outcome_folds=folds,.learners_trt_folds=folds)
  standard <- function(shift) {set.seed(s+100L); lmtp::lmtp_tmle(data=sim$data,trt=sim$trt,outcome=sim$outcome,baseline=sim$baseline,time_vary=sim$time_vary,shift=shift,k=Inf,mtp=FALSE,boot=FALSE,outcome_type='binomial',id='obs_id',learners_outcome=lo,learners_trt=lt,folds=folds,weights=rep(1,n),control=ctl)}
  c0 <- standard(sim$shift_never_treat); c1 <- standard(sim$shift_always_treat)
  sp <- c1$theta-c0$theta; ss <- sd(c1$eif-c0$eif)/sqrt(n)
  a0 <- initial_policy(sim,sim$shift_never_treat,s+200L,folds,lo,lt)
  a1 <- initial_policy(sim,sim$shift_always_treat,s+200L,folds,lo,lt)
  f0 <- target_policy(a0,check=TRUE); f1 <- target_policy(a1,check=TRUE)
  fp <- f1$point-f0$point; fs <- sd(f1$eif-f0$eif)/sqrt(n)
  boundary <- f0$boundary+f1$boundary; zero <- f0$zero+f1$zero
  set.seed(s+5000L)
  for (b in seq_len(B)) {
   idx <- sample.int(n,n,replace=TRUE); b0 <- target_policy(a0,idx); b1 <- target_policy(a1,idx)
   draws[b] <- b1$point-b0$point; completed <- b
   boundary <- boundary+b0$boundary+b1$boundary; zero <- zero+b0$zero+b1$zero
  }
  bs <- sd(draws); q <- unname(quantile(draws,c(.025,.975),type=7)); z <- qnorm(.975)
  vals <- data.frame(method=c('Standard LMTP Contrast (EIF)','Full-Data Targeting Contrast (EIF)','Targeted Bootstrap (Wald)','Targeted Bootstrap (Quantile)'),estimate=c(sp,fp,fp,fp),std_error=c(ss,fs,bs,bs),conf_low=c(sp-z*ss,fp-z*fs,fp-z*bs,q[1]),conf_high=c(sp+z*ss,fp+z*fs,fp+z*bs,q[2]))
  if (any(!is.finite(as.matrix(vals[,-1]))) || any(vals$std_error<0) || any(vals$conf_low>vals$conf_high)) stop('Invalid result')
  meta <- data.frame(scenario=p$scenario,replicate_id=r,seed=s,bootstrap_seed=s+5000L,n=n,tau=as.integer(p$tau),bootstrap_B=B,folds=folds,learners_outcome=p$learners_outcome,learners_trt=p$learners_trt,treatment_effect=p$treatment_effect,positivity_violation=p$positivity_violation,reference_policy='never_treat',target_policy='always_treat')
  raw <- cbind(method=vals$method,meta,vals[,-1],tau_true=truth)
  list(raw=raw,diag=data.frame(scenario=p$scenario,replicate_id=r,boundary=boundary,zero_weight=zero,
    full_boundary=f0$boundary+f1$boundary,full_zero=f0$zero+f1$zero,
    max_full_residual=max(f0$residual,f1$residual),warning_count=length(warns),warnings=paste(unique(warns),collapse=' | ')))
 }, warning=function(w){warns <<- c(warns,conditionMessage(w)); invokeRestart('muffleWarning')}), error=function(e) {list(error=conditionMessage(e),scenario=p$scenario,replicate_id=r,seed=s,completed_draws=completed,draws=draws,warnings=warns)})
}
