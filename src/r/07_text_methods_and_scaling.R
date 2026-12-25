#!/usr/bin/env Rscript
# Stage 2 R Analysis:
#   1. Comparative baseline & MinHashLSH parameter grid curves (Precision/Recall/F1)
#   2. 5-point scaling table (10k, 30k, 100k, 250k, 606.878) & OLS log-log power-law fits

args <- commandArgs(trailingOnly = TRUE)
root <- if (length(args)) args[[1]] else getwd()

bench_dir <- file.path(root, "outputs", "benchmarks")
table_dir <- file.path(root, "outputs", "r_tables")
fig_dir <- file.path(root, "outputs", "r_figures")
dir.create(table_dir, recursive = TRUE, showWarnings = FALSE)
dir.create(fig_dir, recursive = TRUE, showWarnings = FALSE)

suppressPackageStartupMessages(library(ggplot2))

read_utf8 <- function(path) {
  if (!file.exists(path)) stop("Thieu tep dau vao: ", path)
  read.csv(path, stringsAsFactors = FALSE, check.names = FALSE,
           fileEncoding = "UTF-8", na.strings = c("", "NA"))
}

write_utf8 <- function(df, path) {
  dir.create(dirname(path), recursive = TRUE, showWarnings = FALSE)
  con <- file(path, open = "wt", encoding = "UTF-8")
  on.exit(close(con), add = TRUE)
  write.csv(df, con, row.names = FALSE, na = "")
}

as_bool <- function(x) {
  tolower(trimws(as.character(x))) %in% c("true", "1", "t", "yes")
}

# --------------------------------------------------------------------------
# 1. Method & Threshold Grid Comparison (Part 2A)
# --------------------------------------------------------------------------
grid <- read_utf8(file.path(bench_dir, "stage2_method_grid.csv"))
grid$num_hash_tables <- as.integer(grid$num_hash_tables)
grid$threshold <- as.numeric(grid$threshold)
grid$uses_rules <- as_bool(grid$uses_rules)
for (col in c("seconds", "tp", "fp", "tn", "fn", "precision", "recall", "f1",
              "s3_recall", "s7_false_merge", "s7_routed_to_review")) {
  grid[[col]] <- as.numeric(grid[[col]])
}

exact_f1 <- grid$f1[grid$family == "exact_hash"][1]

# Concise comparison table: Exact Hash + k in {2,4,8,12} at tau=0.80 + Bigram & TF-IDF at tau=0.80 (plus best tau per family)
keep_idx <- (
  grid$family == "exact_hash" |
    (grid$threshold == 0.80 & grid$family %in% c("minhash_lsh_unigram", "word_bigram_jaccard", "tfidf_cosine"))
)
comp_base <- grid[keep_idx, , drop = FALSE]

# Add best threshold config per (family, uses_rules) if its best tau != 0.80
extra_best <- list()
for (fam in c("word_bigram_jaccard", "tfidf_cosine")) {
  for (ur in c(FALSE, TRUE)) {
    sub <- grid[grid$family == fam & grid$uses_rules == ur, , drop = FALSE]
    if (nrow(sub) > 0L) {
      best <- sub[order(-sub$f1, -sub$precision, sub$threshold), , drop = FALSE][1, , drop = FALSE]
      if (abs(best$threshold[1] - 0.80) > 1e-6) {
        best$config_label <- sprintf("%s (best tau=%.2f)", best$config_label, best$threshold)
        extra_best[[length(extra_best) + 1L]] <- best
      }
    }
  }
}
if (length(extra_best) > 0L) {
  comp_tbl <- rbind(comp_base, do.call(rbind, extra_best))
} else {
  comp_tbl <- comp_base
}
comp_tbl <- comp_tbl[order(comp_tbl$uses_rules, -comp_tbl$f1, comp_tbl$seconds), , drop = FALSE]
write_utf8(comp_tbl, file.path(table_dir, "stage2_method_comparison.csv"))

