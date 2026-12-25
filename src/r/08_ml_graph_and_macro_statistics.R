#!/usr/bin/env Rscript
# Stage 3 Deep R Statistical Modeling & Macro Visualization:
#   1. MLlib 5-Fold Group-CV summary & 1.11M real pair Three-Way Triage
#   2. Full-scale Graph Connected Components topology & Chain-Guard impact
#   3. Full-table Logistic Regression (GLM on 606,878 rows) with Exact
#      Company-Cluster-Robust Sandwich Standard Errors (CR1)
#   4. K-means Employer Archetype Clustering across 109,320 companies
#   5. Macro 3-Stage Distortion & Rank Correlation (Raw -> Exact -> Auto Graph)

args <- commandArgs(trailingOnly = TRUE)
root <- if (length(args)) args[[1]] else getwd()

bench_dir <- file.path(root, "outputs", "benchmarks")
table_dir <- file.path(root, "outputs", "r_tables")
fig_dir <- file.path(root, "outputs", "r_figures")
dir.create(table_dir, recursive = TRUE, showWarnings = FALSE)
dir.create(fig_dir, recursive = TRUE, showWarnings = FALSE)

suppressPackageStartupMessages(library(ggplot2))

read_utf8 <- function(path, colClasses = NA) {
  if (!file.exists(path)) stop("Thieu tep dau vao: ", path)
  read.csv(path, stringsAsFactors = FALSE, check.names = FALSE,
           fileEncoding = "UTF-8", na.strings = c("", "NA"), colClasses = colClasses)
}

write_utf8 <- function(df, path) {
  dir.create(dirname(path), recursive = TRUE, showWarnings = FALSE)
  con <- file(path, open = "wt", encoding = "UTF-8")
  on.exit(close(con), add = TRUE)
  write.csv(df, con, row.names = FALSE, na = "")
}

fmt_p <- function(p) {
  ifelse(is.na(p), "NA", ifelse(p < 1e-4, "< 0,0001", formatC(p, digits = 4, format = "f", decimal.mark = ",")))
}

fmt_num_vi <- function(x) {
  format(round(x), big.mark = ".", decimal.mark = ",", scientific = FALSE, trim = TRUE)
}

# --------------------------------------------------------------------------
# 1. MLlib Benchmark & Real 1.11M Pair Automated Three-Way Triage
# --------------------------------------------------------------------------
ml_models <- read_utf8(file.path(bench_dir, "stage3_ml_models.csv"))
ml_imps <- read_utf8(file.path(bench_dir, "stage3_ml_feature_importance.csv"))
ml_triage <- read_utf8(file.path(bench_dir, "stage3_ml_triage_real.csv"))

write_utf8(ml_models, file.path(table_dir, "stage3_ml_summary.csv"))

imp_top <- ml_imps[seq_len(min(10L, nrow(ml_imps))), , drop = FALSE]
imp_top <- imp_top[order(imp_top$rf_importance), , drop = FALSE]

triage_agg <- aggregate(pair_count ~ ml_decision + rule_status, data = ml_triage, FUN = sum)
dec_map <- c(
  "auto_merge" = "Tự động gộp (Auto-Merge)",
  "borderline_exception" = "Ngoại lệ giáp ranh (Borderline)",
  "auto_keep_separate" = "Tự giữ riêng (Auto-Keep)"
)
rule_map <- c("high" = "Qua 4 luật (high)", "review_needed" = "Cần rà soát (review_needed)")
triage_agg$dec_vi <- dec_map[triage_agg$ml_decision]
triage_agg$rule_vi <- rule_map[triage_agg$rule_status]
triage_agg$share <- triage_agg$pair_count / sum(triage_agg$pair_count) * 100
triage_agg <- triage_agg[order(triage_agg$share), , drop = FALSE]

