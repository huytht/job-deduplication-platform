#!/usr/bin/env Rscript
# Stage 1 Advanced R Statistical Analysis & Inference:
#   1. Lorenz curves & Gini coefficients for data skew (company & exact cluster level)
#   2. Formal hypothesis tests (Chi-square + Cramer's V, Cluster Bootstrap diff,
#      Wilcoxon rank-sum, McNemar paired tests on Huong 0B)
#   3. Demand inflation bias & rank stability (Spearman rho, Kendall tau)
#   4. Attribute rule attribution & sole-trigger analysis on real IT candidates

args <- commandArgs(trailingOnly = TRUE)
root <- if (length(args)) args[[1]] else getwd()

bench_dir <- file.path(root, "outputs", "benchmarks")
input_dir <- file.path(root, "outputs", "r_inputs")
table_dir <- file.path(root, "outputs", "r_tables")
fig_dir <- file.path(root, "outputs", "r_figures")
dir.create(table_dir, recursive = TRUE, showWarnings = FALSE)
dir.create(fig_dir, recursive = TRUE, showWarnings = FALSE)

suppressPackageStartupMessages(library(ggplot2))

read_utf8 <- function(path) {
  if (!file.exists(path)) stop("Thieu tep dau vao: ", path)
  read.csv(path, stringsAsFactors = FALSE, check.names = FALSE,
           fileEncoding = "UTF-8", na.strings = character())
}

write_utf8 <- function(df, path) {
  dir.create(dirname(path), recursive = TRUE, showWarnings = FALSE)
  con <- file(path, open = "wt", encoding = "UTF-8")
  on.exit(close(con), add = TRUE)
  write.csv(df, con, row.names = FALSE)
}

as_bool <- function(x) {
  tolower(trimws(as.character(x))) %in% c("true", "1", "t", "yes")
}

fmt_p <- function(p) {
  if (is.na(p)) return("NA")
  if (p < 1e-4) return("< 0,0001")
  formatC(p, digits = 4, format = "f", decimal.mark = ",")
}

gini_coeff <- function(x) {
  x <- sort(as.numeric(x[is.finite(x) & x >= 0]))
  n <- length(x)
  total <- sum(x)
  if (n < 2L || total == 0) return(NA_real_)
  idx <- seq_len(n)
  (2 * sum(idx * x)) / (n * total) - (n + 1) / n
}

top_share <- function(x, frac) {
  x <- sort(as.numeric(x[is.finite(x) & x >= 0]), decreasing = TRUE)
  n <- length(x)
  total <- sum(x)
  if (!n || total == 0) return(NA_real_)
  k <- max(1L, as.integer(ceiling(n * frac)))
  sum(x[seq_len(k)]) / total
}

lorenz_points <- function(x, label, n_grid = 400L) {
  x <- sort(as.numeric(x[is.finite(x) & x >= 0]))
  n <- length(x)
  total <- sum(x)
  cum_x <- c(0, seq_len(n) / n)
  cum_y <- c(0, cumsum(x) / total)
  idx <- unique(round(seq(1L, length(cum_x), length.out = min(n_grid + 1L, length(cum_x)))))
  data.frame(
    metric = label,
    pop_share = cum_x[idx],
    val_share = cum_y[idx],
    stringsAsFactors = FALSE
  )
}

# --------------------------------------------------------------------------
# 1. Lorenz Curve & Gini Coefficient (Data Skew Quantification)
# --------------------------------------------------------------------------
companies <- read_utf8(file.path(input_dir, "company_bootstrap.csv"))
companies$all_n_raw <- as.numeric(companies$all_n_raw)
companies$all_n_redundant <- as.numeric(companies$all_n_redundant)
companies$it_n_raw <- as.numeric(companies$it_n_raw)
companies$it_n_redundant <- as.numeric(companies$it_n_redundant)
companies$all_internal_pairs <- companies$all_n_raw * (companies$all_n_raw - 1) / 2

exact_clusters <- read_utf8(file.path(bench_dir, "exact_clusters.csv"))
exact_clusters$cluster_size <- as.numeric(exact_clusters$cluster_size)
exact_clusters$redundant <- exact_clusters$cluster_size - 1

skew_specs <- list(
  list(name = "Tin tuyen dung goc theo cong ty", vec = companies$all_n_raw),
  list(name = "Tin trung Exact Hash theo cong ty", vec = companies$all_n_redundant),
  list(name = "Cap noi bo cong ty n(n-1)/2", vec = companies$all_internal_pairs),
  list(name = "Tin du theo cum Exact Hash (>=2 tin)", vec = exact_clusters$redundant)
)

