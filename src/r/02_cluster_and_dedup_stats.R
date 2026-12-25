#!/usr/bin/env Rscript

args <- commandArgs(trailingOnly = TRUE)
root <- if (length(args)) args[[1]] else getwd()
bench <- file.path(root, "outputs", "benchmarks")
inputs <- file.path(root, "outputs", "r_inputs")
tables <- file.path(root, "outputs", "r_tables")
figures <- file.path(root, "outputs", "r_figures")
dir.create(tables, recursive = TRUE, showWarnings = FALSE)
dir.create(figures, recursive = TRUE, showWarnings = FALSE)
suppressPackageStartupMessages(library(ggplot2))

read_utf8 <- function(path) {
  read.csv(path, stringsAsFactors = FALSE, check.names = FALSE,
           fileEncoding = "UTF-8", na.strings = character())
}
write_utf8 <- function(data, path) {
  write.csv(data, path, row.names = FALSE, na = "", fileEncoding = "UTF-8")
}
skewness_adjusted <- function(x) {
  x <- x[is.finite(x)]
  n <- length(x)
  s <- stats::sd(x)
  if (n < 3L || is.na(s) || s == 0) return(NA_real_)
  n / ((n - 1) * (n - 2)) * sum(((x - mean(x)) / s)^3)
}

cluster_path <- file.path(bench, "exact_clusters.csv")
if (!file.exists(cluster_path)) stop("Thiếu outputs/benchmarks/exact_clusters.csv")
clusters <- read_utf8(cluster_path)
if (!all(c("company_key", "cluster_size") %in% names(clusters))) {
  stop("exact_clusters.csv cần có company_key và cluster_size")
}
clusters$cluster_size <- as.numeric(clusters$cluster_size)
if (anyNA(clusters$cluster_size) || any(clusters$cluster_size < 2)) {
  stop("cluster_size phải là số >= 2; exact_clusters.csv chỉ lưu cụm có trùng")
}

sizes <- clusters$cluster_size
summary <- data.frame(
  n_clusters = length(sizes),
  total_redundant = sum(sizes - 1),
  median = stats::median(sizes),
  IQR = stats::IQR(sizes),
  P95 = unname(stats::quantile(sizes, 0.95, type = 7)),
  max = max(sizes),
  skewness_adjusted_fisher_pearson = skewness_adjusted(sizes),
  duplicate_rate_denominator = 606878,
  total_record_duplicate_rate = sum(sizes - 1) / 606878,
  stringsAsFactors = FALSE
)
write_utf8(summary, file.path(tables, "exact_cluster_summary.csv"))

freq <- as.data.frame(table(cluster_size = sizes), stringsAsFactors = FALSE)
freq$cluster_size <- as.numeric(as.character(freq$cluster_size))
freq$n_clusters <- as.integer(freq$Freq)
freq$Freq <- NULL
write_utf8(freq, file.path(tables, "exact_cluster_size_distribution.csv"))
p_cluster <- ggplot(freq, aes(x = cluster_size, y = n_clusters)) +
  geom_col(fill = "#277DA1", width = 0.82) +
  scale_y_log10() +
  scale_x_continuous(breaks = c(2, 3, 5, 10, 20, 40, 60)) +
  labs(title = "Kích thước các cụm tin trùng chính xác",
       subtitle = paste0("Chỉ gồm cụm có từ 2 tin; cụm lớn nhất = ", max(sizes),
                         ". Trục số cụm dùng log10."),
       x = "Số tin trong cụm", y = "Số cụm (log10)") +
  theme_minimal(base_family = "sans", base_size = 12) +
  theme(panel.grid.minor = element_blank())
ggsave(file.path(figures, "exact_cluster_size_distribution.png"), p_cluster,
       width = 11, height = 6.5, dpi = 300, bg = "white")

strata_path <- file.path(inputs, "duplicate_rate_strata.csv")
company_path <- file.path(inputs, "company_bootstrap.csv")
if (!file.exists(strata_path) || !file.exists(company_path)) {
  stop("Thiếu r_inputs. Chạy src/ingest/prepare_diagnostics_and_r_inputs.py trước.")
}
strata <- read_utf8(strata_path)
required_strata <- c("dimension", "group_value", "n_raw", "n_unique_exact",
                     "n_redundant", "exact_duplicate_rate")
if (!all(required_strata %in% names(strata))) stop("Thiếu cột trong duplicate_rate_strata.csv")
strata$n_raw <- as.numeric(strata$n_raw)
strata$n_unique_exact <- as.numeric(strata$n_unique_exact)
strata$n_redundant <- as.numeric(strata$n_redundant)
strata$exact_duplicate_rate <- as.numeric(strata$exact_duplicate_rate)
for (dimension in c("year", "industry", "location")) {
  part <- strata[strata$dimension == dimension, , drop = FALSE]
  part <- part[order(-part$n_raw, part$group_value), , drop = FALSE]
  filename <- switch(dimension, year = "duplicate_rate_by_year.csv",
                     industry = "duplicate_rate_by_industry.csv",
                     location = "duplicate_rate_by_location.csv")
  if (dimension == "industry") part <- head(part, 20L)
  if (dimension == "location") part <- head(part, 30L)
  write_utf8(part, file.path(tables, filename))
}

companies <- read_utf8(company_path)
numeric_cols <- c("all_n_raw", "all_n_redundant", "it_n_raw", "it_n_redundant")
for (column in numeric_cols) companies[[column]] <- as.numeric(companies[[column]])
companies$unknown_employer_proxy <- grepl("^unknown-row:", companies$bootstrap_company)

cluster_bootstrap_rate <- function(data, denominator, numerator, seed, B = 1000L) {
  data <- data[data[[denominator]] > 0, , drop = FALSE]
  n_clusters <- nrow(data)
  if (!n_clusters) stop("Bootstrap không có cụm công ty đủ dữ liệu")
  den <- data[[denominator]]
  num <- data[[numerator]]
  estimate <- sum(num) / sum(den)
  set.seed(seed)
  boot <- replicate(B, {
    sampled <- sample.int(n_clusters, n_clusters, replace = TRUE)
    sum(num[sampled]) / sum(den[sampled])
  })
  ci <- stats::quantile(boot, c(0.025, 0.975), na.rm = TRUE, names = FALSE, type = 7)
  data.frame(
    scope = if (grepl("^it_", denominator)) "IT phần mềm" else "Toàn bộ dữ liệu",
    n_company_clusters = n_clusters,
    n_unknown_employer_rows_as_singleton_clusters = sum(data$unknown_employer_proxy),
    n_raw = sum(den), n_redundant = sum(num),
    duplicate_rate = estimate, ci_95_low = ci[[1]], ci_95_high = ci[[2]],
    bootstrap_replicates = B, seed = seed,
    bootstrap_unit = "company_key; missing/placeholder employer rows are individual proxy clusters",
    stringsAsFactors = FALSE
  )
}
bootstrap <- rbind(
  cluster_bootstrap_rate(companies, "all_n_raw", "all_n_redundant", 20261122L),
  cluster_bootstrap_rate(companies, "it_n_raw", "it_n_redundant", 20261123L)
)
write_utf8(bootstrap, file.path(tables, "exact_duplicate_rate_cluster_bootstrap.csv"))

cat("R", as.character(getRversion()),
    "ggplot2", as.character(packageVersion("ggplot2")), "\n")
print(summary)
print(bootstrap)
