#!/usr/bin/env Rscript

make_demo_before_after <- function(input_path, output_path,
                                   table_path = NULL, top_n = 10L) {
  if (!requireNamespace("ggplot2", quietly = TRUE)) stop("Thiếu package ggplot2")
  data <- read.csv(input_path, stringsAsFactors = FALSE, check.names = FALSE,
                   fileEncoding = "UTF-8", na.strings = character())
  required <- c("company_key", "location_norm", "year", "before_count", "after_count")
  missing <- setdiff(required, names(data))
  if (length(missing)) stop("CSV demo thiếu cột: ", paste(missing, collapse = ", "))
  data$before_count <- as.numeric(data$before_count)
  data$after_count <- as.numeric(data$after_count)
  if (anyNA(data$before_count) || anyNA(data$after_count) ||
      any(!is.finite(data$before_count)) || any(!is.finite(data$after_count)) ||
      any(data$before_count < 0) || any(data$after_count < 0)) {
    stop("before_count/after_count phải là số hữu hạn không âm")
  }

  published <- "exact_count" %in% names(data)
  count_columns <- c("before_count", if (published) "exact_count", "after_count")
  counts <- as.matrix(data[count_columns])
  collapse <- function(column, dimension) {
    value <- as.character(data[[column]])
    value[is.na(value) | !nzchar(value)] <- "(không rõ)"
    # Sum all count columns in one pass, without splitting each into a
    # separate R vector for every company or address.
    totals <- rowsum(counts, value, reorder = dimension == "Năm")
    grouped <- data.frame(group_value = rownames(totals), totals, row.names = NULL)
    grouped$dimension <- dimension
    if (published && dimension != "Năm") {
      grouped <- grouped[order(grouped$after_count == grouped$exact_count,
                               -grouped$before_count, grouped$group_value), , drop = FALSE]
    }
    if (dimension != "Năm") {
      if (!published) grouped <- grouped[order(-grouped$before_count, grouped$group_value), , drop = FALSE]
      grouped <- head(grouped, top_n)
    }
    grouped
  }
  plot_data <- rbind(
    collapse("company_key", "Công ty"),
    collapse("location_norm", "Địa điểm"),
    if (published && "job_industry" %in% names(data)) collapse("job_industry", "Ngành"),
    collapse("year", "Năm")
  )
  plot_data$group_label <- ifelse(nchar(plot_data$group_value) > 36,
    paste0(substr(plot_data$group_value, 1, 33), "…"), plot_data$group_value)
  plot_data$dimension <- factor(plot_data$dimension,
    levels = c("Công ty", "Địa điểm", "Ngành", "Năm"))
  labels <- if (published) c("Trước gộp", "Sau Exact Hash", "Sau duyệt thủ công")
    else c("Trước xử lý", "Sau xử lý")
  long <- do.call(rbind, lapply(seq_along(count_columns), function(i) data.frame(
    dimension = plot_data$dimension, group_label = plot_data$group_label,
    count_type = labels[i], count = plot_data[[count_columns[i]]])))
  long$count_type <- factor(long$count_type, levels = labels)
  long$group_label <- factor(long$group_label, levels = rev(unique(plot_data$group_label)))
  subtitle <- if (published) sprintf(
    "Toàn tập: %s trước gộp  |  %s sau Exact Hash\n%s sau duyệt thủ công",
    format(sum(data$before_count), big.mark = ".", decimal.mark = ","),
    format(sum(data$exact_count), big.mark = ".", decimal.mark = ","),
    format(sum(data$after_count), big.mark = ".", decimal.mark = ","))
    else "Công ty và địa điểm hiển thị tối đa 10 nhóm lớn nhất."

  p <- ggplot2::ggplot(long, ggplot2::aes(x = count, y = group_label,
      fill = count_type)) +
    ggplot2::geom_col(orientation = "y", position = ggplot2::position_dodge(width = 0.78), width = 0.70) +
    ggplot2::facet_wrap(~dimension, ncol = 1, scales = "free") +
    ggplot2::scale_fill_manual(values = if (published) c("#cbd5e1", "#3b82f6", "#0f3d5e") else c("#cbd5e1", "#0f3d5e")) +
    ggplot2::labs(title = "Số tin trước và sau khi xử lý trùng",
      subtitle = subtitle,
      x = "Số tin", y = NULL, fill = NULL) +
    ggplot2::theme_minimal(base_family = "sans", base_size = 14) +
    ggplot2::theme(axis.text.y = ggplot2::element_text(size = 12.5, angle = 0),
      strip.text = ggplot2::element_text(face = "bold", size = 14),
      plot.title.position = "plot",
      plot.title = ggplot2::element_text(size = 15, face = "bold"),
      plot.subtitle = ggplot2::element_text(size = 10.5),
      axis.text.x = ggplot2::element_text(size = 11),
      legend.text = ggplot2::element_text(size = 11),
      legend.position = "bottom", panel.grid.minor = ggplot2::element_blank())
  dir.create(dirname(output_path), recursive = TRUE, showWarnings = FALSE)
  ggplot2::ggsave(output_path, p, width = 8.4, height = if (published) 11.4 else 9.8, dpi = 300, bg = "white")
  if (!is.null(table_path)) {
    dir.create(dirname(table_path), recursive = TRUE, showWarnings = FALSE)
    utils::write.csv(plot_data[c("dimension", "group_value", count_columns)],
      table_path, row.names = FALSE, na = "", fileEncoding = "UTF-8")
  }
  cat("Demo chart written:", output_path, "rows:", nrow(data), "\n")
  invisible(list(plot_data = plot_data, plot = p))
}

if (sys.nframe() == 0L) {
  args <- commandArgs(trailingOnly = TRUE)
  root <- getwd()
  input <- if (length(args) >= 1L) args[[1]] else
    file.path(root, "outputs", "r_inputs", "demo_before_after_current.csv")
  output <- if (length(args) >= 2L) args[[2]] else
    file.path(root, "outputs", "r_figures", "demo_before_after.png")
  table <- if (length(args) >= 3L) args[[3]] else
    file.path(root, "outputs", "r_tables", "demo_before_after_plot_data.csv")
  make_demo_before_after(input, output, table)
}
