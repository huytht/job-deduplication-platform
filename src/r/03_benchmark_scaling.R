#!/usr/bin/env Rscript

args <- commandArgs(trailingOnly = TRUE)
root <- if (length(args)) args[[1]] else getwd()
bench <- file.path(root, "outputs", "benchmarks")
tables <- file.path(root, "outputs", "r_tables")
figures <- file.path(root, "outputs", "r_figures")
dir.create(tables, recursive = TRUE, showWarnings = FALSE)
dir.create(figures, recursive = TRUE, showWarnings = FALSE)
suppressPackageStartupMessages(library(ggplot2))

read_utf8 <- function(path) read.csv(path, stringsAsFactors = FALSE,
  check.names = FALSE, fileEncoding = "UTF-8", na.strings = character())
write_utf8 <- function(data, path) write.csv(data, path, row.names = FALSE,
  na = "", fileEncoding = "UTF-8")

source_path <- file.path(bench, "benchmark_summary.csv")
if (!file.exists(source_path)) stop("Thiếu benchmark_summary.csv từ Mốc 1")
raw <- read_utf8(source_path)
required <- c("n", "raw_pairs", "blocking_pairs", "lsh_candidate_pairs",
  "lsh_jaccard_before", "lsh_after_attributes", "cut_buckets",
  "cut_affected_records", "peak_rss_mib", "disk_spill_bytes",
  "memory_spill_bytes", "mongo_read_clean_s", "mongo_write_candidates_s",
  "exact_hash_s", "blocking_s", "feature_preparation_s", "exact_jaccard_s",
  "lsh_buckets_s", "lsh_join_score_rules_s", "candidate_selection_s")
if (!all(required %in% names(raw))) stop("benchmark_summary.csv thiếu cột bắt buộc")
raw <- raw[match(c(10000, 100000, 606878), raw$n), , drop = FALSE]
if (nrow(raw) != 3L || anyNA(raw$n)) stop("Cần đúng 3 mốc 10k, 100k, 606878")

fmt_n <- function(x) format(as.integer(x), big.mark = ".", decimal.mark = ",",
                            scientific = FALSE, trim = TRUE)
cohort <- data.frame(
  n = raw$n, cohort = factor(fmt_n(raw$n), levels = fmt_n(raw$n)),
  raw_pairs = raw$raw_pairs, blocking_pairs = raw$blocking_pairs,
  lsh_candidate_pairs = raw$lsh_candidate_pairs,
  lsh_jaccard_ge_080 = raw$lsh_jaccard_before,
  high_after_rules = raw$lsh_after_attributes,
  cut_buckets = raw$cut_buckets, cut_affected_records = raw$cut_affected_records,
  peak_rss_mib = raw$peak_rss_mib,
  disk_spill_mib = raw$disk_spill_bytes / 1024^2,
  memory_spill_mib = raw$memory_spill_bytes / 1024^2,
  stringsAsFactors = FALSE
)
write_utf8(cohort, file.path(tables, "benchmark_scaling_summary.csv"))

# Timings follow the Spark stage boundaries in benchmark_summary.csv. The
# M1 reader and Mongo writer are shown as shared I/O; algorithm path sums are
# compared separately and do not include that shared I/O.
time_rows <- list()
for (i in seq_len(nrow(raw))) {
  r <- raw[i, ]
  io_read <- r$mongo_read_clean_s
  io_write <- r$mongo_write_candidates_s
  common <- r$exact_hash_s + r$blocking_s + r$feature_preparation_s
  add <- function(method, seconds, definition) {
    time_rows[[length(time_rows) + 1L]] <<- data.frame(
      n = r$n, cohort = factor(fmt_n(r$n), levels = fmt_n(raw$n)),
      method = method, seconds = seconds, io_read_s = io_read,
      io_write_candidates_s = io_write, definition = definition,
      stringsAsFactors = FALSE
    )
  }
  add("Exact Hash", r$exact_hash_s, "exact_hash_s")
  if (r$n == 10000) {
    add("Blocking + Exact Jaccard", common + r$exact_jaccard_s,
        "exact_hash_s + blocking_s + feature_preparation_s + exact_jaccard_s")
  }
  lsh_total <- common + r$lsh_buckets_s + r$lsh_join_score_rules_s + r$candidate_selection_s
  add("Blocking + MinHashLSH", lsh_total,
      "exact_hash_s + blocking_s + feature_preparation_s + lsh_buckets_s + lsh_join_score_rules_s + candidate_selection_s")
}
times <- do.call(rbind, time_rows)
times$phase_m1_s <- ifelse(times$n == 10000 & times$method == "Blocking + Exact Jaccard",
  raw$exact_jaccard_s[1], ifelse(times$n == 10000 & times$method == "Blocking + MinHashLSH",
    raw$feature_preparation_s[1] + raw$lsh_buckets_s[1] + raw$lsh_join_score_rules_s[1], NA_real_))