facet_comb <- rbind(
  data.frame(
    panel = "A. Đóng góp 10 đặc trưng (Random Forest %)",
    label = as.character(imp_top$feature_label_vi),
    val = imp_top$rf_importance * 100,
    fill_grp = "Đặc trưng MLlib",
    text_lbl = sprintf("%.1f%%", imp_top$rf_importance * 100),
    stringsAsFactors = FALSE
  ),
  data.frame(
    panel = "B. Phân luồng 1.113.112 cặp thật (% tổng cặp)",
    label = paste0(triage_agg$dec_vi, "\n[", triage_agg$rule_vi, "]"),
    val = triage_agg$share,
    fill_grp = as.character(triage_agg$rule_vi),
    text_lbl = sprintf("%s (%.1f%%)", fmt_num_vi(triage_agg$pair_count), triage_agg$share),
    stringsAsFactors = FALSE
  )
)
facet_comb$label <- factor(facet_comb$label, levels = unique(facet_comb$label))
facet_comb$panel <- factor(facet_comb$panel, levels = unique(facet_comb$panel))

rf_row <- ml_models[ml_models$model_key == "random_forest", , drop = FALSE]
gbt_row <- ml_models[ml_models$model_key == "gbt_classifier", , drop = FALSE]
ml_sub <- sprintf(
  "Group-CV 5-fold (1.200 cặp IT): RF AUC=%.4f F1=%.4f · GBT AUC=%.4f F1=%.4f · S7 gộp nhầm=0/200",
  rf_row$auc_roc[1], rf_row$f1[1], gbt_row$auc_roc[1], gbt_row$f1[1]
)

p_ml <- ggplot(facet_comb, aes(x = val, y = label, fill = fill_grp)) +
  geom_col(orientation = "y", width = 0.66) +
  geom_text(aes(label = text_lbl), hjust = -0.06, size = 2.9, color = "#0f172a") +
  facet_wrap(~ panel, scales = "free", ncol = 2) +
  scale_fill_manual(values = c(
    "Đặc trưng MLlib" = "#1488DB",
    "Qua 4 luật (high)" = "#059669",
    "Cần rà soát (review_needed)" = "#d97706"
  )) +
  scale_x_continuous(expand = expansion(mult = c(0, 0.44))) +
  labs(
    title = "Mô hình MLlib phân loại đa đặc trưng và Phân luồng tự động toàn tập",
    subtitle = ml_sub,
    x = "Tỷ lệ (%)", y = NULL, fill = NULL
  ) +
  theme_minimal(base_family = "sans", base_size = 10.5) +
  theme(
    legend.position = "bottom",
    plot.title = element_text(face = "bold", size = 12.2),
    plot.subtitle = element_text(size = 8.9, color = "#475569"),
    strip.text = element_text(face = "bold", size = 10.2),
    panel.grid.minor = element_blank(),
    plot.margin = margin(10, 22, 10, 10)
  )
ggsave(file.path(fig_dir, "stage3_ml_triage_and_importance.png"), p_ml,
       width = 11.6, height = 5.4, dpi = 300, bg = "white")

# --------------------------------------------------------------------------
# 2. Graph Connected Components Topology & Chain-Guard Sensitivity
# --------------------------------------------------------------------------
sens <- read_utf8(file.path(bench_dir, "stage3_graph_sensitivity.csv"))
c_hist <- read_utf8(file.path(bench_dir, "stage3_graph_cluster_sizes.csv"))
write_utf8(sens, file.path(table_dir, "stage3_graph_topology.csv"))

sens$cfg_label <- ifelse(
  sens$chain_guard %in% c("True", "TRUE", "1"),
  "τ≥0,80 + Chặn bắc cầu (≥0,90)",
  sprintf("Ngưỡng τ ≥ %.2f (thô)", sens$min_jaccard)
)
# Order bottom-to-top for Panel A
sens_order <- rev(c(sprintf("Ngưỡng τ ≥ %.2f (thô)", c(0.80, 0.85, 0.90, 0.95)), "τ≥0,80 + Chặn bắc cầu (≥0,90)"))
sens <- sens[match(sens_order, sens$cfg_label), , drop = FALSE]

c_ge2 <- c_hist[c_hist$cluster_size >= 2, , drop = FALSE]
c_ge2 <- c_ge2[order(c_ge2$cluster_size), , drop = FALSE]
c_ge2$bucket <- ifelse(c_ge2$cluster_size == 2, "2 tin",
                ifelse(c_ge2$cluster_size == 3, "3 tin",
                ifelse(c_ge2$cluster_size == 4, "4 tin",
                ifelse(c_ge2$cluster_size <= 10, "5–10 tin",
                ifelse(c_ge2$cluster_size <= 25, "11–25 tin", "> 25 tin")))))