skew_tbl <- do.call(rbind, lapply(skew_specs, function(item) {
  v <- item$vec
  data.frame(
    dimension = item$name,
    n_units = length(v),
    total_value = sum(v),
    gini = round(gini_coeff(v), 6),
    top_0_1_pct_share = round(top_share(v, 0.001), 6),
    top_1_pct_share = round(top_share(v, 0.01), 6),
    top_5_pct_share = round(top_share(v, 0.05), 6),
    top_10_pct_share = round(top_share(v, 0.10), 6),
    max_unit_value = max(v),
    stringsAsFactors = FALSE
  )
}))
write_utf8(skew_tbl, file.path(table_dir, "skew_lorenz_gini_summary.csv"))

lorenz_df <- rbind(
  lorenz_points(companies$all_n_raw, sprintf("Tin tuyển dụng gốc (Gini = %.3f)", gini_coeff(companies$all_n_raw))),
  lorenz_points(companies$all_n_redundant, sprintf("Tin trùng Exact Hash (Gini = %.3f)", gini_coeff(companies$all_n_redundant))),
  lorenz_points(companies$all_internal_pairs, sprintf("Cặp nội bộ n(n-1)/2 (Gini = %.3f)", gini_coeff(companies$all_internal_pairs)))
)
lorenz_df$metric <- factor(lorenz_df$metric, levels = unique(lorenz_df$metric))

top1_pairs <- top_share(companies$all_internal_pairs, 0.01) * 100
top1_jobs <- top_share(companies$all_n_raw, 0.01) * 100

p_lorenz <- ggplot(lorenz_df, aes(x = pop_share * 100, y = val_share * 100, color = metric)) +
  geom_abline(slope = 1, intercept = 0, linetype = "dashed", color = "#64748b", linewidth = 0.7) +
  geom_line(linewidth = 1.05) +
  scale_color_manual(values = c("#1488DB", "#D97706", "#DC2626")) +
  labs(
    title = "Đường cong Lorenz đo mức độ tập trung (Data Skew) trên 109.320 cụm công ty",
    subtitle = sprintf("Top 1%% công ty nắm %.1f%% tổng số tin gốc nhưng tạo tới %.1f%% tổng số cặp tiềm năng n(n-1)/2.",
                       top1_jobs, top1_pairs),
    x = "Tỷ lệ cộng dồn doanh nghiệp (%)",
    y = "Tỷ lệ cộng dồn đóng góp (%)",
    color = NULL
  ) +
  coord_equal(xlim = c(0, 100), ylim = c(0, 100)) +
  theme_minimal(base_family = "sans", base_size = 11) +
  theme(
    legend.position = "bottom",
    legend.direction = "vertical",
    panel.grid.minor = element_blank(),
    plot.title = element_text(face = "bold")
  )
ggsave(file.path(fig_dir, "skew_lorenz_curve.png"), p_lorenz,
       width = 9.5, height = 7.5, dpi = 300, bg = "white")

# --------------------------------------------------------------------------
# 2. Formal Hypothesis Tests (Chi-square, Cluster Bootstrap, Wilcoxon, McNemar)
# --------------------------------------------------------------------------
strata <- read_utf8(file.path(input_dir, "duplicate_rate_strata.csv"))
strata$n_raw <- as.numeric(strata$n_raw)
strata$n_unique_exact <- as.numeric(strata$n_unique_exact)
strata$n_redundant <- as.numeric(strata$n_redundant)

ind_top20 <- read_utf8(file.path(table_dir, "duplicate_rate_by_industry.csv"))
ind_top20$n_raw <- as.numeric(ind_top20$n_raw)
ind_top20$n_unique_exact <- as.numeric(ind_top20$n_unique_exact)
ind_top20$n_redundant <- as.numeric(ind_top20$n_redundant)

year_df <- strata[strata$dimension == "year", , drop = FALSE]
mat_year <- as.matrix(year_df[, c("n_redundant", "n_unique_exact")])
chi_year <- suppressWarnings(stats::chisq.test(mat_year, correct = FALSE))
cramer_year <- sqrt(unname(chi_year$statistic) / sum(mat_year))