times$phase_m1_definition <- ifelse(is.na(times$phase_m1_s), "",
  ifelse(times$method == "Blocking + Exact Jaccard", "exact_jaccard_s",
    "feature_preparation_s + lsh_buckets_s + lsh_join_score_rules_s"))
write_utf8(times, file.path(tables, "benchmark_scaling_method_times.csv"))

io <- unique(times[c("n", "cohort", "io_read_s", "io_write_candidates_s")])
io_long <- rbind(
  data.frame(cohort = io$cohort, measure = "Đọc jobs_clean từ MongoDB", seconds = io$io_read_s),
  data.frame(cohort = io$cohort, measure = "Ghi ứng viên vào MongoDB", seconds = io$io_write_candidates_s)
)
p_io <- ggplot(io_long, aes(x = cohort, y = seconds, fill = measure)) +
  geom_col(position = "dodge", width = 0.72) +
  labs(title = "Thời gian I/O MongoDB theo quy mô",
       x = "Số dòng trong cohort", y = "Thời gian (giây)", fill = NULL) +
  theme_minimal(base_family = "sans", base_size = 12) +
  theme(legend.position = "bottom", panel.grid.minor = element_blank())
ggsave(file.path(figures, "benchmark_mongodb_io.png"), p_io,
       width = 9, height = 5.5, dpi = 300, bg = "white")

algorithm_times <- times
p_alg <- ggplot(algorithm_times, aes(x = n, y = seconds,
                                      color = method, group = method)) +
  geom_line(linewidth = 0.8, na.rm = TRUE) +
  geom_point(size = 3, na.rm = TRUE) +
  geom_text(aes(label = sprintf("%.1f s", seconds)),
            vjust = -0.8, show.legend = FALSE, size = 3.6, na.rm = TRUE) +
  scale_x_log10(breaks = c(10000, 100000, 606878),
                labels = c("10.000", "100.000", "606.878")) +
  scale_y_log10(breaks = c(1, 2, 5, 10, 20, 50, 100, 200, 500),
                labels = function(x) format(x, big.mark = ".", decimal.mark = ",",
                                             scientific = FALSE, trim = TRUE)) +
  labs(title = "Thời gian thuật toán sau khi đọc dữ liệu",
       subtitle = "Trục thời gian log10. Ở 10k: Exact Jaccard nhanh hơn MinHashLSH. I/O MongoDB ở biểu đồ riêng.",
       x = "Số dòng trong cohort", y = "Tổng thời gian thuật toán (giây, log10)", color = NULL) +
  theme_minimal(base_family = "sans", base_size = 12) +
  theme(legend.position = "bottom", panel.grid.minor = element_blank())
exact_10k <- algorithm_times$seconds[algorithm_times$n == 10000 &
                                       algorithm_times$method == "Blocking + Exact Jaccard"]
lsh_10k <- algorithm_times$seconds[algorithm_times$n == 10000 &
                                     algorithm_times$method == "Blocking + MinHashLSH"]
if (length(exact_10k) == 1L && length(lsh_10k) == 1L) {
  p_alg <- p_alg + labs(subtitle = sprintf(
    "Trục thời gian log10. Mốc 10k: Exact Jaccard %.1f giây < MinHashLSH %.1f giây. I/O MongoDB ở biểu đồ riêng.",
    exact_10k, lsh_10k))
}
ggsave(file.path(figures, "benchmark_algorithm_time.png"), p_alg,
       width = 10, height = 6, dpi = 300, bg = "white")