b_agg <- aggregate(cbind(n_clusters, total_jobs) ~ bucket, data = c_ge2, FUN = sum)
b_levels <- rev(c("2 tin", "3 tin", "4 tin", "5–10 tin", "11–25 tin", "> 25 tin"))
b_agg <- b_agg[match(b_levels[b_levels %in% b_agg$bucket], b_agg$bucket), , drop = FALSE]

graph_panel_df <- rbind(
  data.frame(
    panel = "A. Nhạy ngưỡng đồ thị & Tác động khóa bắc cầu (tin gộp)",
    y_lbl = as.character(sens$cfg_label),
    x_val = sens$n_removed_near_dups,
    lbl_txt = sprintf("%s tin (max %d)", fmt_num_vi(sens$n_removed_near_dups), sens$max_component_size),
    grp = ifelse(sens$chain_guard %in% c("True", "TRUE", "1"), "Chuẩn vận hành", "Khảo sát ngưỡng"),
    stringsAsFactors = FALSE
  ),
  data.frame(
    panel = "B. Phân phối cụm hợp nhất hoàn chỉnh (cụm ≥ 2 tin)",
    y_lbl = as.character(b_agg$bucket),
    x_val = b_agg$n_clusters,
    lbl_txt = sprintf("%s cụm (%s tin)", fmt_num_vi(b_agg$n_clusters), fmt_num_vi(b_agg$total_jobs)),
    grp = "Cụm sau Tầng 1 + Đồ thị",
    stringsAsFactors = FALSE
  )
)
graph_panel_df$y_lbl <- factor(graph_panel_df$y_lbl, levels = unique(graph_panel_df$y_lbl))
graph_panel_df$panel <- factor(graph_panel_df$panel, levels = unique(graph_panel_df$panel))

raw_080 <- sens[sens$config == "tau_0.80", , drop = FALSE]
grd_080 <- sens[sens$config == "tau_0.80_chain_guarded", , drop = FALSE]
g_sub <- sprintf(
  "Đồ thị τ=0,80 + Chặn bắc cầu: %s thành phần ≥2 tin, gộp %s tin gần trùng (max cụm từ %d → %d, cụm thưa %d → %d)",
  fmt_num_vi(grd_080$n_components), fmt_num_vi(grd_080$n_removed_near_dups),
  raw_080$max_component_size, grd_080$max_component_size,
  raw_080$n_sparse_components, grd_080$n_sparse_components
)

p_graph <- ggplot(graph_panel_df, aes(x = x_val, y = y_lbl, fill = grp)) +
  geom_col(orientation = "y", width = 0.65) +
  geom_text(aes(label = lbl_txt), hjust = -0.06, size = 2.9, color = "#0f172a") +
  facet_wrap(~ panel, scales = "free", ncol = 2) +
  scale_fill_manual(values = c(
    "Chuẩn vận hành" = "#059669",
    "Khảo sát ngưỡng" = "#64748b",
    "Cụm sau Tầng 1 + Đồ thị" = "#1488DB"
  )) +
  scale_x_continuous(expand = expansion(mult = c(0, 0.46))) +
  labs(
    title = "Phân giải đồ thị Connected Components & Kiểm soát bắc cầu trên 490.331 cạnh High",
    subtitle = g_sub,
    x = "Số lượng", y = NULL, fill = NULL
  ) +
  theme_minimal(base_family = "sans", base_size = 10.5) +
  theme(
    legend.position = "bottom",
    plot.title = element_text(face = "bold", size = 12),
    plot.subtitle = element_text(size = 8.9, color = "#475569"),
    strip.text = element_text(face = "bold", size = 10.2),
    panel.grid.minor = element_blank(),
    plot.margin = margin(10, 22, 10, 10)
  )
ggsave(file.path(fig_dir, "stage3_graph_topology.png"), p_graph,
       width = 11.6, height = 5.2, dpi = 300, bg = "white")

# --------------------------------------------------------------------------
# 3. Full-Scale GLM (606,878 rows) with Exact Cluster-Robust Sandwich SE
# --------------------------------------------------------------------------
glm_df <- read_utf8(file.path(bench_dir, "stage3_glm_dataset.csv"),
                    colClasses = c(company_id_hash = "character"))