mat_ind <- as.matrix(ind_top20[, c("n_redundant", "n_unique_exact")])
chi_ind <- suppressWarnings(stats::chisq.test(mat_ind, correct = FALSE))
cramer_ind <- sqrt(unname(chi_ind$statistic) / sum(mat_ind))

# Cluster Bootstrap difference test: Non-IT vs IT phan mem
non_it_raw <- companies$all_n_raw - companies$it_n_raw
non_it_red <- companies$all_n_redundant - companies$it_n_redundant
it_raw <- companies$it_n_raw
it_red <- companies$it_n_redundant
rate_non_it <- sum(non_it_red) / sum(non_it_raw)
rate_it <- sum(it_red) / sum(it_raw)
diff_obs <- rate_non_it - rate_it

set.seed(20261125L)
B <- 1000L
n_comp <- nrow(companies)
boot_diffs <- numeric(B)
for (b in seq_len(B)) {
  idx <- sample.int(n_comp, n_comp, replace = TRUE)
  den_non <- sum(non_it_raw[idx])
  den_it <- sum(it_raw[idx])
  r_non <- if (den_non > 0) sum(non_it_red[idx]) / den_non else 0
  r_it <- if (den_it > 0) sum(it_red[idx]) / den_it else 0
  boot_diffs[b] <- r_non - r_it
}
boot_ci <- stats::quantile(boot_diffs, c(0.025, 0.975), names = FALSE, type = 7)
# Two-sided bootstrap p-value with +1 smoothing against 0 difference
boot_p <- (sum(boot_diffs <= 0) + 1) / (B + 1) * 2
boot_p <- min(1, boot_p)

# Wilcoxon rank-sum on real IT candidates (Jaccard high vs review_needed)
it_cands <- read_utf8(file.path(bench_dir, "it_candidates_606878.csv"))
it_cands$jaccard <- as.numeric(it_cands$jaccard)
high_j <- it_cands$jaccard[it_cands$status == "high"]
rev_j <- it_cands$jaccard[it_cands$status == "review_needed"]
w_test <- suppressWarnings(stats::wilcox.test(high_j, rev_j, exact = FALSE))
rank_biserial <- (2 * unname(w_test$statistic) / (length(high_j) * length(rev_j))) - 1

hyp_tbl <- data.frame(
  test_id = c(
    "chi2_year",
    "chi2_top20_industry",
    "cluster_boot_non_it_vs_it",
    "wilcoxon_it_jaccard_high_vs_review"
  ),
  comparison = c(
    "Tỷ lệ trùng Exact Hash theo 5 năm (2022–2026)",
    "Tỷ lệ trùng Exact Hash theo Top 20 nhóm ngành",
    "Chênh lệch tỷ lệ trùng: Ngoài IT vs IT phần mềm (Cluster Bootstrap B=1.000)",
    "Phân phối điểm Jaccard: high vs review_needed (267 cặp IT thật)"
  ),
  statistic_label = c(
    sprintf("Chi2 = %.2f (df=%d)", unname(chi_year$statistic), unname(chi_year$parameter)),
    sprintf("Chi2 = %.2f (df=%d)", unname(chi_ind$statistic), unname(chi_ind$parameter)),
    sprintf("Delta = +%.3f%% (95%% CI [%.3f%%; %.3f%%])", diff_obs * 100, boot_ci[1] * 100, boot_ci[2] * 100),
    sprintf("W = %.1f (Med high=%.3f vs rev=%.3f)", unname(w_test$statistic), stats::median(high_j), stats::median(rev_j))
  ),
  p_value = c(chi_year$p.value, chi_ind$p.value, boot_p, w_test$p.value),
  p_display = c(fmt_p(chi_year$p.value), fmt_p(chi_ind$p.value),
                sprintf("%d/1.000 lần lặp <= 0", sum(boot_diffs <= 0)),
                fmt_p(w_test$p.value)),
  effect_size = c(
    sprintf("Cramér's V = %.4f", cramer_year),
    sprintf("Cramér's V = %.4f", cramer_ind),
    sprintf("Chênh lệch tuyệt đối = %.4f", diff_obs),
    sprintf("Rank-biserial r = %.4f", rank_biserial)
  ),
  stringsAsFactors = FALSE
)
write_utf8(hyp_tbl, file.path(table_dir, "statistical_hypothesis_tests.csv"))

