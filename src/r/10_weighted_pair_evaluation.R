#!/usr/bin/env Rscript
# Pure-R stratified estimates with company-cluster bootstrap.
# No estimates are emitted until every sampled pair has a supplied human label.
estimate_blind_pairs <- function(labels, metadata, B=1000L, seed=42L) {
 required <- c('pair_id','label'); meta_required <- c('pair_id','stratum','N_h','n_h','w_h','company_key')
 stopifnot(all(required %in% names(labels)),all(meta_required %in% names(metadata)))
 if(anyDuplicated(labels$pair_id)||anyDuplicated(metadata$pair_id)||!setequal(labels$pair_id,metadata$pair_id)) stop('Pair IDs must match exactly, uniquely.')
 d <- merge(metadata,labels[,required],by='pair_id',sort=FALSE)
 d$label <- trimws(tolower(d$label))
 if(anyNA(d$label)||any(!d$label %in% c('duplicate','distinct','uncertain'))) stop('All pairs require a human label: duplicate, distinct or uncertain.')
 for(h in unique(d$stratum)) {
  x <- d[d$stratum==h,]
  if(length(unique(x$N_h))!=1L||length(unique(x$n_h))!=1L||nrow(x)!=x$n_h[1]||any(x$N_h<x$n_h)||any(abs(x$w_h-x$N_h/x$n_h)>1e-9)) stop('Invalid stratum allocation or weights.')
 }
 # Blank company is isolated per pair rather than joining unrelated missing companies.
 bad <- is.na(d$company_key)|!nzchar(trimws(d$company_key))
 d$company_key[bad] <- paste0('unknown-pair:',d$pair_id[bad])
 agg <- function(mult, mask=rep(TRUE,nrow(d))) {
  w <- d$w_h*mult*as.numeric(mask)
  safe <- function(a,b) if(b>0) a/b else NA_real_
  c(confirmed_duplicate_share=safe(sum(w*(d$label=='duplicate')),sum(w)),
    uncertain_share=safe(sum(w*(d$label=='uncertain')),sum(w)),
    duplicate_share_among_resolved=safe(sum(w*(d$label=='duplicate')),sum(w*(d$label!='uncertain'))),
    duplicate_share_upper_bound=safe(sum(w*(d$label!='distinct')),sum(w)),
    distinct_share=safe(sum(w*(d$label=='distinct')),sum(w)),
    distinct_share_among_resolved=safe(sum(w*(d$label=='distinct')),sum(w*(d$label!='uncertain'))))
 }
 point <- agg(rep(1,nrow(d)))
 companies <- unique(d$company_key);G <- length(companies)
 if(G<2L) stop('At least two company clusters are required for bootstrap.')
 group <- match(d$company_key,companies)
 scopes <- list(all_candidates=rep(TRUE,nrow(d)),high=startsWith(d$stratum,'high/'))
 for(h in unique(d$stratum)) scopes[[h]] <- d$stratum==h
 scopes <- scopes[vapply(scopes,any,logical(1))]
 set.seed(seed)
 draws <- replicate(B,{
  multiplicity <- tabulate(sample.int(G,G,replace=TRUE),nbins=G)
  unlist(lapply(scopes,function(mask)agg(multiplicity[group],mask)),use.names=FALSE)
 })
 tables <- list(); k <- length(point)
 for(j in seq_along(scopes)) {
  mask <- scopes[[j]]; pt <- agg(rep(1,nrow(d)),mask)
  dd <- draws[((j-1)*k+1):(j*k),,drop=FALSE]
  ci <- t(apply(dd,1,quantile,probs=c(.025,.975),na.rm=TRUE,names=FALSE))
  population <- sum(vapply(split(d$N_h[mask],d$stratum[mask]),function(x)unique(x)[1],numeric(1)))
  tables[[j]] <- data.frame(scope=names(scopes)[j],estimand=names(pt),estimate=unname(pt),ci_low=ci[,1],ci_high=ci[,2],population_pairs=population,n_pairs=sum(mask),n_companies=length(unique(d$company_key[mask])),B=B,valid_bootstrap=apply(dd,1,function(x)sum(is.finite(x))),row.names=NULL)
 }
 table <- do.call(rbind,tables)
 by_stratum <- do.call(rbind,lapply(unique(d$stratum),function(h) {
  x <- d[d$stratum==h,]
  data.frame(stratum=h,N_h=x$N_h[1],n_h=nrow(x),w_h=x$w_h[1],duplicate=sum(x$label=='duplicate'),distinct=sum(x$label=='distinct'),uncertain=sum(x$label=='uncertain'))
 }))
 list(summary=table,strata=by_stratum,bootstrap=draws)
}
run_blind_evaluation <- function(args) {
 if(length(args)<3) stop('Usage: Rscript 10_weighted_pair_evaluation.R labels.csv metadata.csv NEW_output_dir [B]')
 out <- args[3];if(dir.exists(out)) stop('Refusing to overwrite an evaluation directory.')
 labels <- read.csv(args[1],stringsAsFactors=FALSE,fileEncoding='UTF-8',na.strings=NULL)
 meta <- read.csv(args[2],stringsAsFactors=FALSE,fileEncoding='UTF-8')
 result <- estimate_blind_pairs(labels,meta,B=if(length(args)>=4)as.integer(args[4])else 1000L)
 dir.create(out,recursive=TRUE)
 write.csv(result$summary,file.path(out,'weighted_estimates.csv'),row.names=FALSE)
 write.csv(result$strata,file.path(out,'stratum_label_counts.csv'),row.names=FALSE)
 writeLines(c('Estimator: sum(N_h/n_h * y)/sum(N_h/n_h) over the sampled finite population.',
 'Company clusters are resampled with replacement; original design weights remain fixed and ratio denominators are recomputed.',
 'uncertain is reported separately; resolved-only ratio is conditional and does not identify full-population precision.',
 'Confirmed duplicate share and its upper bound retain uncertain cases in the denominator.',
 'This sample covers retrieved candidates only: it cannot estimate recall or missed pairs outside the candidate population.',
 'CI is a company-cluster bootstrap approximation under informative unequal-probability sampling; it does not correct labeling error.'),file.path(out,'method.txt'))
}
if(sys.nframe()==0L) run_blind_evaluation(commandArgs(TRUE))