funnel <- rbind(
  data.frame(cohort = cohort$cohort, stage = "Mọi cặp N(N-1)/2", order = 1,
             pairs = cohort$raw_pairs),
  data.frame(cohort = cohort$cohort, stage = "Sau Blocking", order = 2,
             pairs = cohort$blocking_pairs),
  data.frame(cohort = cohort$cohort, stage = "Ứng viên LSH", order = 3,
             pairs = cohort$lsh_candidate_pairs),
  data.frame(cohort = cohort$cohort, stage = "Jaccard ≥ 0,80", order = 4,
             pairs = cohort$lsh_jaccard_ge_080),
  data.frame(cohort = cohort$cohort, stage = "High sau luật", order = 5,
             pairs = cohort$high_after_rules)
)
funnel$stage <- factor(funnel$stage,
                       levels = unique(funnel$stage[order(funnel$order)]))
write_utf8(funnel, file.path(tables, "benchmark_pair_funnel.csv"))
p_funnel <- ggplot(funnel, aes(x = stage, y = pairs, color = cohort,
                                group = cohort)) +
  geom_line(linewidth = 0.8) + geom_point(size = 2.5) +
  scale_y_log10(labels = function(x) format(x, big.mark = ".", decimal.mark = ",",
                                             scientific = FALSE)) +
  labs(title = "Số cặp còn lại sau từng bước lọc",
       subtitle = "Trục tung log10; số liệu là cặp, không phải số tin.",
       x = NULL, y = "Số cặp (log10)", color = "Cohort") +
  theme_minimal(base_family = "sans", base_size = 11) +
  theme(axis.text.x = element_text(angle = 18, hjust = 1),
        legend.position = "bottom", panel.grid.minor = element_blank())
ggsave(file.path(figures, "benchmark_pair_funnel.png"), p_funnel,
       width = 11, height = 6.5, dpi = 300, bg = "white")

buckets <- data.frame(cohort = cohort$cohort, n_cut_buckets = cohort$cut_buckets,
                      n_affected_records = cohort$cut_affected_records)
write_utf8(buckets, file.path(tables, "benchmark_oversized_buckets.csv"))
p_buckets <- ggplot(buckets, aes(x = cohort, y = n_cut_buckets)) +
  geom_col(fill = "#F8961E", width = 0.7) +
  geom_text(aes(label = paste0(n_cut_buckets, " buckets\n", n_affected_records,
                               " tin bị ảnh hưởng")), vjust = -0.25,
            size = 3.4, family = "sans") +
  labs(title = "Bucket vượt giới hạn 200 tin bị loại trước self-join",
       x = "Số dòng trong cohort", y = "Số bucket bị cắt") +
  expand_limits(y = max(buckets$n_cut_buckets, 1) * 1.24) +
  theme_minimal(base_family = "sans", base_size = 12) +
  theme(panel.grid.minor = element_blank())
ggsave(file.path(figures, "benchmark_oversized_buckets.png"), p_buckets,
       width = 9, height = 5.5, dpi = 300, bg = "white")

resources <- rbind(
  data.frame(cohort = cohort$cohort, metric = "Đỉnh RSS trong container Spark",
             value = cohort$peak_rss_mib, unit = "MiB"),
  data.frame(cohort = cohort$cohort, metric = "Spill bộ nhớ Spark",
             value = cohort$memory_spill_mib, unit = "MiB"),
  data.frame(cohort = cohort$cohort, metric = "Spill đĩa Spark",
             value = cohort$disk_spill_mib, unit = "MiB")
)
write_utf8(resources, file.path(tables, "benchmark_resource_usage.csv"))
p_resources <- ggplot(resources, aes(x = cohort, y = value, fill = metric)) +
  geom_col(width = 0.72) +
  facet_wrap(~metric, scales = "free_y", ncol = 1) +
  labs(title = "Đỉnh RAM và dữ liệu Spark spill",
       subtitle = "Mỗi ô dùng thang riêng; 0 MiB spill được giữ nguyên.",
       x = "Số dòng trong cohort", y = "MiB", fill = NULL) +
  theme_minimal(base_family = "sans", base_size = 11) +
  theme(legend.position = "none", panel.grid.minor = element_blank())
ggsave(file.path(figures, "benchmark_resource_usage.png"), p_resources,
       width = 9, height = 9, dpi = 300, bg = "white")

cat("R", as.character(getRversion()),
    "ggplot2", as.character(packageVersion("ggplot2")), "\n")
print(times[c("n", "method", "seconds", "io_read_s", "io_write_candidates_s")])
