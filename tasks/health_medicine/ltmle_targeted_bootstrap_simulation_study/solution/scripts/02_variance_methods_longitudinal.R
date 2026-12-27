# Full-data targeting uses cumulative, already trimmed density ratios.
initial_policy <- function(sim, shift, seed, folds, lo, lt) {
  set.seed(seed)
  ctl <- lmtp::lmtp_control(.learners_outcome_folds=folds, .learners_trt_folds=folds)
  task <- getFromNamespace('lmtp_task','lmtp')$new(data=sim$data, trt=sim$trt, outcome=sim$outcome, time_vary=sim$time_vary, baseline=sim$baseline, cens=NULL, k=Inf, shift=shift, shifted=NULL, id='obs_id', outcome_type='binomial', V=folds, weights=rep(1,nrow(sim$data)), bounds=NULL, bound=ctl$.bound)
  pb <- function(...) NULL
  ratios <- getFromNamespace('cf_r','lmtp')(task, lt, FALSE, ctl, pb)$ratios
  q <- getFromNamespace('cf_sub','lmtp')(task, 'tmp_lmtp_scaled_outcome', lo, ctl, pb)
  H <- ratios
  if (ncol(H)>1) for (t in 2:ncol(H)) H[,t] <- H[,t-1]*ratios[,t]
  if (any(!is.finite(c(q$mn,q$ms,H,sim$data$Y)))) stop('Nonfinite initial predictions or weights')
  list(mn=q$mn, ms=q$ms, H=H, y=sim$data$Y)
}

target_policy <- function(a, idx=seq_along(a$y), check=FALSE) {
  mn <- a$mn[idx,,drop=FALSE]; ms <- a$ms[idx,,drop=FALSE]; H <- a$H[idx,,drop=FALSE]
  n <- length(idx); tau <- ncol(mn)
  qs <- matrix(0,n,tau+1L); qn <- matrix(0,n,tau); qs[,tau+1L] <- a$y[idx]
  boundary <- zero <- 0L; residual <- numeric(tau)
  for (t in tau:1L) {
    ln <- qlogis(pmin(1-1e-5,pmax(1e-5,mn[,t])))
    ls <- qlogis(pmin(1-1e-5,pmax(1e-5,ms[,t])))
    h <- H[,t]; y <- qs[,t+1L]
    score <- function(e) sum(h*(y-plogis(ln+e)))
    if (sum(h)==0) { e <- 0; zero <- zero+1L }
    else if (score(-80)<=0) { e <- -80; boundary <- boundary+1L }
    else if (score(80)>=0) { e <- 80; boundary <- boundary+1L }
    else e <- uniroot(score,c(-80,80),tol=1e-12)$root
    qn[,t] <- plogis(ln+e); qs[,t] <- plogis(ls+e)
    residual[t] <- mean(h*(y-qn[,t]))
  }
  eif <- qs[,1] + rowSums(H*(qs[,-1,drop=FALSE]-qn))
  if (any(!is.finite(c(qs,qn,eif,residual)))) stop('Nonfinite targeting result')
  if (check && max(abs(residual)) >= 1e-6) stop('Full-data targeting score exceeds tolerance')
  list(point=mean(qs[,1]), eif=eif, boundary=boundary, zero=zero, residual=max(abs(residual)))
}