# Plot 1: Threshold curve comparing MinHashLSH (k=8), Word 2-gram Jaccard, and TF-IDF Cosine
curve_df <- grid[
  (grid$family == "minhash_lsh_unigram" & grid$num_hash_tables == 8) |
    grid$family %in% c("word_bigram_jaccard", "tfidf_cosine"),
  ,
  drop = FALSE
]
curve_df$method_label <- ifelse(
  curve_df$family == "minhash_lsh_unigram", "MinHashLSH Unigram (k=8)",
  ifelse(curve_df$family == "word_bigram_jaccard", "Word 2-gram Jaccard", "TF-IDF Cosine Similarity")
)
curve_df$method_label <- factor(
  curve_df$method_label,
  levels = c("MinHashLSH Unigram (k=8)", "Word 2-gram Jaccard", "TF-IDF Cosine Similarity")
)
curve_df$rule_mode <- factor(
  ifelse(curve_df$uses_rules, "Sau 4 luật thuộc tính (An toàn nghiệp vụ)", "Trước 4 luật thuộc tính (Văn bản thuần)"),
  levels = c("Trước 4 luật thuộc tính (Văn bản thuần)", "Sau 4 luật thuộc tính (An toàn nghiệp vụ)")
)

# Subtitle note summarizing numHashTables trade-off at tau=0.80 with rules (2 lines to avoid right clipping)
k_sub <- grid[grid$family == "minhash_lsh_unigram" & grid$threshold == 0.80 & grid$uses_rules, , drop = FALSE]
k_sub <- k_sub[order(k_sub$num_hash_tables), ]
k_summary <- paste0(
  "Lưới MinHashLSH (τ = 0,80 + 4 luật): ",
  paste(sprintf("k=%d (%.2fs)", k_sub$num_hash_tables, k_sub$seconds), collapse = " · "),
  " đều đạt F1 = 1,000, S3 = 100%"
)

p_curve <- ggplot(curve_df, aes(x = threshold, y = f1, color = method_label, shape = method_label)) +
  geom_hline(yintercept = exact_f1, linetype = "dashed", color = "#64748b", linewidth = 0.7) +
  geom_line(linewidth = 1.05) +
  geom_point(size = 3.0) +
  facet_wrap(~ rule_mode, ncol = 2) +
  scale_color_manual(values = c(
    "MinHashLSH Unigram (k=8)" = "#1488db",
    "Word 2-gram Jaccard" = "#0f766e",
    "TF-IDF Cosine Similarity" = "#d97706"
  )) +
  scale_x_continuous(breaks = c(0.70, 0.80, 0.90, 0.95), labels = c("0,70", "0,80", "0,90", "0,95")) +
  scale_y_continuous(limits = c(0.35, 1.05), breaks = seq(0.4, 1.0, by = 0.1)) +
  labs(
    title = "Đối chứng F1 theo ngưỡng tương đồng trên 1.400 cặp biến thể IT",
    subtitle = paste0("Đường nét đứt: Exact Hash (F1 = ", sprintf("%.3f", exact_f1), ") · 1.200 cặp nhị phân S1–S6\n", k_summary),
    x = "Ngưỡng tương đồng (τ)",
    y = "Điểm F1 (1.200 cặp nhị phân S1–S6)",
    color = "Phương pháp",
    shape = "Phương pháp"
  ) +
  theme_minimal(base_family = "sans", base_size = 11.5) +
  theme(
    legend.position = "bottom",
    plot.title = element_text(face = "bold", size = 13),
    plot.subtitle = element_text(size = 9.2, color = "#475569"),
    strip.text = element_text(face = "bold", size = 10.5),
    panel.grid.minor = element_blank(),
    plot.margin = margin(12, 16, 12, 12)
  )
ggsave(file.path(fig_dir, "stage2_method_threshold_curve.png"), p_curve,
       width = 10.6, height = 5.4, dpi = 300, bg = "white")