glm_df$year <- factor(as.character(glm_df$year), levels = c("2022", "2023", "2024", "2025", "2026"))
glm_df$industry_bucket <- factor(glm_df$industry_bucket)
glm_df$industry_bucket <- stats::relevel(glm_df$industry_bucket, ref = "Ngành khác")

sal_tbl <- aggregate(
  cbind(n_auto_dup = is_auto_dup, n_kept = 1L - is_auto_dup) ~ has_salary,
  data = glm_df,
  FUN = sum
)
sal_tbl$n_total <- sal_tbl$n_auto_dup + sal_tbl$n_kept
sal_tbl$auto_dup_rate <- round(sal_tbl$n_auto_dup / sal_tbl$n_total, 6)
sal_tbl <- sal_tbl[, c("has_salary", "n_total", "n_kept", "n_auto_dup", "auto_dup_rate")]
write_utf8(sal_tbl, file.path(table_dir, "stage3_glm_salary_separation.csv"))

fit <- stats::glm(
  is_auto_dup ~ log_company_size + is_agency + has_req + is_unresolved_exp + log_desc_len + year + industry_bucket,
  data = glm_df,
  family = stats::binomial(link = "logit")
)

X <- stats::model.matrix(fit)
res_resp <- fit$y - fit$fitted.values
U <- base::rowsum(X * res_resp, group = glm_df$company_id_hash, reorder = FALSE)
G <- nrow(U)
N <- nrow(X)
p <- ncol(X)
V_model <- summary(fit)$cov.unscaled
adj <- (G / (G - 1)) * ((N - 1) / (N - p))
V_cluster <- adj * (V_model %*% base::crossprod(U) %*% V_model)
se_cl <- sqrt(diag(V_cluster))
beta_hat <- stats::coef(fit)
z_cl <- beta_hat / se_cl
p_cl <- 2 * stats::pnorm(-abs(z_cl))

term_names <- names(beta_hat)
translate_term <- function(tm) {
  if (tm == "(Intercept)") return("Hệ số chặn (2022, Ngành khác)")
  if (tm == "log_company_size") return("Quy mô công ty: log(1 + n_raw)")
  if (tm == "is_agency") return("Đơn vị tuyển hộ (agency_name_hint)")
  if (tm == "has_salary") return("Có thông tin mức lương")
  if (tm == "has_req") return("Có nội dung yêu cầu ứng viên")
  if (tm == "is_unresolved_exp") return("Nhãn kinh nghiệm 'Không' (unresolved)")
  if (tm == "log_desc_len") return("Độ dài mô tả: log(1 + số ký tự)")
  if (startsWith(tm, "year")) return(paste0("Năm ", sub("^year", "", tm), " (so với 2022)"))
  if (startsWith(tm, "industry_bucket")) return(paste0("Ngành: ", sub("^industry_bucket", "", tm)))
  tm
}

glm_or_tbl <- data.frame(
  term = term_names,
  label_vi = vapply(term_names, translate_term, character(1)),
  estimate = round(unname(beta_hat), 6),
  cluster_se = round(unname(se_cl), 6),
  odds_ratio = round(exp(unname(beta_hat)), 4),
  or_ci_low = round(exp(unname(beta_hat - 1.96 * se_cl)), 4),
  or_ci_high = round(exp(unname(beta_hat + 1.96 * se_cl)), 4),
  z_cluster = round(unname(z_cl), 3),
  p_cluster = unname(p_cl),
  p_display = fmt_p(unname(p_cl)),
  stringsAsFactors = FALSE
)
write_utf8(glm_or_tbl, file.path(table_dir, "stage3_glm_odds_ratios.csv"))

fit_summary <- data.frame(
  n_rows = N,
  n_company_clusters = G,
  n_auto_dup = sum(glm_df$is_auto_dup),
  auto_dup_rate = round(mean(glm_df$is_auto_dup), 6),
  null_deviance = round(fit$null.deviance, 2),
  residual_deviance = round(fit$deviance, 2),
  mcfadden_pseudo_r2 = round(1 - fit$deviance / fit$null.deviance, 6),
  aic = round(fit$aic, 2),
  stringsAsFactors = FALSE
)
write_utf8(fit_summary, file.path(table_dir, "stage3_glm_fit.csv"))