# McNemar paired tests on 1,200 binary pairs (Huong 0B)
pert <- read_utf8(file.path(bench_dir, "perturbation_pairs.csv"))
pert$exact_hash_pred <- as_bool(pert$exact_hash_pred)
pert$lsh_raw_pred <- as_bool(pert$lsh_raw_pred)
pert$lsh_high_pred <- as_bool(pert$lsh_high_pred)
bin <- pert[pert$gold_label %in% c("duplicate", "distinct"), , drop = FALSE]
gold_dup <- bin$gold_label == "duplicate"

acc_exact <- bin$exact_hash_pred == gold_dup
acc_lsh_raw <- bin$lsh_raw_pred == gold_dup
acc_lsh_high <- bin$lsh_high_pred == gold_dup

run_mcnemar <- function(label, a_ok, b_ok) {
  n11 <- sum(a_ok & b_ok)
  n10 <- sum(a_ok & !b_ok)
  n01 <- sum(!a_ok & b_ok)
  n00 <- sum(!a_ok & !b_ok)
  mat <- matrix(c(n11, n10, n01, n00), nrow = 2, byrow = TRUE)
  mc <- suppressWarnings(stats::mcnemar.test(mat, correct = TRUE))
  ex <- stats::binom.test(min(n10, n01), n10 + n01, p = 0.5)
  data.frame(
    comparison = label,
    n_pairs = length(a_ok),
    both_correct_n11 = n11,
    only_A_correct_n10 = n10,
    only_B_correct_n01 = n01,
    both_wrong_n00 = n00,
    mcnemar_chi2 = round(unname(mc$statistic), 4),
    mcnemar_p = mc$p.value,
    exact_binom_p = ex$p.value,
    p_display = fmt_p(ex$p.value),
    stringsAsFactors = FALSE
  )
}

mcnemar_tbl <- rbind(
  run_mcnemar("MinHashLSH + Luật (A) vs Exact Hash (B)", acc_lsh_high, acc_exact),
  run_mcnemar("MinHashLSH + Luật (A) vs MinHashLSH trước luật (B)", acc_lsh_high, acc_lsh_raw),
  run_mcnemar("MinHashLSH trước luật (A) vs Exact Hash (B)", acc_lsh_raw, acc_exact)
)
write_utf8(mcnemar_tbl, file.path(table_dir, "mcnemar_perturbation_tests.csv"))

# --------------------------------------------------------------------------
# 3. Demand Inflation Bias & Rank Correlation (Industry & Location)
# --------------------------------------------------------------------------
it_ind_row <- strata[strata$dimension == "industry" & strata$group_value == "IT phần mềm", , drop = FALSE]
ind_bias_base <- ind_top20
if (nrow(it_ind_row) == 1L && !("IT phần mềm" %in% ind_bias_base$group_value)) {
  ind_bias_base <- rbind(ind_bias_base, it_ind_row)
}

compute_bias <- function(df, scope_label) {
  out <- df
  out$scope <- scope_label
  out$inflation_pct <- ifelse(out$n_unique_exact > 0,
                              (out$n_raw - out$n_unique_exact) / out$n_unique_exact * 100,
                              0)
  out$rank_raw <- rank(-out$n_raw, ties.method = "min")
  out$rank_unique <- rank(-out$n_unique_exact, ties.method = "min")
  out$rank_shift <- out$rank_raw - out$rank_unique
  out[order(-out$inflation_pct, -out$n_raw), , drop = FALSE]
}

loc_top30 <- read_utf8(file.path(table_dir, "duplicate_rate_by_location.csv"))
loc_top30$n_raw <- as.numeric(loc_top30$n_raw)
loc_top30$n_unique_exact <- as.numeric(loc_top30$n_unique_exact)
loc_top30$n_redundant <- as.numeric(loc_top30$n_redundant)

ind_bias <- compute_bias(ind_bias_base, "industry_top20_plus_it")
loc_bias <- compute_bias(loc_top30, "location_top30")
write_utf8(rbind(ind_bias, loc_bias), file.path(table_dir, "demand_inflation_bias.csv"))