# --------------------------------------------------------------------------
# 2. 5-Point Scaling Merge & OLS Log-Log Power-Law Regression (Part 2B)
# --------------------------------------------------------------------------
m1 <- read_utf8(file.path(bench_dir, "benchmark_summary.csv"))
m1$lsh_compute_s <- as.numeric(m1$exact_hash_s) +
  as.numeric(m1$blocking_s) +
  as.numeric(m1$feature_preparation_s) +
  as.numeric(m1$lsh_buckets_s) +
  as.numeric(m1$lsh_join_score_rules_s)

ex <- read_utf8(file.path(bench_dir, "stage2_extra_scaling.csv"))

keep_cols <- c(
  "n", "raw_pairs", "blocking_pairs", "lsh_candidate_pairs",
  "lsh_jaccard_before", "lsh_after_attributes", "cut_buckets",
  "cut_affected_records", "peak_rss_mib", "exact_hash_s", "blocking_s",
  "feature_preparation_s", "exact_jaccard_s", "lsh_buckets_s",
  "lsh_join_score_rules_s", "lsh_compute_s"
)

s5 <- rbind(m1[, keep_cols], ex[, keep_cols])
for (col in keep_cols) s5[[col]] <- as.numeric(s5[[col]])
s5 <- s5[order(s5$n), , drop = FALSE]
s5$cohort <- format(as.integer(s5$n), big.mark = ".", decimal.mark = ",", scientific = FALSE, trim = TRUE)
write_utf8(s5, file.path(table_dir, "stage2_scaling_5points.csv"))

fit_power_law <- function(n_vec, y_vec, label) {
  ok <- is.finite(n_vec) & is.finite(y_vec) & n_vec > 0 & y_vec > 0
  if (sum(ok) < 3L) return(NULL)
  fit <- lm(log10(y_vec[ok]) ~ log10(n_vec[ok]))
  sm <- summary(fit)
  ci <- confint(fit)
  data.frame(
    metric = label,
    n_points = sum(ok),
    alpha = round(unname(coef(fit)[1]), 6),
    beta = round(unname(coef(fit)[2]), 6),
    beta_ci_low = round(ci[2, 1], 6),
    beta_ci_high = round(ci[2, 2], 6),
    r_squared = round(sm$r.squared, 6),
    p_value = signif(sm$coefficients[2, 4], 4),
    stringsAsFactors = FALSE
  )
}

reg_tbl <- do.call(rbind, Filter(Negate(is.null), list(
  fit_power_law(s5$n, s5$raw_pairs, "Cặp gốc N(N-1)/2"),
  fit_power_law(s5$n, s5$blocking_pairs, "Cặp sau Blocking"),
  fit_power_law(s5$n, s5$lsh_candidate_pairs, "Cặp ứng viên LSH"),
  fit_power_law(s5$n, s5$lsh_compute_s, "Thời gian tính toán LSH (s)"),
  fit_power_law(s5$n, s5$exact_hash_s, "Thời gian Exact Hash (s)")
)))
write_utf8(reg_tbl, file.path(table_dir, "stage2_scaling_regression.csv"))

lsh_reg <- reg_tbl[reg_tbl$metric == "Thời gian tính toán LSH (s)", , drop = FALSE]
pair_lsh_reg <- reg_tbl[reg_tbl$metric == "Cặp ứng viên LSH", , drop = FALSE]