fp_df <- glm_or_tbl[
  glm_or_tbl$term != "(Intercept)" &
    is.finite(glm_or_tbl$or_ci_low) & glm_or_tbl$or_ci_low > 0 &
    is.finite(glm_or_tbl$or_ci_high),
  ,
  drop = FALSE
]
fp_df$dir <- ifelse(fp_df$odds_ratio >= 1.0, "Tăng tỷ lệ trùng (OR ≥ 1)", "Giảm tỷ lệ trùng (OR < 1)")
fp_df <- fp_df[order(fp_df$odds_ratio), , drop = FALSE]
fp_df$label_vi <- factor(fp_df$label_vi, levels = fp_df$label_vi)

p_glm <- ggplot(fp_df, aes(x = odds_ratio, y = label_vi, xmin = or_ci_low, xmax = or_ci_high, color = dir)) +
  geom_vline(xintercept = 1.0, linetype = "dashed", color = "#475569", linewidth = 0.75) +
  geom_errorbar(orientation = "y", width = 0.28, linewidth = 0.85) +
  geom_point(size = 2.8) +
  geom_text(aes(x = or_ci_high, label = sprintf("OR=%.2f", odds_ratio)),
            hjust = -0.14, vjust = 0.5, size = 3.4, show.legend = FALSE) +
  scale_x_log10(expand = expansion(mult = c(0.08, 0.30))) +
  scale_color_manual(values = c("Tăng tỷ lệ trùng (OR ≥ 1)" = "#d97706", "Giảm tỷ lệ trùng (OR < 1)" = "#1488DB")) +
  labs(
    title = "Hồi quy Logistic (GLM) các yếu tố gắn với nhãn dư tự động",
    subtitle = sprintf("N = %s tin · %s cụm công ty (CR1) · Loại has_salary do phân tách · pseudo-R² = %.4f",
                       fmt_num_vi(N), fmt_num_vi(G), fit_summary$mcfadden_pseudo_r2[1]),
    x = "Adjusted Odds Ratio (thang log10, 95% Cluster-Robust CI)", y = NULL, color = NULL
  ) +
  theme_minimal(base_family = "sans", base_size = 11.5) +
  theme(
    legend.position = "bottom",
    plot.title.position = "plot",
    plot.title = element_text(face = "bold", size = 12.4),
    plot.subtitle = element_text(size = 9.6, color = "#475569"),
    panel.grid.minor = ggplot2::element_blank(),
    plot.margin = margin(10, 28, 10, 10)
  )
ggsave(file.path(fig_dir, "stage3_glm_forest_plot.png"), p_glm,
       width = 11.2, height = 6.5, dpi = 300, bg = "white")

# --------------------------------------------------------------------------
# 4. K-Means Employer Archetype Clustering Across 109,320 Companies
# --------------------------------------------------------------------------
comp <- read_utf8(file.path(bench_dir, "stage3_company_profiles.csv"))
comp$log_raw <- log1p(as.numeric(comp$n_raw))
comp$total_dup_rate <- as.numeric(comp$total_dup_rate)
comp$pct_unresolved_exp <- as.numeric(comp$pct_unresolved_exp)
comp$log_med_desc <- log1p(as.numeric(comp$median_desc_len))
comp$n_years_active <- as.numeric(comp$n_years_active)

mat_km <- scale(as.matrix(comp[, c("log_raw", "total_dup_rate", "pct_unresolved_exp", "log_med_desc", "n_years_active")]))

set.seed(42)
elbow_rows <- lapply(2:6, function(k) {
  km <- stats::kmeans(mat_km, centers = k, nstart = 10, iter.max = 50)
  data.frame(k = k, tot_withinss = round(km$tot.withinss, 1),
             betweenss_ratio = round(km$betweenss / km$totss, 4), stringsAsFactors = FALSE)
})
write_utf8(do.call(rbind, elbow_rows), file.path(table_dir, "stage3_kmeans_elbow.csv"))

set.seed(42)
km4 <- stats::kmeans(mat_km, centers = 4, nstart = 25, iter.max = 60)
comp$cluster <- km4$cluster
comp$n_removed <- comp$n_raw - comp$n_auto_final