rank_corr_row <- function(df, label) {
  sp <- suppressWarnings(stats::cor.test(df$n_raw, df$n_unique_exact, method = "spearman", exact = FALSE))
  kd <- suppressWarnings(stats::cor.test(df$n_raw, df$n_unique_exact, method = "kendall", exact = FALSE))
  data.frame(
    scope = label,
    n_groups = nrow(df),
    max_inflation_pct = round(max(df$inflation_pct), 3),
    max_abs_rank_shift = max(abs(df$rank_shift)),
    spearman_rho = round(unname(sp$estimate), 6),
    spearman_p = sp$p.value,
    kendall_tau = round(unname(kd$estimate), 6),
    kendall_p = kd$p.value,
    stringsAsFactors = FALSE
  )
}
rank_corr_tbl <- rbind(
  rank_corr_row(ind_bias[ind_bias$group_value != "IT phần mềm", , drop = FALSE], "Top 20 nhóm ngành"),
  rank_corr_row(loc_bias, "Top 30 chuỗi địa điểm")
)
write_utf8(rank_corr_tbl, file.path(table_dir, "demand_rank_correlation.csv"))

shorten_label <- function(x, max_chars = 38L) {
  ifelse(nchar(x) > max_chars, paste0(substr(x, 1L, max_chars - 1L), "…"), x)
}
plot_ind <- ind_bias
plot_ind$short_label <- shorten_label(plot_ind$group_value, 40L)
plot_ind$highlight <- ifelse(plot_ind$group_value == "IT phần mềm", "Phạm vi IT phần mềm (0%)", "Top 20 ngành lớn nhất")
plot_ind <- plot_ind[order(plot_ind$inflation_pct, plot_ind$n_raw), , drop = FALSE]
plot_ind$short_label <- factor(plot_ind$short_label, levels = plot_ind$short_label)

p_inf <- ggplot(plot_ind, aes(x = short_label, y = inflation_pct, fill = highlight)) +
  geom_col(width = 0.72) +
  geom_text(aes(label = sprintf("+%.2f%% (+%s tin)", inflation_pct,
                                format(n_redundant, big.mark = ".", decimal.mark = ",", trim = TRUE))),
            hjust = -0.06, size = 3.1, family = "sans", color = "#0f172a") +
  coord_flip(clip = "off") +
  scale_fill_manual(values = c("Phạm vi IT phần mềm (0%)" = "#059669", "Top 20 ngành lớn nhất" = "#1488DB")) +
  scale_y_continuous(expand = expansion(mult = c(0, 0.34))) +
  labs(
    title = "Mức độ thổi phồng số lượng tin đăng theo ngành do tin lặp Exact Hash",
    subtitle = "Công thức: (Tin thô - Tin duy nhất) / Tin duy nhất × 100%. Đối chứng Top 20 ngành và IT phần mềm.",
    x = NULL,
    y = "Tỷ lệ thổi phồng (%)",
    fill = NULL
  ) +
  theme_minimal(base_family = "sans", base_size = 10.5) +
  theme(
    legend.position = "bottom",
    panel.grid.minor = element_blank(),
    plot.title = element_text(face = "bold"),
    plot.margin = margin(10, 28, 10, 10)
  )
ggsave(file.path(fig_dir, "demand_inflation_bias.png"), p_inf,
       width = 11.5, height = 7.8, dpi = 300, bg = "white")

# --------------------------------------------------------------------------
# 4. Attribute Rule Attribution & Sole-Trigger Analysis (267 IT Candidates)
# --------------------------------------------------------------------------
core_rules <- c(
  "location_diff",
  "experience_diff",
  "requirement_exp_years_diff",
  "experience_unresolved"
)
rule_vi <- c(
  location_diff = "1. Khác địa điểm (location_diff)",
  experience_diff = "2. Khác cấp bậc KN (experience_diff)",
  requirement_exp_years_diff = "3. Khác số năm KN regex",
  experience_unresolved = "4. Nhãn KN 'Không' (unresolved)"
)

parsed_flags <- lapply(it_cands$flags, function(f) {
  parts <- trimws(unlist(strsplit(as.character(f), "|", fixed = TRUE)))
  parts[parts %in% core_rules]
})

n_total_it <- nrow(it_cands)
n_review_it <- sum(it_cands$status == "review_needed")

rule_tbl <- do.call(rbind, lapply(core_rules, function(r) {
  has_r <- vapply(parsed_flags, function(fs) r %in% fs, logical(1))
  sole_r <- vapply(parsed_flags, function(fs) length(fs) == 1L && fs[[1]] == r, logical(1))
  trig <- sum(has_r)
  sole <- sum(sole_r)
  data.frame(
    rule = r,
    rule_label = unname(rule_vi[r]),
    triggered_pairs = trig,
    sole_trigger_pairs = sole,
    co_triggered_pairs = trig - sole,
    pct_of_review_needed = round(if (n_review_it > 0) trig / n_review_it else 0, 6),
    pct_of_all_it_candidates = round(if (n_total_it > 0) trig / n_total_it else 0, 6),
    total_it_candidates = n_total_it,
    total_review_needed = n_review_it,
    stringsAsFactors = FALSE
  )
}))
rule_tbl <- rule_tbl[order(-rule_tbl$triggered_pairs, rule_tbl$rule), , drop = FALSE]
write_utf8(rule_tbl, file.path(table_dir, "rule_attribution_summary.csv"))

