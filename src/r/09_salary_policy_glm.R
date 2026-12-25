#!/usr/bin/env Rscript
# Controlled policy comparison; base R only. Does not overwrite historical outputs.
args <- commandArgs(TRUE)
stopifnot(length(args) == 3L)
legacy_dir <- args[1]; policy_dir <- args[2]; out <- args[3]
dir.create(out, recursive=TRUE, showWarnings=FALSE)
stopifnot(!file.exists(file.path(out,'glm_fit_comparison.csv')))
read_data <- function(path) {
 d <- read.csv(path, stringsAsFactors=FALSE, check.names=FALSE,
               colClasses=c(company_id_hash='character'), fileEncoding='UTF-8')
 d$year <- factor(as.character(d$year), levels=as.character(2022:2026))
 d$industry_bucket <- relevel(factor(d$industry_bucket),ref='Ngành khác')
 d
}
write_tbl <- function(d,name) write.csv(d,file.path(out,name),row.names=FALSE,na='',fileEncoding='UTF-8')
formula18 <- is_auto_dup ~ log_company_size + is_agency + has_req + is_unresolved_exp + log_desc_len + year + industry_bucket
fit_one <- function(d,formula,key) {
 warnings <- character()
 fit <- withCallingHandlers(glm(formula,data=d,family=binomial('logit')),
                            warning=function(w) {warnings <<- c(warnings,conditionMessage(w));invokeRestart('muffleWarning')})
 X <- model.matrix(fit); N <- nrow(X); p <- ncol(X)
 U <- rowsum(X*(fit$y-fit$fitted.values),group=d$company_id_hash,reorder=FALSE)
 G <- nrow(U); V <- summary(fit)$cov.unscaled
 cr1 <- (G/(G-1))*((N-1)/(N-p))*(V %*% crossprod(U) %*% V)
 se <- sqrt(diag(cr1)); b <- coef(fit)
 tbl <- data.frame(model=key,term=names(b),estimate=unname(b),cluster_se=unname(se),odds_ratio=exp(unname(b)),or_ci_low=exp(unname(b)-1.96*se),or_ci_high=exp(unname(b)+1.96*se),p_cluster=2*pnorm(-abs(b/se)),row.names=NULL)
 write_tbl(tbl,paste0(key,'_odds_ratios.csv'))
 summary <- data.frame(model=key,n_rows=N,n_company_clusters=G,n_predictor_columns=p-1,n_auto_dup=sum(d$is_auto_dup),auto_dup_rate=mean(d$is_auto_dup),null_deviance=fit$null.deviance,residual_deviance=fit$deviance,mcfadden_pseudo_r2=1-fit$deviance/fit$null.deviance,aic=fit$aic,converged=fit$converged,iterations=fit$iter,warnings=paste(unique(warnings),collapse=' | '))
 list(table=tbl,summary=summary)
}
old <- read_data(file.path(legacy_dir,'stage3_glm_dataset.csv'))
new <- read_data(file.path(policy_dir,'stage3_glm_dataset.csv'))
ext <- read_data(file.path(policy_dir,'glm_salary_extended_dataset.csv'))
ext$salary_status <- factor(ext$salary_status,levels=c('quantified','negotiable','missing_placeholder','other_unparsed'))
write_tbl(aggregate(cbind(n_redundant=is_auto_dup,n_kept=1-is_auto_dup)~salary_status,ext,sum),'salary_status_outcome_crosstab.csv')
a <- fit_one(old,formula18,'legacy_18')
b <- fit_one(new,formula18,'salary_v2_18')
c <- fit_one(ext,update(formula18,.~.+salary_status),'salary_v2_extended')
stopifnot(a$summary$n_predictor_columns==18,b$summary$n_predictor_columns==18,nrow(old)==606878,nrow(new)==606878)
write_tbl(rbind(a$summary,b$summary,c$summary),'glm_fit_comparison.csv')
cmp <- merge(a$table,b$table,by='term',suffixes=c('_legacy','_salary_v2'))
cmp$delta_estimate <- cmp$estimate_salary_v2-cmp$estimate_legacy
cmp$delta_odds_ratio <- cmp$odds_ratio_salary_v2-cmp$odds_ratio_legacy
write_tbl(cmp,'glm18_policy_comparison.csv')
# Validate re-fit of the frozen legacy data against the published coefficients.
published <- read.csv('outputs/r_tables/stage3_glm_odds_ratios.csv',stringsAsFactors=FALSE)
check <- merge(a$table,published,by='term',suffixes=c('_refit','_published'))
stopifnot(nrow(check)==nrow(published))
check$estimate_rounding_match <- abs(round(check$estimate_refit,6)-check$estimate_published)<1e-10
check$se_rounding_match <- abs(round(check$cluster_se_refit,6)-check$cluster_se_published)<1e-10
write_tbl(check,'legacy_refit_vs_published.csv')
stopifnot(all(check$estimate_rounding_match),all(check$se_rounding_match))
writeLines(c('PASS: legacy 18-column model re-fit matches published rounded beta and CR1 SE.',
             'Main comparison retains exactly 18 predictor columns and original references: year=2022, industry=Ngành khác.',
             'Extended model reference: salary_status=quantified. All inference describes system-generated redundancy labels; no causal interpretation.',
             'Warnings, convergence and sparse-category outcome counts are exported; salary separation must be examined.'),file.path(out,'verification.txt'))
print(rbind(a$summary,b$summary,c$summary))