arch_raw <- do.call(rbind, lapply(1:4, function(cid) {
  sub <- comp[comp$cluster == cid, , drop = FALSE]
  data.frame(
    cluster_id = cid,
    n_companies = nrow(sub),
    total_raw_jobs = sum(sub$n_raw),
    total_auto_final = sum(sub$n_auto_final),
    total_dups_removed = sum(sub$n_removed),
    mean_n_raw = round(mean(sub$n_raw), 2),
    mean_dup_rate = round(sum(sub$n_removed) / sum(sub$n_raw), 4),
    mean_med_desc = round(mean(as.numeric(sub$median_desc_len), na.rm = TRUE), 1),
    mean_years_active = round(mean(as.numeric(sub$n_years_active), na.rm = TRUE), 2),
    mean_unresolved_rate = round(mean(sub$pct_unresolved_exp), 4),
    mean_agency_rate = round(mean(sub$is_agency), 4),
    stringsAsFactors = FALSE
  )
}))
arch_raw <- arch_raw[order(-arch_raw$mean_dup_rate, -arch_raw$mean_n_raw), , drop = FALSE]
idx_hi_dup <- which.max(arch_raw$mean_dup_rate)
rem_idx <- setdiff(seq_len(4L), idx_hi_dup)
idx_hi_unres <- rem_idx[which.max(arch_raw$mean_unresolved_rate[rem_idx])]
rem_idx2 <- setdiff(rem_idx, idx_hi_unres)

arch_names <- character(4L)
arch_names[idx_hi_dup] <- "Nhóm 1: Tái đăng dày đặc, ngắn hạn"
arch_names[idx_hi_unres] <- "Nhóm 2: Khuyết nhãn kinh nghiệm ('Không')"
if (abs(arch_raw$mean_years_active[rem_idx2[1]] - arch_raw$mean_years_active[rem_idx2[2]]) >= 0.4) {
  i_hi <- if (arch_raw$mean_years_active[rem_idx2[1]] >= arch_raw$mean_years_active[rem_idx2[2]]) rem_idx2[1] else rem_idx2[2]
  i_lo <- setdiff(rem_idx2, i_hi)[1]
  arch_names[i_hi] <- "Nhóm 3: Doanh nghiệp lớn hoạt động nhiều năm"
  arch_names[i_lo] <- "Nhóm 4: Tuyển dụng nhỏ lẻ, hầu như không trùng"
} else {
  i_hi <- if (arch_raw$mean_med_desc[rem_idx2[1]] >= arch_raw$mean_med_desc[rem_idx2[2]]) rem_idx2[1] else rem_idx2[2]
  i_lo <- setdiff(rem_idx2, i_hi)[1]
  arch_names[i_hi] <- "Nhóm 3: Doanh nghiệp mô tả chi tiết"
  arch_names[i_lo] <- "Nhóm 4: Tuyển dụng nhỏ lẻ, tin ngắn gọn"
}
arch_raw$archetype <- arch_names
arch_raw$share_companies <- round(arch_raw$n_companies / sum(arch_raw$n_companies), 4)
arch_raw$share_raw_jobs <- round(arch_raw$total_raw_jobs / sum(arch_raw$total_raw_jobs), 4)
arch_raw$share_dups_removed <- round(arch_raw$total_dups_removed / sum(arch_raw$total_dups_removed), 4)
arch_raw <- arch_raw[order(arch_raw$archetype), , drop = FALSE]
write_utf8(arch_raw, file.path(table_dir, "stage3_company_archetypes.csv"))

arch_plot <- rbind(
  data.frame(archetype = arch_raw$archetype, metric = "Tỷ phần số công ty (%)", val = arch_raw$share_companies * 100),
  data.frame(archetype = arch_raw$archetype, metric = "Tỷ phần tin gốc (%)", val = arch_raw$share_raw_jobs * 100),
  data.frame(archetype = arch_raw$archetype, metric = "Tỷ phần tin trùng bị gộp (%)", val = arch_raw$share_dups_removed * 100)
)
arch_plot$archetype <- factor(arch_plot$archetype, levels = rev(arch_raw$archetype))
arch_plot$metric <- factor(arch_plot$metric, levels = c("Tỷ phần số công ty (%)", "Tỷ phần tin gốc (%)", "Tỷ phần tin trùng bị gộp (%)"))

