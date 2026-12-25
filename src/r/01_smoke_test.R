suppressPackageStartupMessages({
  library(ggplot2)
  library(irr)
})

summary <- read.csv("outputs/smoke_summary.csv", fileEncoding = "UTF-8")
stopifnot(
  getRversion() == "4.4.3",
  nrow(summary) == 2L,
  sum(summary$raw_rows) == 1000L,
  sum(summary$raw_rows[summary$sample_group == "IT phần mềm"]) == 250L,
  all(summary$raw_rows == summary$exact_canonical_rows + summary$redundant_rows)
)

chart_data <- rbind(
  data.frame(nhom = summary$sample_group, buoc = "Đầu vào", so_tin = summary$raw_rows),
  data.frame(nhom = summary$sample_group, buoc = "Tin đại diện", so_tin = summary$exact_canonical_rows)
)
chart_data$buoc <- factor(chart_data$buoc, levels = c("Đầu vào", "Tin đại diện"))
plot <- ggplot(chart_data, aes(nhom, so_tin, fill = buoc)) +
  geom_col(position = "dodge", width = 0.65) +
  scale_fill_manual(values = c("#245B83", "#33A090")) +
  labs(title = "Kiểm thử xử lý tin tuyển dụng Tinix", x = NULL, y = "Số tin", fill = NULL) +
  theme_minimal(base_size = 13)

ggsave("outputs/smoke_summary.png", plot, width = 7, height = 4, dpi = 150, bg = "white")

options(repos = c(CRAN = Sys.getenv("TINIX_CRAN", unset = "https://cloud.r-project.org")))
renv::snapshot(project = getwd(), lockfile = "renv.lock", packages = c("ggplot2", "irr", "renv"), prompt = FALSE)
stopifnot(file.info("outputs/smoke_summary.png")$size > 0, file.info("renv.lock")$size > 0)
cat(sprintf("CSV -> R PASS R=%s ggplot2=%s irr=%s inputs=1000 IT=250 outputs/smoke_summary.png renv.lock\n",
            getRversion(), packageVersion("ggplot2"), packageVersion("irr")))
