# Rebuild four Model 1–6 comparison plots using ggplot2.
# Default: preview PNG files under analysis/chart_preview.
# After approval: Rscript analysis/ggplot_model_comparison.R --publish
# writes website SVGs and four PDF files under output/figures.

Sys.unsetenv(c("LC_ALL", "LC_CTYPE", "LANG"))
try(Sys.setlocale("LC_CTYPE", ""), silent = TRUE)

if (dir.exists(".Rlib")) {
  .libPaths(c(normalizePath(".Rlib", winslash = "/", mustWork = TRUE), .libPaths()))
}

suppressPackageStartupMessages({
  library(ggplot2)
  library(scales)
})

args <- commandArgs(trailingOnly = TRUE)
publish <- "--publish" %in% args
metrics <- read.csv("analysis/model_comparison_metrics.csv", check.names = FALSE)
preview_dir <- "analysis/chart_preview"
site_dir <- "assets/charts"
pdf_dir <- "output/figures"
dir.create(preview_dir, recursive = TRUE, showWarnings = FALSE)
if (publish) {
  dir.create(site_dir, recursive = TRUE, showWarnings = FALSE)
  dir.create(pdf_dir, recursive = TRUE, showWarnings = FALSE)
}

model_palette <- c(
  "Model 1" = "#E5A52C",
  "Model 2" = "#F0BF58",
  "Model 3" = "#F3D2C1",
  "Model 4" = "#E9799E",
  "Model 5" = "#C8698A",
  "Model 6" = "#A4486B"
)

make_chart <- function(metric, title, stem) {
  values <- metrics[[metric]]
  lower <- min(values) - 1000
  upper <- max(values) + 1000
  chart_data <- data.frame(
    model = factor(metrics$model, levels = metrics$model),
    value = values
  )
  chart_data$x <- seq_len(nrow(chart_data))
  y_ticks <- pretty(c(lower, upper), n = 5)
  inner_margin <- min(500, (upper - lower) * 0.15)
  y_ticks <- y_ticks[y_ticks > lower + inner_margin & y_ticks < upper - inner_margin]
  y_ticks <- sort(unique(c(lower, y_ticks, upper)))
  tick_labels <- comma(y_ticks)
  tick_labels[1] <- paste0("// ", tick_labels[1])

  p <- ggplot(chart_data) +
    geom_rect(
      aes(xmin = x - 0.34, xmax = x + 0.34, ymin = lower, ymax = value, fill = model),
      color = NA
    ) +
    geom_text(
      aes(x = x, y = value, label = comma(value)),
      vjust = -0.65,
      color = "#4A3F35",
      size = 3.7,
      family = "sans"
    ) +
    scale_fill_manual(values = model_palette, guide = "none") +
    scale_x_continuous(
      breaks = chart_data$x,
      labels = as.character(chart_data$model),
      expand = expansion(add = 0.55)
    ) +
    scale_y_continuous(
      limits = c(lower, upper),
      breaks = y_ticks,
      labels = tick_labels,
      expand = expansion(mult = c(0, 0))
    ) +
    labs(
      title = title,
      subtitle = paste0(
        "LOOCV｜觀看次數｜斷軸：省略 0 至 ", comma(lower),
        "；範圍 ", comma(lower), "–", comma(upper)
      ),
      x = NULL,
      y = "誤差（觀看次數）",
      caption = "// 表示 0 至 y 軸下界之間未顯示；柱高由下界起算。"
    ) +
    theme_minimal(base_size = 12, base_family = "sans") +
    theme(
      plot.background = element_rect(fill = "#FFFFFF", color = NA),
      panel.background = element_rect(fill = "#FFFFFF", color = NA),
      panel.grid.minor = element_blank(),
      panel.grid.major.x = element_blank(),
      panel.grid.major.y = element_line(color = "#F1E7D6", linewidth = 0.5),
      axis.line.y = element_line(color = "#B8A58C", linewidth = 0.45),
      plot.title = element_text(color = "#4A3F35", face = "bold", size = 16),
      plot.subtitle = element_text(color = "#817365", size = 9),
      axis.text = element_text(color = "#6D5D4F"),
      axis.title.y = element_text(color = "#817365", size = 9),
      plot.caption = element_text(color = "#817365", hjust = 0, size = 8),
      plot.margin = margin(14, 20, 12, 12)
    )

  ggsave(
    filename = file.path(preview_dir, paste0(stem, ".png")),
    plot = p,
    width = 8.4,
    height = 5.2,
    units = "in",
    dpi = 180,
    bg = "white"
  )
  if (publish) {
    ggsave(
      filename = file.path(site_dir, paste0(stem, ".png")),
      plot = p,
      width = 8.4,
      height = 5.2,
      units = "in",
      bg = "white"
    )
    ggsave(
      filename = file.path(pdf_dir, paste0(stem, ".pdf")),
      plot = p,
      width = 8.4,
      height = 5.2,
      units = "in",
      device = grDevices::cairo_pdf,
      bg = "white"
    )
  }

  message(sprintf("%s: lower=%s upper=%s", stem, comma(lower), comma(upper)))
}

make_chart("mae_7d", "Model 1～6｜7 日 MAE 比較", "model_7d_mae")
make_chart("mae_30d", "Model 1～6｜30 日 MAE 比較", "model_30d_mae")
make_chart("rmse_7d", "Model 1～6｜7 日 RMSE 比較", "model_7d_rmse")
make_chart("rmse_30d", "Model 1～6｜30 日 RMSE 比較", "model_30d_rmse")