p_arch <- ggplot(arch_plot, aes(x = val, y = archetype, fill = metric)) +
  geom_col(orientation = "y", position = position_dodge(width = 0.72), width = 0.64) +
  geom_text(aes(label = sprintf("%.1f%%", val)),
            position = position_dodge(width = 0.72), hjust = -0.1, size = 2.9, color = "#0f172a") +
  scale_fill_manual(values = c(
    "Tỷ phần số công ty (%)" = "#64748b",
    "Tỷ phần tin gốc (%)" = "#1488DB",
    "Tỷ phần tin trùng bị gộp (%)" = "#d97706"
  )) +
  scale_x_continuous(expand = expansion(mult = c(0, 0.28))) +
  labs(
    title = "Phân cụm K-Means 4 hình mẫu doanh nghiệp tuyển dụng trên Tinix (K = 4)",
    subtitle = sprintf("Gom nhóm %s cụm công ty theo quy mô, tỷ lệ trùng, độ dài mô tả, số năm hoạt động và nhãn 'Không'", fmt_num_vi(nrow(comp))),
    x = "Tỷ phần toàn tập (%)", y = NULL, fill = NULL
  ) +
  theme_minimal(base_family = "sans", base_size = 10.6) +
  theme(
    legend.position = "bottom",
    plot.title = element_text(face = "bold", size = 12.2),
    plot.subtitle = element_text(size = 8.9, color = "#475569"),
    panel.grid.minor = element_blank(),
    plot.margin = margin(10, 26, 10, 10)
  )
ggsave(file.path(fig_dir, "stage3_company_archetypes.png"), p_arch,
       width = 11.4, height = 5.0, dpi = 300, bg = "white")

# --------------------------------------------------------------------------
# 5. Macro 3-Stage Distortion & Rank Correlation (Raw -> Exact -> Auto Graph)
# --------------------------------------------------------------------------
macro <- read_utf8(file.path(bench_dir, "stage3_before_after_macro.csv"))
for (col in c("raw_count", "exact_count", "auto_final_count")) macro[[col]] <- as.numeric(macro[[col]])

macro$total_removed <- macro$raw_count - macro$auto_final_count
macro$total_reduction_pct <- ifelse(macro$raw_count > 0, (macro$total_removed / macro$raw_count) * 100, 0)
macro$inflation_vs_auto_pct <- ifelse(macro$auto_final_count > 0, ((macro$raw_count - macro$auto_final_count) / macro$auto_final_count) * 100, 0)

dim_rows <- list()
for (dim_name in c("year", "industry", "location", "experience_norm", "salary_disclosed")) {
  sub <- macro[macro$dimension == dim_name, , drop = FALSE]
  sub <- sub[order(-sub$raw_count), , drop = FALSE]
  if (dim_name %in% c("industry", "location")) sub <- sub[seq_len(min(20L, nrow(sub))), , drop = FALSE]
  r_raw <- rank(-sub$raw_count, ties.method = "min")
  r_auto <- rank(-sub$auto_final_count, ties.method = "min")
  max_shift <- max(abs(r_raw - r_auto))
  sp_est <- if (nrow(sub) >= 3L) suppressWarnings(unname(stats::cor.test(sub$raw_count, sub$auto_final_count, method = "spearman", exact = FALSE)$estimate)) else NA_real_
  kd_est <- if (nrow(sub) >= 3L) suppressWarnings(unname(stats::cor.test(sub$raw_count, sub$auto_final_count, method = "kendall", exact = FALSE)$estimate)) else NA_real_
  top_inf <- sub[which.max(sub$inflation_vs_auto_pct), , drop = FALSE]
  dim_rows[[length(dim_rows) + 1L]] <- data.frame(
    dimension = dim_name,
    n_groups_evaluated = nrow(sub),
    raw_sum = sum(sub$raw_count),
    exact_sum = sum(sub$exact_count),
    auto_final_sum = sum(sub$auto_final_count),
    total_reduction_pct = round((sum(sub$raw_count) - sum(sub$auto_final_count)) / sum(sub$raw_count) * 100, 3),
    max_group_inflation_pct = round(top_inf$inflation_vs_auto_pct[1], 2),
    most_inflated_group = top_inf$group_value[1],
    max_abs_rank_shift = max_shift,
    spearman_rho = round(sp_est, 4),
    kendall_tau = round(kd_est, 4),
    stringsAsFactors = FALSE
  )
}
write_utf8(do.call(rbind, dim_rows), file.path(table_dir, "stage3_macro_distortion.csv"))

