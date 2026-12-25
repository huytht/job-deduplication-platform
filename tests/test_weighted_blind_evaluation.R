# Synthetic fixture only. Never writes study estimates to outputs/.
source('src/r/10_weighted_pair_evaluation.R')
meta <- data.frame(pair_id=letters[1:8],stratum=rep(c('A','B'),each=4),N_h=rep(c(400,100),each=4),n_h=4,w_h=rep(c(100,25),each=4),company_key=rep(c('c1','c2','c3','c4'),2))
labels <- data.frame(pair_id=letters[1:8],label=c('duplicate','duplicate','distinct','uncertain','duplicate','distinct','distinct','distinct'))
a <- estimate_blind_pairs(labels,meta,B=1000L)
b <- estimate_blind_pairs(labels,meta,B=1000L)
stopifnot(identical(a,b),abs(a$summary$estimate[1]-.45)<1e-12,abs(a$summary$estimate[2]-.2)<1e-12,abs(a$summary$estimate[3]-.5625)<1e-12,abs(a$summary$estimate[4]-.65)<1e-12,nrow(a$strata)==2,all(a$summary$valid_bootstrap>0 & a$summary$valid_bootstrap<=1000),all(a$summary$valid_bootstrap[a$summary$scope=="all_candidates"]==1000))
# Shuffling input order must retain the point estimator and valid alignment.
c <- estimate_blind_pairs(labels[8:1,],meta,B=20L)
stopifnot(identical(a$summary$estimate,c$summary$estimate))
blank <- labels;blank$label[1] <- ''
stopifnot(inherits(try(estimate_blind_pairs(blank,meta),silent=TRUE),'try-error'))
bad <- meta;bad$w_h[1] <- 1
stopifnot(inherits(try(estimate_blind_pairs(labels,bad),silent=TRUE),'try-error'))
bad <- labels;bad$pair_id[1] <- 'z'
stopifnot(inherits(try(estimate_blind_pairs(bad,meta),silent=TRUE),'try-error'))
cat('PASS: deterministic company bootstrap, weighted estimators, uncertain handling, ID/weight validation; synthetic fixture only.\n')

scoped <- meta;scoped$stratum <- ifelse(scoped$stratum=='A','high/a','review_needed')
r <- estimate_blind_pairs(labels,scoped,B=1000L)
h <- r$summary[r$summary$scope=='high',]
stopifnot(all(h$population_pairs==400),all(h$n_pairs==4),abs(h$estimate[h$estimand=='confirmed_duplicate_share']-.5)<1e-12)
for(scope in unique(r$summary$scope)) {
 x <- r$summary[r$summary$scope==scope,]
 stopifnot(abs(sum(x$estimate[x$estimand %in% c('confirmed_duplicate_share','distinct_share','uncertain_share')])-1)<1e-12)
}
cat('PASS: per-stratum, pooled high and all-population scopes; mutually exclusive label shares.\n')
