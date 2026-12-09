Sys.setenv(TZ='UTC',OMP_NUM_THREADS='1',OPENBLAS_NUM_THREADS='1',MKL_NUM_THREADS='1',VECLIB_MAXIMUM_THREADS='1',NUMEXPR_NUM_THREADS='1')
Sys.setlocale('LC_ALL','C'); RNGkind('Mersenne-Twister','Inversion','Rejection'); options(digits=17)
future::plan(future::sequential)
source(Sys.getenv('LTMLE_HIDDEN_SMOKE_DGP_SOURCE',unset='../input/LTMLE_Targeted_Bootstrap_Task_INPUT/01_data_generation_longitudinal.R'))
source('02_variance_methods_longitudinal.R'); source('03_simulation_runner_longitudinal.R'); source('06_analyze_part2_results_longitudinal.R')
plan_path <- if(file.exists('fixture_smoke_plan.csv')) 'fixture_smoke_plan.csv' else '../input/public_benchmark/study_plan_public.csv'
plan <- read.csv(plan_path,stringsAsFactors=FALSE,check.names=FALSE)
needed <- c('scenario','n','tau','treatment_effect','positivity_violation','replications','base_seed','bootstrap_B','folds','learners_outcome','learners_trt','tau_true_seed')
stopifnot(all(needed %in% names(plan)),!anyDuplicated(plan$scenario),nrow(plan)>0)
truth_for <- function(p) {
 old <- if(exists('.Random.seed',.GlobalEnv,inherits=FALSE)) get('.Random.seed',.GlobalEnv) else NULL
 on.exit(if(is.null(old)) {if(exists('.Random.seed',.GlobalEnv,inherits=FALSE)) rm('.Random.seed',envir=.GlobalEnv)} else assign('.Random.seed',old,envir=.GlobalEnv))
 bp <- switch(p$treatment_effect,null=0,small=.25,moderate=.5,large=1,.5)
 bg <- switch(p$positivity_violation,none=-2,mild=-1.5,moderate=-1,severe=-.5,-1)
 set.seed(as.integer(p$tau_true_seed)); compute_true_effect_mc(n_mc=100000,tau=as.integer(p$tau),beta_psi=bp,beta_p=bg)
}
all_results <- list()
for (i in seq_len(nrow(plan))) {
 p <- plan[i,,drop=FALSE]; truth <- truth_for(p)
 cat('Scenario',p$scenario,'truth',truth,'\n'); flush.console()
 # Independent forks use explicit per-replication seeds; all nuisance futures remain sequential.
 jobs <- parallel::mclapply(seq_len(as.integer(p$replications)),function(r) run_replication(p,r,truth),mc.cores=min(4L,as.integer(p$replications)),mc.set.seed=FALSE,mc.preschedule=FALSE)
 errors <- vapply(jobs,function(x) !is.list(x) || !is.null(x$error) || is.null(x$raw),logical(1))
 if(any(errors)) {saveRDS(jobs[errors],file='simulation_errors.rds'); stop('Simulation failed; details and attempted bootstrap draws saved in simulation_errors.rds')}
 all_results <- c(all_results,jobs)
}
raw <- do.call(rbind,lapply(all_results,`[[`,'raw')); rownames(raw) <- NULL
write.csv(raw,'raw_results.csv',row.names=FALSE,na='')
diagnostics <- do.call(rbind,lapply(all_results,`[[`,'diag')); write.csv(diagnostics,'diagnostics.csv',row.names=FALSE,na='')
analyze_part2_results_longitudinal('.')
cat('Completed',nrow(raw),'method rows\n')