combo_labels <- vapply(seq_len(n_total_it), function(i) {
  if (it_cands$status[i] == "high") return("(Không kích hoạt -> high)")
  fs <- sort(unique(parsed_flags[[i]]))
  if (!length(fs)) "(review khác)" else paste(fs, collapse = " + ")
}, character(1))
combo_df <- as.data.frame(table(combination = combo_labels), stringsAsFactors = FALSE)
combo_df$n_pairs <- as.integer(combo_df$Freq)
combo_df$Freq <- NULL
combo_df$pct_of_all_it <- round(combo_df$n_pairs / n_total_it, 6)
combo_df <- combo_df[order(-combo_df$n_pairs, combo_df$combination), , drop = FALSE]
write_utf8(combo_df, file.path(table_dir, "rule_combinations.csv"))

rule_long <- rbind(
  data.frame(rule_label = rule_tbl$rule_label, kind = "Chặn độc lập (duy nhất luật này)",
             pairs = rule_tbl$sole_trigger_pairs, total = rule_tbl$triggered_pairs),
  data.frame(rule_label = rule_tbl$rule_label, kind = "Đồng kích hoạt cùng luật khác",
             pairs = rule_tbl$co_triggered_pairs, total = rule_tbl$triggered_pairs)
)
order_levels <- rule_tbl$rule_label[order(rule_tbl$triggered_pairs)]
rule_long$rule_label <- factor(rule_long$rule_label, levels = order_levels)
rule_long$kind <- factor(rule_long$kind, levels = c("Đồng kích hoạt cùng luật khác", "Chặn độc lập (duy nhất luật này)"))

tot_ann <- data.frame(
  rule_label = factor(rule_tbl$rule_label, levels = order_levels),
  total = rule_tbl$triggered_pairs,
  sole = rule_tbl$sole_trigger_pairs
)

p_rules <- ggplot(rule_long, aes(x = rule_label, y = pairs, fill = kind)) +
  geom_col(width = 0.62) +
  geom_text(data = tot_ann,
            aes(x = rule_label, y = total,
                label = sprintf("%d cặp (độc lập: %d)", total, sole)),
            inherit.aes = FALSE, hjust = -0.06, size = 3.4, family = "sans", color = "#0f172a") +
  coord_flip(clip = "off") +
  scale_fill_manual(values = c("Đồng kích hoạt cùng luật khác" = "#93C5FD",
                               "Chặn độc lập (duy nhất luật này)" = "#1488DB")) +
  scale_y_continuous(expand = expansion(mult = c(0, 0.35))) +
  labs(
    title = "Đóng góp của 4 luật thuộc tính trong 267 cặp ứng viên IT (tinix-m1-606878)",
    subtitle = sprintf("Trong %d cặp IT đạt Jaccard >= 0,80 có %d cặp bị chặn sang review_needed bởi ít nhất 1 luật.",
                       n_total_it, n_review_it),
    x = NULL,
    y = "Số cặp ứng viên bị kích hoạt",
    fill = NULL
  ) +
  theme_minimal(base_family = "sans", base_size = 11) +
  theme(
    legend.position = "bottom",
    panel.grid.minor = element_blank(),
    plot.title = element_text(face = "bold"),
    plot.margin = margin(10, 24, 10, 10)
  )
ggsave(file.path(fig_dir, "rule_attribution_breakdown.png"), p_rules,
       width = 10.5, height = 5.4, dpi = 300, bg = "white")

cat("Stage 1 R stats completed.\n")
print(skew_tbl[, c("dimension", "gini", "top_1_pct_share")])
print(hyp_tbl[, c("test_id", "statistic_label", "p_display", "effect_size")])
print(mcnemar_tbl[, c("comparison", "only_A_correct_n10", "only_B_correct_n01", "p_display")])
print(rule_tbl[, c("rule", "triggered_pairs", "sole_trigger_pairs")])
