#!/usr/bin/env Rscript
# Controlled perturbation sensitivity evaluation (Huong 0B).
# Reads outputs/benchmarks/perturbation_pairs.csv produced by Spark and writes
# R summary tables plus a multi-scenario comparison PNG chart.

suppressPackageStartupMessages({
  library(ggplot2)
})

input_path <- "outputs/benchmarks/perturbation_pairs.csv"
table_dir <- "outputs/r_tables"
fig_dir <- "outputs/r_figures"

read_utf8 <- function(path) {
  read.csv(path, stringsAsFactors = FALSE, fileEncoding = "UTF-8", check.names = FALSE)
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

safe_div <- function(num, den) {
  ifelse(den > 0, num / den, NA_real_)
}

if (!file.exists(input_path)) {
  stop("Missing input file: ", input_path)
}

pairs <- read_utf8(input_path)
if (nrow(pairs) == 0) {
  stop("Input file is empty: ", input_path)
}

pairs$exact_hash_pred <- as_bool(pairs$exact_hash_pred)
pairs$lsh_raw_pred <- as_bool(pairs$lsh_raw_pred)
pairs$lsh_high_pred <- as_bool(pairs$lsh_high_pred)
pairs$routed_to_review <- as_bool(pairs$routed_to_review)
pairs$jaccard_num <- suppressWarnings(as.numeric(pairs$jaccard))

binary <- pairs[pairs$gold_label %in% c("duplicate", "distinct"), , drop = FALSE]
uncertain <- pairs[pairs$gold_label == "uncertain", , drop = FALSE]

compute_method_row <- function(method_label, pred_col, track_review = FALSE) {
  pred_bin <- binary[[pred_col]]
  gold_dup <- binary$gold_label == "duplicate"
  gold_dis <- binary$gold_label == "distinct"

  tp <- sum(gold_dup & pred_bin)
  fp <- sum(gold_dis & pred_bin)
  tn <- sum(gold_dis & !pred_bin)
  fn <- sum(gold_dup & !pred_bin)

  prec <- safe_div(tp, tp + fp)
  rec <- safe_div(tp, tp + fn)
  f1 <- ifelse(!is.na(prec) & !is.na(rec) & (prec + rec) > 0, 2 * prec * rec / (prec + rec), 0)

  n_unc <- nrow(uncertain)
  unc_false_merge <- sum(uncertain[[pred_col]])
  unc_review <- if (track_review) sum(uncertain$routed_to_review) else 0L

  data.frame(
    method = method_label,
    n_binary_pairs = nrow(binary),
    tp = tp,
    fp = fp,
    tn = tn,
    fn = fn,
    precision = round(prec, 6),
    recall = round(rec, 6),
    f1 = round(f1, 6),
    n_uncertain_pairs = n_unc,
    uncertain_false_merge = unc_false_merge,
    uncertain_routed_to_review = unc_review,
    uncertain_non_merge_safety_rate = round(safe_div(n_unc - unc_false_merge, n_unc), 6),
    uncertain_review_escalation_rate = round(safe_div(unc_review, n_unc), 6),
    stringsAsFactors = FALSE
  )
}

method_tbl <- rbind(
  compute_method_row("Exact Hash (Tầng 1)", "exact_hash_pred", FALSE),
  compute_method_row("MinHashLSH (trước luật)", "lsh_raw_pred", FALSE),
  compute_method_row("MinHashLSH + Luật (nhãn high)", "lsh_high_pred", TRUE)
)

scenario_levels <- c(
  "dup_html_whitespace",
  "dup_reorder_sections",
  "dup_boilerplate_wrap",
  "neg_location_diff",
  "neg_exp_level_diff",
  "neg_req_exp_years_diff",
  "ambig_exp_khong"
)
scenario_labels <- c(
  "dup_html_whitespace" = "S1: Nhiễu HTML & khoảng trắng (trùng)",
  "dup_reorder_sections" = "S2: Đảo đoạn mô tả công việc (trùng)",
  "dup_boilerplate_wrap" = "S3: Thêm chân trang mẫu (trùng)",
  "neg_location_diff" = "S4: Khác địa điểm làm việc (khác)",
  "neg_exp_level_diff" = "S5: Khác cấp bậc kinh nghiệm (khác)",
  "neg_req_exp_years_diff" = "S6: Lệch số năm kinh nghiệm (khác)",
  "ambig_exp_khong" = "S7: Thiếu/mơ hồ exp='Không' (cần duyệt)"
)

present_scenarios <- scenario_levels[scenario_levels %in% unique(pairs$scenario)]
breakdown_list <- lapply(present_scenarios, function(sc) {
  sub <- pairs[pairs$scenario == sc, , drop = FALSE]
  j_vals <- sub$jaccard_num[!is.na(sub$jaccard_num)]
  data.frame(
    scenario = sc,
    gold_label = sub$gold_label[1],
    n_pairs = nrow(sub),
    exact_hash_rate = round(mean(sub$exact_hash_pred), 6),
    lsh_raw_rate = round(mean(sub$lsh_raw_pred), 6),
    lsh_high_rate = round(mean(sub$lsh_high_pred), 6),
    routed_to_review_rate = round(mean(sub$routed_to_review), 6),
    mean_jaccard = ifelse(length(j_vals) > 0, round(mean(j_vals), 6), NA_real_),
    min_jaccard = ifelse(length(j_vals) > 0, round(min(j_vals), 6), NA_real_),
    stringsAsFactors = FALSE
  )
})
scenario_tbl <- do.call(rbind, breakdown_list)

dir.create(table_dir, recursive = TRUE, showWarnings = FALSE)
dir.create(fig_dir, recursive = TRUE, showWarnings = FALSE)

write_utf8(method_tbl, file.path(table_dir, "perturbation_method_comparison.csv"))
write_utf8(scenario_tbl, file.path(table_dir, "perturbation_scenario_breakdown.csv"))

plot_rows <- do.call(
  rbind,
  list(
    data.frame(
      scenario = scenario_tbl$scenario,
      gold_label = scenario_tbl$gold_label,
      series = "Exact Hash (Tầng 1)",
      rate = scenario_tbl$exact_hash_rate,
      stringsAsFactors = FALSE
    ),
    data.frame(
      scenario = scenario_tbl$scenario,
      gold_label = scenario_tbl$gold_label,
      series = "LSH trước luật (trùng văn bản)",
      rate = scenario_tbl$lsh_raw_rate,
      stringsAsFactors = FALSE
    ),
    data.frame(
      scenario = scenario_tbl$scenario,
      gold_label = scenario_tbl$gold_label,
      series = "LSH + Luật: Gộp tự động (high)",
      rate = scenario_tbl$lsh_high_rate,
      stringsAsFactors = FALSE
    ),
    data.frame(
      scenario = scenario_tbl$scenario,
      gold_label = scenario_tbl$gold_label,
      series = "LSH + Luật: Chuyển duyệt (review_needed)",
      rate = scenario_tbl$routed_to_review_rate,
      stringsAsFactors = FALSE
    )
  )
)

group_titles <- c(
  "duplicate" = "Trùng thật\n(kỳ vọng gộp)",
  "distinct" = "Khác thuộc tính\n(chặn gộp)",
  "uncertain" = "Mơ hồ 'Không'\n(chuyển duyệt)"
)

plot_rows$scenario_label <- factor(
  scenario_labels[plot_rows$scenario],
  levels = rev(unname(scenario_labels[present_scenarios]))
)
plot_rows$group_title <- factor(
  group_titles[plot_rows$gold_label],
  levels = unname(group_titles)
)
plot_rows$series <- factor(
  plot_rows$series,
  levels = c(
    "Exact Hash (Tầng 1)",
    "LSH trước luật (trùng văn bản)",
    "LSH + Luật: Gộp tự động (high)",
    "LSH + Luật: Chuyển duyệt (review_needed)"
  )
)

subtitle_txt <- sprintf(
  "Tập kiểm thử có kiểm soát trên %d cặp (%d khối IT gốc, S1-S6 F1: Exact=%.3f | LSH thô=%.3f | LSH+Luật=%.3f)",
  nrow(pairs),
  length(unique(pairs$block_id)),
  method_tbl$f1[1],
  method_tbl$f1[2],
  method_tbl$f1[3]
)

p <- ggplot(plot_rows, aes(x = scenario_label, y = rate * 100, fill = series)) +
  geom_col(position = position_dodge(width = 0.78), width = 0.7) +
  geom_text(
    aes(label = sprintf("%.0f%%", rate * 100)),
    position = position_dodge(width = 0.78),
    hjust = -0.15,
    size = 3.0,
    color = "#1f2937"
  ) +
  coord_flip() +
  facet_grid(group_title ~ ., scales = "free_y", space = "free_y") +
  scale_y_continuous(limits = c(0, 118), breaks = seq(0, 100, by = 25)) +
  scale_fill_manual(
    values = c(
      "Exact Hash (Tầng 1)" = "#64748b",
      "LSH trước luật (trùng văn bản)" = "#f59e0b",
      "LSH + Luật: Gộp tự động (high)" = "#1488db",
      "LSH + Luật: Chuyển duyệt (review_needed)" = "#10b981"
    )
  ) +
  labs(
    title = "Độ nhạy phát hiện trùng và chặn gộp nhầm theo kịch bản biến thể",
    subtitle = subtitle_txt,
    x = NULL,
    y = "Tỷ lệ cặp được phân loại (%)",
    fill = "Phương pháp / Quyết định",
    caption = "Nguồn: kiểm thử biến thể có kiểm soát trên đại diện chuẩn 'IT phần mềm' (tinix.jobs_clean, SEED = 42)."
  ) +
  theme_minimal(base_family = "sans", base_size = 11) +
  theme(
    legend.position = "bottom",
    legend.box = "vertical",
    panel.grid.major.y = element_blank(),
    strip.text.y = element_text(angle = 0, hjust = 0, face = "bold", size = 10),
    strip.background = element_rect(fill = "#f1f5f9", color = NA),
    plot.title = element_text(face = "bold"),
    plot.background = element_rect(fill = "white", color = NA),
    panel.background = element_rect(fill = "white", color = NA)
  ) +
  guides(fill = guide_legend(nrow = 2))

fig_path <- file.path(fig_dir, "perturbation_eval_comparison.png")
ggsave(fig_path, plot = p, width = 11, height = 7.2, dpi = 300, bg = "white")

cat("Wrote R outputs:", file.path(table_dir, "perturbation_method_comparison.csv"), "\n")