panel_pairs <- rbind(
  data.frame(n = s5$n, val = s5$raw_pairs, series = "Cặp gốc N(N-1)/2",
             panel = "A. Tăng trưởng không gian cặp (log10)"),
  data.frame(n = s5$n, val = s5$blocking_pairs, series = "Sau Blocking (Công ty, Năm)",
             panel = "A. Tăng trưởng không gian cặp (log10)"),
  data.frame(n = s5$n, val = s5$lsh_candidate_pairs, series = "Ứng viên MinHashLSH",
             panel = "A. Tăng trưởng không gian cặp (log10)")
)
panel_time <- rbind(
  data.frame(n = s5$n, val = s5$lsh_compute_s, series = "Blocking + MinHashLSH + Luật (s)",
             panel = "B. Thời gian tính toán thuần Spark (log10 giây)"),
  data.frame(n = s5$n, val = s5$exact_hash_s, series = "Exact Hash SHA-256 (s)",
             panel = "B. Thời gian tính toán thuần Spark (log10 giây)")
)
plot_df <- rbind(panel_pairs, panel_time)
plot_df$panel <- factor(plot_df$panel, levels = unique(plot_df$panel))
plot_df$series <- factor(plot_df$series, levels = unique(plot_df$series))

sub_txt <- sprintf(
  "5 mốc lồng nhau (10k → 30k → 100k → 250k → 606.878)  ·  Hồi quy LSH thời gian: β̂ = %.3f (95%% CI [%.3f ; %.3f], R² = %.4f)  ·  Cặp LSH: β̂ = %.3f",
  lsh_reg$beta[1], lsh_reg$beta_ci_low[1], lsh_reg$beta_ci_high[1], lsh_reg$r_squared[1], pair_lsh_reg$beta[1]
)

fmt_compact <- function(x) {
  ifelse(
    is.na(x), "",
    ifelse(x >= 1e9, paste0(round(x / 1e9, 1), " tỷ"),
      ifelse(x >= 1e6, paste0(round(x / 1e6, 1), "M"),
        ifelse(x >= 1e3, paste0(round(x / 1e3, 1), "k"),
          as.character(round(x, 2)))))
  )
}

p_scale <- ggplot(plot_df, aes(x = n, y = val, color = series, shape = series)) +
  geom_smooth(method = "lm", formula = y ~ x, se = FALSE, linewidth = 0.75, linetype = "dotted") +
  geom_line(linewidth = 1.05) +
  geom_point(size = 2.8) +
  facet_wrap(~ panel, ncol = 2, scales = "free_y") +
  scale_x_log10(breaks = s5$n, labels = c("10k", "30k", "100k", "250k", "607k")) +
  scale_y_log10(labels = fmt_compact) +
  scale_shape_manual(values = c(
    "Cặp gốc N(N-1)/2" = 16,
    "Sau Blocking (Công ty, Năm)" = 17,
    "Ứng viên MinHashLSH" = 15,
    "Blocking + MinHashLSH + Luật (s)" = 15,
    "Exact Hash SHA-256 (s)" = 17
  )) +
  scale_color_manual(values = c(
    "Cặp gốc N(N-1)/2" = "#94a3b8",
    "Sau Blocking (Công ty, Năm)" = "#0f766e",
    "Ứng viên MinHashLSH" = "#1488db",
    "Blocking + MinHashLSH + Luật (s)" = "#1488db",
    "Exact Hash SHA-256 (s)" = "#d97706"
  )) +
  labs(
    title = "Quy luật mở rộng log-log trên 5 quy mô dữ liệu Tinix",
    subtitle = sub_txt,
    x = "Số bản ghi đầu vào N (thang log10)",
    y = "Giá trị (thang log10)",
    color = NULL,
    shape = NULL
  ) +
  theme_minimal(base_family = "sans", base_size = 11.5) +
  theme(
    legend.position = "bottom",
    legend.box = "vertical",
    plot.title = element_text(face = "bold", size = 13),
    plot.subtitle = element_text(size = 8.9, color = "#475569"),
    strip.text = element_text(face = "bold", size = 10.5),
    panel.grid.minor = element_blank(),
    plot.margin = margin(12, 16, 12, 12)
  ) +
  guides(color = guide_legend(nrow = 2), shape = guide_legend(nrow = 2))
ggsave(file.path(fig_dir, "stage2_scaling_law.png"), p_scale,
       width = 10.6, height = 5.6, dpi = 300, bg = "white")

cat("Stage 2 R analysis finished. Tables and figures saved.\n")
