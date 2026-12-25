#!/usr/bin/env Rscript
# Plot verified coefficient and annotation tables; never refit models or alter CSV.
suppressPackageStartupMessages(library(ggplot2))
args <- commandArgs(TRUE)
root <- if(length(args)) args[1] else getwd()
only <- if(length(args) > 1L) args[2] else 'all'
stopifnot(only %in% c('all', 'glm', 'weighted'))
out <- file.path(root,'report','figures');dir.create(out,recursive=TRUE,showWarnings=FALSE)
if (only %in% c('all', 'glm')) {
g <- read.csv(file.path(root,'outputs/canonical_migration/tinix-salary-v2-20261225/glm/salary_v2_18_odds_ratios.csv'),stringsAsFactors=FALSE)
l <- read.csv(file.path(root,'outputs/r_tables/stage3_glm_odds_ratios.csv'),stringsAsFactors=FALSE)
g <- merge(g,l[,c('term','label_vi')],by='term');g <- g[g$term!='(Intercept)',];g <- g[order(g$odds_ratio),]
g$label_vi <- factor(g$label_vi,levels=g$label_vi)
p <- ggplot(g,aes(odds_ratio,label_vi,xmin=or_ci_low,xmax=or_ci_high))+geom_vline(xintercept=1,linetype=2,color='grey50')+geom_errorbar(orientation='y',width=.25,linewidth=.7)+geom_point(size=2.5,color='#1267a2')+scale_x_log10()+labs(x='Odds ratio và khoảng tin cậy 95% theo công ty',y=NULL)+theme_minimal(base_size=15)+theme(panel.grid.minor=element_blank(),plot.margin=margin(10,18,10,8))
ggsave(file.path(out,'glm_salary_v2_forest.png'),p,width=10,height=7,dpi=300,bg='white')
}
if (only %in% c('all', 'weighted')) {
d <- read.csv(file.path(root,'outputs/eval/labeled_evaluation_20261225/weighted_estimates.csv'),stringsAsFactors=FALSE)
d <- d[d$estimand=='confirmed_duplicate_share',]
names <- c('high/auto_merge'='High: RF đề xuất gộp (n=70)','high/borderline_exception'='High: RF giáp ranh (n=50)','high/auto_keep_separate'='High: RF giữ riêng (n=30)','review_needed'='Cần rà soát (n=50)','high'='Toàn nhóm high (n=150)','all_candidates'='Toàn bộ ứng viên (n=200)')
d$label <- factor(unname(names[d$scope]),levels=rev(unname(names)))
p <- ggplot(d,aes(100*estimate,label,xmin=100*ci_low,xmax=100*ci_high))+geom_errorbar(orientation='y',width=.2,linewidth=.8)+geom_point(size=3,color='#1267a2')+scale_x_continuous(limits=c(0,100),breaks=seq(0,100,20))+labs(x='Tỷ lệ duplicate xác nhận (%) và CI 95% theo công ty',y=NULL)+theme_minimal(base_size=15)+theme(panel.grid.minor=element_blank(),plot.margin=margin(10,18,10,36))
ggsave(file.path(out,'weighted_natural_pair_evaluation.png'),p,width=10,height=4.5,dpi=300,bg='white')
}
cat('PLOTS_FROM_VERIFIED_TABLES_PASS:', only, '\n')