yr_sub <- macro[macro$dimension == "year", , drop = FALSE]
yr_sub <- yr_sub[order(yr_sub$group_value), , drop = FALSE]
ind_sub <- macro[macro$dimension == "industry", , drop = FALSE]
ind_sub <- ind_sub[order(-ind_sub$raw_count), , drop = FALSE][seq_len(min(8L, nrow(ind_sub))), , drop = FALSE]

shorten <- function(x, n = 28L) ifelse(nchar(x) > n, paste0(substr(x, 1L, n - 1L), "…"), x)
make_long <- function(df, pnl) {
  df$g <- shorten(df$group_value, 28L)
  rbind(
    data.frame(panel = pnl, group = df$g, stage = "1. Dữ liệu gốc (606.878)", val = df$raw_count / 1000),
    data.frame(panel = pnl, group = df$g, stage = "2. Sau Tầng 1 Exact Hash", val = df$exact_count / 1000),
    data.frame(panel = pnl, group = df$g, stage = "3. Sau Tự động Hợp nhất Đồ thị", val = df$auto_final_count / 1000)
  )
}
m_plot <- rbind(
  make_long(yr_sub, "A. Theo năm thu thập (2022–2026)"),
  make_long(ind_sub[rev(seq_len(nrow(ind_sub))), ], "B. Top 8 nhóm ngành lớn nhất")
)
m_plot$stage <- factor(m_plot$stage, levels = c("1. Dữ liệu gốc (606.878)", "2. Sau Tầng 1 Exact Hash", "3. Sau Tự động Hợp nhất Đồ thị"))
m_plot$panel <- factor(m_plot$panel, levels = unique(m_plot$panel))
m_plot$group <- factor(m_plot$group, levels = unique(m_plot$group))

tot_raw <- sum(yr_sub$raw_count)
tot_ex <- sum(yr_sub$exact_count)
tot_au <- sum(yr_sub$auto_final_count)
macro_sub <- sprintf(
  "Tổng toàn hệ thống: %s (gốc) → %s (sau Tầng 1, -%.2f%%) → %s (tự động hoàn chỉnh, -%.2f%%)",
  fmt_num_vi(tot_raw), fmt_num_vi(tot_ex), (tot_raw - tot_ex) / tot_raw * 100,
  fmt_num_vi(tot_au), (tot_raw - tot_au) / tot_raw * 100
)

p_macro <- ggplot(m_plot, aes(x = val, y = group, fill = stage)) +
  geom_col(orientation = "y", position = position_dodge(width = 0.76), width = 0.68) +
  facet_wrap(~ panel, scales = "free", ncol = 2) +
  scale_fill_manual(values = c(
    "1. Dữ liệu gốc (606.878)" = "#94a3b8",
    "2. Sau Tầng 1 Exact Hash" = "#1488DB",
    "3. Sau Tự động Hợp nhất Đồ thị" = "#059669"
  )) +
  labs(
    title = "Hiệu quả khử trùng đa tầng trên bức tranh thị trường Tinix 2022–2026",
    subtitle = macro_sub,
    x = "Số lượng tin đăng (nghìn tin)", y = NULL, fill = NULL
  ) +
  theme_minimal(base_family = "sans", base_size = 10.5) +
  theme(
    legend.position = "bottom",
    plot.title = element_text(face = "bold", size = 12.2),
    plot.subtitle = element_text(size = 9.0, color = "#475569"),
    strip.text = element_text(face = "bold", size = 10.2),
    panel.grid.minor = element_blank(),
    plot.margin = margin(10, 16, 10, 10)
  )
ggsave(file.path(fig_dir, "stage3_macro_before_after.png"), p_macro,
       width = 11.4, height = 5.4, dpi = 300, bg = "white")

cat("Stage 3 R deep statistics and 5 visualization figures completed.\n")
