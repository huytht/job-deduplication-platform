"use strict";

const $ = id => document.getElementById(id);

const labels = {
  high: "Nghi trùng cao",
  review_needed: "Cần xem lại",
  pending: "Chờ rà soát",
  merged: "Đã gộp",
  kept_separate: "Giữ riêng",
  uncertain: "Chưa đủ thông tin",
  location_diff: "Khác địa điểm",
  experience_diff: "Khác cấp bậc KN",
  requirement_exp_years_diff: "Khác số năm KN",
  experience_unresolved: "Nhãn 'Không'",
  industry_diff: "Chéo ngành",
  requirements_missing: "Thiếu yêu cầu",
  graph_near: "Đồ thị gần trùng",
  graph_and_exact: "Exact + Đồ thị",
  exact_only: "Chỉ Exact Hash",
};

const RULE_CHIPS = [
  ["location_diff", "Địa điểm"],
  ["experience_diff", "Cấp bậc KN"],
  ["requirement_exp_years_diff", "Số năm KN"],
  ["experience_unresolved", "Nhãn 'Không'"],
];

const QUICK_REASONS = [
  "Cùng vị trí và điều kiện, chỉ khác bố cục.",
  "Khác số năm kinh nghiệm / địa điểm / cấp bậc.",
  "Nhãn kinh nghiệm 'Không', giữ riêng an toàn.",
];

const BENCHMARK_FIGS = [
  ["stage3_ml_triage_and_importance.png", "Phân luồng bằng Random Forest (1.113.112 cặp thực tế)", "Biến thể IT · 1.200 cặp CV: AUC = 1,000"],
  ["stage3_graph_topology.png", "Hợp nhất bằng đồ thị & Tỉa cạnh trong cụm thưa (490.331 cạnh)", "Cụm thưa (<0,50): 51 → 15"],
  ["stage2_method_threshold_curve.png", "Đối chứng phương pháp theo ngưỡng τ (MinHashLSH · 2-gram · TF-IDF)", "Biến thể IT · 1.400 cặp"],
  ["stage2_scaling_law.png", "Thời gian và số cặp trên 5 quy mô (10k → 607k)", "Hồi quy mô tả OLS"],
  ["perturbation_eval_comparison.png", "Kiểm thử biến thể IT trên 7 kịch bản", "1.200 cặp nhị phân: F1 = 1,000 · 200 ca S7: 0 tự gộp"],
  ["benchmark_pair_funnel.png", "Phễu số lượng cặp qua các tầng xử lý", "-99,9959% ứng viên"],
  ["benchmark_algorithm_time.png", "Thời gian thuần theo thuật toán (log10)", "606k: 422,7 s"],
  ["benchmark_oversized_buckets.png", "Cắt bucket > 200 tin chống skew", "442 bucket cắt"],
  ["benchmark_resource_usage.png", "RAM RSS tối đa & Spill đĩa/bộ nhớ", "Spill = 0 MiB"],
  ["benchmark_mongodb_io.png", "Chi phí I/O đọc/ghi MongoDB Spark Connector", "Đọc 39,8s · Ghi 1,3s"],
];

const R_FIGS = [
  ["stage3_macro_before_after.png", "Hiệu quả khử trùng đa tầng trên bức tranh thị trường 3 tầng", "606.878 → 478.693 (-21,1%)"],
  ["stage3_glm_forest_plot.png", "Hồi quy Logistic GLM yếu tố tin trùng (Cluster-Robust SE)", "N = 606.878 · 109.320 cụm"],
  ["stage3_company_archetypes.png", "Phân cụm K-Means 4 hình mẫu doanh nghiệp (109.320 công ty)", "26,8% DN → 99,7% tin dư"],
  ["skew_lorenz_curve.png", "Đường cong Lorenz & Hệ số Gini (Data Skew)", "Gini cặp = 0,998"],
  ["demand_inflation_bias.png", "Tỷ lệ thổi phồng số lượng tin theo ngành (Exact Hash)", "Max +12,7% ngành"],
  ["rule_attribution_breakdown.png", "Đóng góp kích hoạt của 4 luật thuộc tính (IT)", "179/267 cặp IT"],
  ["exact_cluster_size_distribution.png", "Phân phối kích thước cụm Exact Hash", "28.859 cụm · max 61 tin"],
];

const numFmt = new Intl.NumberFormat("vi-VN");
const scoreFmt = new Intl.NumberFormat("vi-VN", { minimumFractionDigits: 3, maximumFractionDigits: 3 });

let current = null;
let currentClusterId = null;
let queueRequest = 0;
let detailRequest = 0;
let clusterQueueReq = 0;
let clusterDetailReq = 0;

function el(tag, text, cls) {
  const node = document.createElement(tag);
  if (text != null) node.textContent = text;
  if (cls) node.className = cls;
  return node;
}

function fmtInt(value) {
  const n = Number(value);
  return Number.isFinite(n) ? numFmt.format(n) : "—";
}

function fmtDec(value, digits = 3) {
  const n = Number(value);
  return Number.isFinite(n)
    ? n.toLocaleString("vi-VN", { minimumFractionDigits: digits, maximumFractionDigits: digits })
    : "—";
}

function fmtPct(ratio, digits = 2) {
  const n = Number(ratio);
  return Number.isFinite(n)
    ? (n * 100).toLocaleString("vi-VN", { minimumFractionDigits: digits, maximumFractionDigits: digits }) + "%"
    : "—";
}

let researchSession = null;
async function api(url, options = {}) {
  const headers = new Headers(options.headers || {});
  if (!['GET', 'HEAD', 'OPTIONS'].includes((options.method || 'GET').toUpperCase())) {
    const auth = await fetch('/api/auth/me', {credentials: 'same-origin'});
    const session = await auth.json();
    if (!session.user || !session.csrf_token) throw Error('Vui lòng đăng nhập lại trong ứng dụng.');
    headers.set('X-CSRF-Token', session.csrf_token);
  }
  const response = await fetch(url, {...options, headers, credentials: 'same-origin'});
  if (response.ok) return response.json();
  const body = await response.json().catch(() => ({}));
  throw Error(typeof body.detail === "string" ? body.detail : "Yêu cầu không thành công.");
}

const notify = text => { $("message").textContent = text; };
const report = error => notify(error.message);
const pairUrl = id => "/api/pairs/" + encodeURIComponent(id);

function switchTab(name) {
  const mapping = {
    overview: ["overviewTab", "overviewPanel"],
    clusters: ["clustersTab", "clustersPanel"],
    benchmark: ["benchmarkTab", "benchmarkPanel"],
    stats: ["statsTab", "statsPanel"],
  };
  for (const [key, [tabId, panelId]] of Object.entries(mapping)) {
    const active = key === name;
    $(tabId).setAttribute("aria-pressed", String(active));
    $(panelId).hidden = !active;
  }
  if (name === "stats" && ["reviewer", "publisher", "admin"].includes(researchSession?.user?.role)) api("/api/stats").then(showStats).catch(report);
}

function switchClusterMode(mode) {
  const isExplore = mode === "explore";
  $("clusterExplorerView").hidden = !isExplore;
  $("borderlineReviewView").hidden = isExplore;
  $("modeClustersBtn").className = isExplore ? "primary" : "";
  $("modeBorderlineBtn").className = isExplore ? "" : "primary";
}

function openLightbox(src, title) {
  $("lightboxImg").src = src;
  $("lightboxImg").alt = title;
  $("lightboxTitle").textContent = title;
  $("lightbox").showModal();
}

function makeBarRow(label, valueText, pct, colorClass = "") {
  const item = el("div", null, "bar-item");
  const top = el("div", null, "bar-label-row");
  top.append(el("span", label), el("strong", valueText));
  const track = el("div", null, "bar-track");
  const fill = el("div", null, "bar-fill " + colorClass);
  fill.style.width = `${Math.max(2, Math.min(100, pct))}%`;
  track.append(fill);
  item.append(top, track);
  return item;
}

function makeFigureCard(src, title, badgeText) {
  const card = el("figure", null, "fig-card");
  const top = el("div", null, "fig-top");
  top.append(el("strong", title));
  if (badgeText) top.append(el("span", badgeText, "pill pill-primary"));
  const img = el("img");
  img.src = src;
  img.alt = title;
  img.loading = "lazy";
  img.onclick = () => openLightbox(src, title);
  card.append(top, img);
  return card;
}

function makeTable(headers, rows, numericCols = new Set()) {
  const table = el("table");
  const thead = table.createTHead();
  const hrow = thead.insertRow();
  headers.forEach((h, idx) => {
    const th = el("th", h, numericCols.has(idx) ? "num" : "");
    th.scope = "col";
    hrow.append(th);
  });
  const tbody = table.createTBody();
  for (const r of rows) {
    const tr = tbody.insertRow();
    r.forEach((cell, idx) => tr.append(el("td", cell, numericCols.has(idx) ? "num" : "")));
  }
  return table;
}

function appendDrawerTable(container, title, headers, rows, numericCols = new Set()) {
  if (!rows.length) return;
  container.append(el("h3", title));
  const wrap = el("div", null, "table-wrap");
  wrap.append(makeTable(headers, rows, numericCols));
  container.append(wrap);
}

function renderOverview(data) {
  const live = data.live || {};
  const tables = data.tables || {};
  const autoSum = live.auto_summary || {};
  const macroOverall = (tables.stage3_macro || []).find(r => r.dimension === "year");
  const guardedRow = (tables.stage3_graph_topology || []).find(r => r.config === "tau_0.80_chain_guarded");
  const rfRow = (tables.stage3_ml_summary || []).find(r => r.model_key === "random_forest");

  const rawTotal = Number(macroOverall?.raw_sum || live.raw_jobs || 606878);
  const autoFinal = Number(macroOverall?.auto_final_sum || 478693);
  const removedTotal = rawTotal - autoFinal;
  const exactUnique = Number(macroOverall?.exact_sum || 569111);

  $("headerMeta").replaceChildren(
    el("span", "Sẵn sàng", "pill pill-ready"),
    el("span", `${fmtInt(rawTotal)} → ${fmtInt(autoFinal)} (-${fmtDec((removedTotal / rawTotal) * 100, 2)}%)`, "pill pill-primary"),
    el("span", `${fmtInt(live.auto_clusters_count || autoSum.stored_clusters)} cụm khám phá`, "pill")
  );

  $("clusterTopBadges").replaceChildren(
    el("span", `Đã lưu: ${fmtInt(autoSum.stored_clusters)} cụm ≥2 tin`, "pill pill-primary"),
    el("span", `Cụm có tỉa cạnh: ${fmtInt(autoSum.guarded_clusters)} cụm`, "pill pill-warn"),
    el("span", `Cụm IT: ${fmtInt(autoSum.it_clusters)} cụm`, "pill pill-ok")
  );

  const kpis = [
    ["Dữ liệu nguồn Tinix", fmtInt(rawTotal), "109.320 công ty · Benchmark 0 MiB spill"],
    ["Sau tự động hợp nhất", fmtInt(autoFinal), `Đánh dấu dư ${fmtInt(removedTotal)} bản ghi (-${fmtDec((removedTotal / rawTotal) * 100, 2)}%)`],
    ["Thành phần đồ thị (Tầng 4)", guardedRow ? fmtInt(guardedRow.n_components) : "47.360", `Đánh dấu dư ${guardedRow ? fmtInt(guardedRow.n_removed_near_dups) : "90.418"} gần trùng · Thưa ${guardedRow ? fmtInt(guardedRow.n_sparse_components) : "15"}`],
    ["MLlib Random Forest (tập biến thể IT)", rfRow ? `F1 = ${fmtDec(rfRow.f1, 3)}` : "F1 = 1,000", "1.200 cặp CV · 200 ca mơ hồ S7: 0 tự gộp"],
  ];
  $("overviewKpis").replaceChildren(...kpis.map(([label, val, sub]) => {
    const box = el("div", null, "kpi-card");
    box.append(el("div", label, "kpi-label"), el("div", val, "kpi-value"), el("div", sub, "kpi-sub"));
    return box;
  }));

  // 4-Stage Automated Pipeline Funnel
  const funnelSteps = [
    ["1. Dữ liệu thô ban đầu (jobs_raw)", rawTotal, "slate"],
    ["2. Sau Tầng 1 Exact Hash (SHA-256)", exactUnique, ""],
    ["3. Sau Tầng 4 Đồ thị có tỉa cạnh cụm thưa", autoFinal, "ok"],
  ];
  $("funnelChart").replaceChildren(
    ...funnelSteps.map(([label, val, color]) =>
      makeBarRow(label, `${fmtInt(val)} tin (${fmtDec((val / rawTotal) * 100, 1)}%)`, (val / rawTotal) * 100, color)
    ),
    el("div", "Không gian cặp thu gọn: 184,15 tỷ → 47,48 triệu (Blocking) → 7,495 triệu (LSH) → 481.499 cạnh còn lại sau khi tỉa.", "muted")
  );

  // Stage 3A MLlib Real Triage Bars
  const triageRows = (tables.stage3_ml_triage || []).map(r => [
    `${r.ml_decision === "auto_merge" ? "Auto-Merge" : (r.ml_decision === "auto_keep_separate" ? "Auto-Keep" : "Borderline")} [${r.rule_status}]`,
    Number(r.pair_count),
    Number(r.share_total) * 100,
    r.ml_decision === "auto_merge" ? "ok" : (r.rule_status === "review_needed" ? "warn" : "teal"),
  ]).sort((a, b) => b[1] - a[1]);

  const triageNodes = triageRows.length
    ? triageRows.map(([lbl, cnt, pct, cls]) => makeBarRow(lbl, `${fmtInt(cnt)} cặp (${fmtDec(pct, 1)}%)`, pct, cls))
    : [makeBarRow("Auto-Merge [high]", "330.188 cặp (29,7%)", 29.7, "ok")];
  $("mlTriageVisual").replaceChildren(...triageNodes);

  // Quick Demo Cards
  const demoNodes = (data.project?.demo_cases || []).map(item => {
    const card = el("div", null, "demo-card");
    const info = el("div", null, "demo-info");
    info.append(
      el("strong", `${item.label} · ${item.company}`),
      el("span", `Jaccard ${scoreFmt.format(item.jaccard)} · ${item.suggested_action}`, "muted")
    );
    const btn = el("button", "Xem đối chiếu", "primary");
    btn.type = "button";
    btn.onclick = () => openDemoPair(item.pair_id).catch(report);
    card.append(info, btn);
    return card;
  });
  $("demoCases").replaceChildren(...demoNodes);
}

function renderVisualGalleries(data) {
  const tables = data.tables || {};
  const figures = new Set(data.figures || []);

  const pertBest = (tables.perturbation_methods || []).find(r => String(r.method).includes("Luật"));
  const regLsh = (tables.stage2_regression || []).find(r => String(r.metric).includes("Thời gian tính toán LSH"));
  const grd = (tables.stage3_graph_topology || []).find(r => r.config === "tau_0.80_chain_guarded");
  const rfRow = (tables.stage3_ml_summary || []).find(r => r.model_key === "random_forest");

  const pills = [
    el("span", `MLlib Random Forest (tập biến thể IT · 1.200 cặp CV): AUC = ${rfRow ? fmtDec(rfRow.auc_roc, 3) : "1,000"}`, "pill pill-primary"),
    el("span", `Hợp nhất bằng đồ thị (τ=0,80 · tỉa cạnh cụm thưa <0,50): ${grd ? fmtInt(grd.n_components) : "47.360"} thành phần · cụm thưa 51 → ${grd ? fmtInt(grd.n_sparse_components) : "15"}`, "pill pill-ok"),
    el("span", `Kiểm thử biến thể IT: F1 = ${pertBest ? fmtDec(pertBest.f1, 3) : "1,000"} (200 ca S7: 0 tự gộp)`, "pill pill-primary"),
  ];
  if (regLsh) {
    pills.push(el("span", `Hồi quy mô tả trên 5 quy mô (OLS): β̂ = ${fmtDec(regLsh.beta, 3)} (R² = ${fmtDec(regLsh.r_squared, 4)})`, "pill pill-warn"));
  }
  $("benchSummaryPills").replaceChildren(...pills);

  $("benchmarkCharts").replaceChildren(
    ...BENCHMARK_FIGS.filter(([file]) => figures.has(file)).map(([file, title, badge]) =>
      makeFigureCard(`/api/r-figures/${file}`, title, badge)
    )
  );

  const bTables = el("div");
  appendDrawerTable(
    bTables,
    "Mô hình MLlib trên tập biến thể IT (Group-CV 5-fold: 1.200 cặp + 200 ca mơ hồ S7)",
    ["Mô hình", "OOF n", "AUC ROC", "F1", "CV (s)", "Fit (s)", "S7 Auto-Merge", "S7 Borderline", "S7 Auto-Keep"],
    (tables.stage3_ml_summary || []).map(r => [
      r.model_label, fmtInt(r.n_binary_oof), fmtDec(r.auc_roc, 4), fmtDec(r.f1, 4),
      fmtDec(r.cv_5fold_seconds, 2), fmtDec(r.full_fit_seconds, 2),
      fmtInt(r.s7_auto_merge), fmtInt(r.s7_borderline_exception), fmtInt(r.s7_auto_keep_separate),
    ]),
    new Set([1, 2, 3, 4, 5, 6, 7, 8])
  );
  appendDrawerTable(
    bTables,
    "Hợp nhất bằng đồ thị & Tỉa cạnh trong cụm thưa (490.331 cạnh đầu vào)",
    ["Cấu hình", "τ", "Tỉa cạnh cụm thưa", "Số cạnh", "Thành phần", "Tin gần trùng gộp", "Max cụm", "Cụm thưa (<0,50)", "Mật độ TB"],
    (tables.stage3_graph_topology || []).map(r => [
      r.config, fmtDec(r.min_jaccard, 2), r.chain_guard === "TRUE" || r.chain_guard === "True" ? "Có (mật độ <0,50; cắt <0,90)" : "Không",
      fmtInt(r.n_edges), fmtInt(r.n_components), fmtInt(r.n_removed_near_dups),
      fmtInt(r.max_component_size), fmtInt(r.n_sparse_components), fmtDec(r.mean_edge_density, 4),
    ]),
    new Set([1, 3, 4, 5, 6, 7, 8])
  );
  appendDrawerTable(
    bTables,
    "Đối chứng phương pháp & ngưỡng (1.400 cặp biến thể IT)",
    ["Cấu hình", "Bảng LSH", "τ", "Luật", "Prec.", "Rec.", "F1", "S3 Rec.", "S7 nhầm", "Giây"],
    (tables.stage2_methods || []).map(r => [
      r.config_label, fmtInt(r.num_hash_tables), fmtDec(r.threshold, 2),
      r.uses_rules === "TRUE" || r.uses_rules === "true" ? "Có" : "Không",
      fmtDec(r.precision, 3), fmtDec(r.recall, 3), fmtDec(r.f1, 3), fmtPct(r.s3_recall, 1), fmtInt(r.s7_false_merge), fmtDec(r.seconds, 2),
    ]),
    new Set([1, 2, 4, 5, 6, 7, 8, 9])
  );
  appendDrawerTable(
    bTables,
    "Hồi quy mô tả trên 5 quy mô (OLS log-log)",
    ["Chỉ số", "Số mốc", "Hệ số mũ β̂", "95% CI", "R²", "p-value (β=0)"],
    (tables.stage2_regression || []).map(r => [
      r.metric, fmtInt(r.n_points), fmtDec(r.beta, 4), `[${fmtDec(r.beta_ci_low, 3)} ; ${fmtDec(r.beta_ci_high, 3)}]`, fmtDec(r.r_squared, 4), r.p_value,
    ]),
    new Set([1, 2, 4])
  );
  $("benchmarkDataTables").replaceChildren(bTables);

  // Tab 4: R Charts + Tables
  $("rCharts").replaceChildren(
    ...R_FIGS.filter(([file]) => figures.has(file)).map(([file, title, badge]) =>
      makeFigureCard(`/api/r-figures/${file}`, title, badge)
    )
  );

  const rTables = el("div");
  appendDrawerTable(
    rTables,
    "Biến dạng thống kê thị trường qua 3 tầng (Raw → Exact → Auto Graph)",
    ["Chiều phân tích", "Số nhóm", "Tin gốc", "Sau Tầng 1", "Sau Đồ thị", "Giảm (%)", "Phồng max (%)", "Dịch hạng max", "Spearman ρ", "Kendall τ"],
    (tables.stage3_macro || []).map(r => [
      r.dimension, fmtInt(r.n_groups_evaluated), fmtInt(r.raw_sum), fmtInt(r.exact_sum), fmtInt(r.auto_final_sum),
      fmtDec(r.total_reduction_pct, 2) + "%", fmtDec(r.max_group_inflation_pct, 2) + "%",
      fmtInt(r.max_abs_rank_shift), fmtDec(r.spearman_rho, 4), fmtDec(r.kendall_tau, 4),
    ]),
    new Set([1, 2, 3, 4, 5, 6, 7, 8, 9])
  );
  appendDrawerTable(
    rTables,
    "Mô hình GLM hồi quy tỷ lệ trùng toàn tập (606.878 dòng · 109.320 cụm công ty)",
    ["Biến dự báo", "Odds Ratio (OR)", "95% Cluster-Robust CI", "z (CR1)", "p-value (CR1)"],
    (tables.stage3_glm_or || []).filter(r => r.term !== "(Intercept)").map(r => [
      r.label_vi, fmtDec(r.odds_ratio, 4), `[${fmtDec(r.or_ci_low, 4)} ; ${fmtDec(r.or_ci_high, 4)}]`, fmtDec(r.z_cluster, 2), r.p_display,
    ]),
    new Set([1, 3])
  );
  appendDrawerTable(
    rTables,
    "Phân cụm K-Means 4 hình mẫu doanh nghiệp (109.320 công ty)",
    ["Hình mẫu doanh nghiệp", "Số công ty", "Tin gốc", "Tin đã gộp", "Tỷ lệ trùng TB", "% Số công ty", "% Tin trùng"],
    (tables.stage3_archetypes || []).map(r => [
      r.archetype, fmtInt(r.n_companies), fmtInt(r.total_raw_jobs), fmtInt(r.total_dups_removed),
      fmtPct(r.mean_dup_rate, 2), fmtPct(r.share_companies, 2), fmtPct(r.share_dups_removed, 2),
    ]),
    new Set([1, 2, 3, 4, 5, 6])
  );
  appendDrawerTable(
    rTables,
    "Hệ số Gini & Kiểm định thăm dò (Cluster Bootstrap / Chi2 / Wilcoxon)",
    ["Phép kiểm định", "Thống kê", "p-value / lấy mẫu lại", "Hiệu ứng"],
    (tables.hypothesis_tests || []).map(r => [r.comparison, r.statistic_label, r.p_display, r.effect_size])
  );
  $("rDataTables").replaceChildren(rTables);
}

/* ------------------ TAB 2A: AUTOMATED CLUSTER EXPLORER ------------------ */
async function loadClusters() {
  const req = ++clusterQueueReq;
  const params = new URLSearchParams(new FormData($("clusterFilters")));
  const rows = await api("/api/auto-clusters?" + params);
  if (req !== clusterQueueReq) return;

  $("clusterQueueTitle").textContent = "Cụm hợp nhất · " + fmtInt(rows.length);
  const guardedCnt = rows.filter(r => r.chain_guarded).length;
  const itCnt = rows.filter(r => r.has_it).length;
  $("clusterQueueSummary").replaceChildren(
    el("span", `IT: ${fmtInt(itCnt)}`, "pill pill-primary"),
    el("span", `Có tỉa cạnh: ${fmtInt(guardedCnt)}`, "pill pill-warn")
  );
  $("clusterQueue").replaceChildren();
  if (!rows.length) {
    $("clusterQueue").append(el("p", "Không có cụm nào khớp bộ lọc.", "muted"));
    return;
  }

  for (const row of rows) {
    const btn = el("button", null, "entry");
    btn.type = "button";
    btn.dataset.id = row.cluster_id;
    btn.setAttribute("aria-current", String(row.cluster_id === currentClusterId));
    const top = el("div", null, "entry-top");
    top.append(
      el("strong", row.company_key || "(không rõ)"),
      el("span", `${fmtInt(row.cluster_size)} tin`, row.chain_guarded ? "pill pill-warn" : "pill pill-primary")
    );
    btn.append(
      top,
      el("span", row.canonical_title || "(Không tiêu đề)", "titles"),
      el("small", [labels[row.cluster_type] || row.cluster_type, row.year || "", row.has_it ? "IT phần mềm" : ""].filter(Boolean).join(" · "))
    );
    btn.onclick = () => openCluster(row.cluster_id).catch(report);
    $("clusterQueue").append(btn);
  }
}

async function openCluster(clusterId) {
  const req = ++clusterDetailReq;
  const data = await api("/api/auto-clusters/" + encodeURIComponent(clusterId));
  if (req !== clusterDetailReq) return;
  currentClusterId = clusterId;
  for (const node of $("clusterQueue").children) {
    node.setAttribute("aria-current", String(node.dataset.id === clusterId));
  }

  const pane = $("clusterDetail");
  pane.replaceChildren();

  const header = el("div", null, "detail-header");
  const tblock = el("div");
  tblock.append(
    el("h2", `Cụm ${data.cluster_id} · ${data.company_key} (${data.year || "—"})`),
    el("span", `${labels[data.cluster_type] || data.cluster_type} · ${data.job_industry}`, "pill pill-primary")
  );
  const tagRow = el("div", null, "quick-links");
  if (data.chain_guarded) tagRow.append(el("span", "Cụm có áp dụng tỉa cạnh (mật độ < 0,50; loại cạnh < 0,90)", "pill pill-warn"));
  if (data.has_it) tagRow.append(el("span", "Chứa IT phần mềm", "pill pill-ok"));
  header.append(tblock, tagRow);
  pane.append(header);

  const metaGrid = el("div", null, "cluster-meta-grid");
  for (const [lbl, val] of [
    ["Kích thước cụm", `${fmtInt(data.cluster_size)} tin`],
    ["Tin tự động gộp", `${fmtInt(data.n_removed)} tin (Exact ${fmtInt(data.n_exact_collapsed)} · Gần ${fmtInt(data.n_near_collapsed)})`],
    ["Mật độ cạnh đồ thị", fmtDec(data.edge_density, 4)],
    ["Jaccard TB", fmtDec(data.mean_jaccard, 4)],
  ]) {
    const box = el("div", null, "metric-box");
    box.append(el("span", lbl), el("strong", val));
    metaGrid.append(box);
  }
  pane.append(metaGrid);

  const members = data.members || [];
  const canonical = members.find(m => m.is_canonical) || members[0];
  if (canonical) {
    const cbox = el("div", null, "canonical-card");
    const cHead = el("div", null, "fig-top");
    cHead.append(
      el("strong", `ĐẠI DIỆN TỰ ĐỘNG GIỮ LẠI · #${canonical.id} · ${canonical.job_title || ""}`),
      el("span", `Đầy đủ ${canonical.filled_fields}/6 trường · Điểm ${fmtDec(data.completeness_score, 2)}`, "pill pill-ok")
    );
    const kv = el("div", null, "kv-strip");
    kv.append(
      el("span", `Địa điểm: ${canonical.location || "—"}`),
      el("span", `Kinh nghiệm: ${canonical.experience_level || "—"}`),
      el("span", `Lương: ${canonical.salary || "—"}`),
      el("span", `Mô tả: ${fmtInt(canonical.desc_len)} ký tự`)
    );
    cbox.append(cHead, kv);
    if (canonical.job_description) {
      cbox.append(el("div", canonical.job_description, "text-preview"));
    }
    pane.append(cbox);
  }

  const collapsed = members.filter(m => !m.is_canonical);
  pane.append(el("h3", `Các tin trùng đã gộp tự động (${fmtInt(collapsed.length)} tin hiển thị${data.truncated_count > 0 ? `, còn ${fmtInt(data.truncated_count)} tin nữa` : ""})`));
  const mlist = el("div", null, "member-list");
  for (const m of collapsed) {
    const det = el("details", null, "member-card");
    const sum = el("summary");
    sum.append(
      el("span", `#${m.id} · ${m.job_title || "—"}`),
      el("span", `Đầy đủ ${m.filled_fields}/6 trường · ${m.location || "—"} · ${m.experience_level || "—"}`, "pill")
    );
    const body = el("div", null, "member-body");
    body.append(
      el("div", `Ngành: ${m.job_industry || "—"} | Lương: ${m.salary || "—"} | Exact Rep: #${m.exact_canonical_id || "—"} | Mô tả: ${fmtInt(m.desc_len)} ký tự`, "muted")
    );
    if (m.job_description) body.append(el("div", m.job_description, "text-preview"));
    det.append(sum, body);
    mlist.append(det);
  }
  pane.append(mlist);
}

/* ------------------ TAB 4: COMPANY ANALYTICS ------------------ */
async function loadCompanies() {
  const params = new URLSearchParams(new FormData($("companyFilters")));
  const rows = await api("/api/companies?" + params);
  $("companyList").replaceChildren();
  if (!rows.length) {
    $("companyList").append(el("p", "Không tìm thấy doanh nghiệp phù hợp.", "muted"));
    return;
  }
  for (const r of rows) {
    const card = el("div", null, "company-row");
    const head = el("div", null, "company-head");
    head.append(
      el("strong", r.bootstrap_company),
      el("span", `${fmtInt(r.n_raw)} → ${fmtInt(r.n_auto_final)} tin (gộp ${fmtInt(r.n_removed)}, ${fmtPct(r.total_dup_rate, 1)})`,
        Number(r.total_dup_rate) >= 0.4 ? "pill pill-warn" : "pill pill-primary")
    );
    const sub = el("div", `Ngành chính: ${r.top_industry} · Hoạt động ${fmtInt(r.n_years_active)} năm${r.is_agency ? " · Đơn vị tuyển hộ (Agency)" : ""}`, "muted");
    const track = el("div", null, "bar-track");
    const fill = el("div", null, Number(r.total_dup_rate) >= 0.4 ? "bar-fill warn" : "bar-fill");
    fill.style.width = `${Math.max(2, Math.min(100, Number(r.total_dup_rate) * 100))}%`;
    track.append(fill);
    card.append(head, sub, track);
    $("companyList").append(card);
  }
}

/* Duyệt ngoại lệ giữa hai tin tuyển dụng. */
async function refreshOverview() {
  try {
    const data = await api("/api/overview");
    renderOverview(data);
    renderVisualGalleries(data);
  } catch (error) {
    report(error);
  }
}

async function loadQueue() {
  const request = ++queueRequest;
  const params = new URLSearchParams(new FormData($("filters")));
  const rows = await api("/api/pairs?" + params);
  if (request !== queueRequest) return;
  $("queueTitle").textContent = "Cặp giáp ranh · " + fmtInt(rows.length);
  const highCount = rows.filter(r => r.algorithm === "high").length;
  const reviewCount = rows.filter(r => r.algorithm === "review_needed").length;
  $("queueSummary").replaceChildren(
    el("span", `Cao: ${fmtInt(highCount)}`, "pill pill-primary"),
    el("span", `Xem lại: ${fmtInt(reviewCount)}`, "pill pill-warn")
  );
  $("queue").replaceChildren();
  if (!rows.length) $("queue").append(el("p", "Không có cặp phù hợp.", "muted"));
  for (const row of rows) {
    const button = el("button", null, "entry");
    button.type = "button";
    button.dataset.id = row.pair_id;
    button.setAttribute("aria-current", String(row.pair_id === current?.pair_id));
    const top = el("div", null, "entry-top");
    top.append(
      el("strong", row.company || "(Không rõ)"),
      el("span", scoreFmt.format(row.jaccard), row.algorithm === "high" ? "pill pill-primary" : "pill pill-warn")
    );
    button.append(
      top,
      el("span", row.titles.join(" ↔ "), "titles"),
      el("small", [labels[row.review] || row.review, row.cross ? "Chéo ngành" : ""].filter(Boolean).join(" · "))
    );
    button.addEventListener("click", () => openPair(row.pair_id).catch(report));
    $("queue").append(button);
  }
}

function diffRequirements(container, value, other) {
  const tokens = text => (text || "").match(/[\p{L}\p{N}+#]+|[^\p{L}\p{N}+#]+/gu) || [];
  const otherWords = new Set(tokens(other).map(t => t.toLocaleLowerCase("vi")));
  const normalize = s => s.trim().replace(/\s+/g, " ").toLocaleLowerCase("vi");
  const phrases = s => (s || "").split(/(?<=[.!?;\n])/);
  const otherPhrases = new Set(phrases(other).map(normalize));
  for (const phrase of phrases(value || "—")) {
    if (normalize(phrase) && otherPhrases.has(normalize(phrase))) {
      container.append(el("span", phrase, "match"));
    } else {
      for (const token of tokens(phrase)) {
        container.append(
          /[\p{L}\p{N}]/u.test(token) && !otherWords.has(token.toLocaleLowerCase("vi"))
            ? el("mark", token)
            : document.createTextNode(token)
        );
      }
    }
  }
}

async function openPair(id, keepMessage = false) {
  if (!keepMessage) notify("");
  const request = ++detailRequest;
  const pair = await api(pairUrl(id));
  if (request !== detailRequest) return;
  current = pair;
  for (const entry of $("queue").children) {
    entry.setAttribute("aria-current", String(entry.dataset.id === id));
  }

  const { jobs, flags, conflicts, decision } = pair;
  const flagSet = new Set(flags);
  const panel = $("detail");
  panel.replaceChildren();

  const header = el("div", null, "detail-header");
  const titleBlock = el("div");
  titleBlock.append(
    el("h2", `Cặp #${jobs[0].id} ↔ #${jobs[1].id} · ${jobs[0].company_name || jobs[1].company_name || ""}`),
    el("span", `${labels[pair.algorithm] || pair.algorithm} · ${labels[decision?.status || "pending"]}`,
      pair.algorithm === "high" ? "pill pill-primary" : "pill pill-warn")
  );
  const copyBtn = el("button", "Sao chép link", "chip-btn");
  copyBtn.type = "button";
  copyBtn.onclick = async () => {
    const shareUrl = `${location.origin}/?pair=${encodeURIComponent(id)}`;
    try {
      await navigator.clipboard.writeText(shareUrl);
      notify("Đã sao chép đường dẫn cặp tin.");
    } catch {
      notify(shareUrl);
    }
  };
  header.append(titleBlock, copyBtn);
  panel.append(header);

  const simPct = Math.max(0, Math.min(100, Number(pair.jaccard) * 100));
  const meter = el("div", null, "sim-meter");
  const mHead = el("div", null, "sim-meter-head");
  mHead.append(el("span", "Độ tương đồng văn bản (Jaccard)"), el("strong", `${fmtDec(simPct, 1)}% (ngưỡng 80%)`));
  const track = el("div", null, "sim-track");
  const fill = el("div", null, "sim-fill");
  fill.style.width = `${simPct}%`;
  track.append(fill);
  meter.append(mHead, track);
  panel.append(meter);

  const chipRow = el("div", null, "rule-pills");
  for (const [key, shortLabel] of RULE_CHIPS) {
    const hit = flagSet.has(key);
    chipRow.append(el("span", `${hit ? "⚠" : "✓"} ${shortLabel}`, "rule-chip " + (hit ? "triggered" : "passed")));
  }
  panel.append(chipRow);

  const alerts = el("div", null, "flags");
  for (const flag of flags) {
    if (!RULE_CHIPS.some(([k]) => k === flag)) alerts.append(el("span", labels[flag] || flag, "flag"));
  }
  for (const merge of conflicts) {
    alerts.append(el("span", `Chặn HTTP 409: #${merge.removed_id} đã gộp vào #${merge.canonical_id}`, "flag conflict"));
  }
  if (alerts.childElementCount) panel.append(alerts);

  const grid = el("div", null, "compare");
  const fields = [
    ["job_title", "Chức danh"],
    ["location", "Địa điểm"],
    ["experience_level", "Kinh nghiệm"],
    ["job_industry", "Ngành nghề"],
    ["salary", "Mức lương"],
    ["job_description", "Mô tả công việc"],
    ["requirements", "Yêu cầu ứng viên"],
  ];
  for (const [key, label] of fields) {
    for (let i = 0; i < 2; i++) {
      const job = jobs[i], other = jobs[1 - i];
      const cell = el("div", null, "cell");
      const value = String(job[key] ?? "").trim();
      cell.append(el("b", `${label} · #${job.id}`));
      const content = el("div");
      if (["job_title", "location", "experience_level", "job_industry"].includes(key) &&
          (value !== String(other[key] ?? "").trim() || (key === "experience_level" && job.unresolved !== other.unresolved))) {
        cell.classList.add("changed");
      }
      if (["job_description", "requirements"].includes(key)) {
        content.className = "long";
        content.tabIndex = 0;
      }
      if (key === "requirements") {
        diffRequirements(content, value, other[key]);
      } else {
        content.textContent = (value || "—") + (key === "experience_level" && job.unresolved ? " (unresolved)" : "");
      }
      cell.append(content);
      grid.append(cell);
    }
  }
  panel.append(grid);

  const form = el("form", null, "editor");
  const reviewer = el("input"), reason = el("textarea"), canonical = el("select");
  reviewer.required = reason.required = true;
  reviewer.maxLength = 100;
  reviewer.placeholder = "Nhân viên rà soát dữ liệu";
  reason.maxLength = 500;
  reason.rows = 2;
  reason.placeholder = "Ghi chú ngắn lý do...";
  reviewer.value = researchSession?.user?.username || "";
  reviewer.readOnly = true;
  reason.value = decision?.reason || "";
  for (const job of jobs) {
    const option = el("option", `#${job.id} · ${job.job_title}`);
    option.value = job.id;
    canonical.append(option);
  }
  if (decision?.canonical_id) canonical.value = decision.canonical_id;

  const revLabel = el("label", "Người rà soát");
  revLabel.append(reviewer);
  const canLabel = el("label", "Tin giữ lại nếu gộp");
  canLabel.append(canonical);
  const reasonLabel = el("label", "Lý do", "full-row");
  reasonLabel.append(reason);
  const chipWrap = el("div", null, "reason-chips full-row");
  for (const text of QUICK_REASONS) {
    const chip = el("button", text, "chip-btn");
    chip.type = "button";
    chip.onclick = () => { reason.value = text; reason.focus(); };
    chipWrap.append(chip);
  }
  form.append(revLabel, canLabel, reasonLabel, chipWrap);

  const actions = el("div", null, "actions full-row");
  for (const [status, name] of [["merged", "Gộp tin"], ["kept_separate", "Giữ riêng"], ["uncertain", "Chưa đủ thông tin"]]) {
    const button = el("button", name, status === "merged" ? "primary" : "");
    button.type = "submit";
    button.value = status;
    button.disabled = !['reviewer', 'admin'].includes(researchSession?.user?.role) || (status === "merged" && conflicts.length > 0);
    actions.append(button);
  }
  form.append(actions);

  form.addEventListener("submit", async event => {
    event.preventDefault();
    const status = event.submitter.value;
    const buttons = [...actions.querySelectorAll("button")];
    const disabled = buttons.map(b => b.disabled);
    buttons.forEach(b => { b.disabled = true; });
    try {
      await api(pairUrl(id) + "/decision", {
        method: "PUT",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({
          status,
          reviewer: reviewer.value,
          reason: reason.value,
          canonical_id: status === "merged" ? Number(canonical.value) : null,
        }),
      });
      sessionStorage.setItem("reviewer", reviewer.value);
      notify("Đã lưu quyết định vào MongoDB.");
      if (current?.pair_id === id) await openPair(id, true);
      await Promise.all([loadQueue(), refreshOverview()]);
    } catch (error) {
      report(error);
    } finally {
      buttons.forEach((b, i) => { b.disabled = disabled[i]; });
    }
  });
  panel.append(form);
}

async function openDemoPair(pairId) {
  switchTab("clusters");
  switchClusterMode("borderline");
  await openPair(pairId);
}

function showStats(data) {
  const region = $("stats");
  region.replaceChildren();
  if (!data?.version) {
    region.append(el("span", "Chưa xuất bản. Bấm nút bên trên để tạo biểu đồ R.", "pill"));
    return;
  }

  const grid = el("div", null, "kpi-grid");
  for (const [label, val, sub] of [
    ["Tin gốc", fmtInt(data.before), "jobs_raw / jobs_clean"],
    ["Sau Exact Hash", fmtInt(data.exact), "Nền Exact Hash (tách riêng đồ thị 478.693)"],
    ["Đã gộp ngoại lệ", fmtInt(data.merged), "Quyết định merged"],
    ["Sau xuất bản", fmtInt(data.after), "Số tin sau xuất bản đối chứng"],
  ]) {
    const box = el("div", null, "kpi-card");
    box.append(el("div", label, "kpi-label"), el("div", val, "kpi-value"), el("div", sub, "kpi-sub"));
    grid.append(box);
  }
  region.append(grid);

  const prefix = "/api/exports/" + data.version + "/";
  const meta = el("div", null, "pub-meta");
  const link = el("a", "Tải CSV trước/sau", "download-link");
  link.href = prefix + "before_after.csv";
  link.download = "before_after.csv";
  const ts = data.published_at ? new Date(data.published_at).toLocaleString("vi-VN") : "—";
  meta.append(link, el("span", `Phiên bản ${data.version.slice(0, 8)} · ${ts}`, "muted"));
  region.append(meta);

  const figWrap = el("div", null, "pub-chart");
  const chartTitle = "Biểu đồ trước gộp, sau Exact Hash và sau duyệt ngoại lệ (R)";
  const img = el("img");
  img.src = prefix + "demo_before_after.png";
  img.alt = chartTitle;
  img.onclick = () => openLightbox(img.src, chartTitle);
  figWrap.append(img);
  region.append(figWrap);
}

/* ------------------ EVENT BINDINGS ------------------ */
$("overviewTab").onclick = () => switchTab("overview");
$("clustersTab").onclick = () => switchTab("clusters");
$("benchmarkTab").onclick = () => switchTab("benchmark");
$("statsTab").onclick = () => switchTab("stats");

$("modeClustersBtn").onclick = () => switchClusterMode("explore");
$("modeBorderlineBtn").onclick = () => switchClusterMode("borderline");

$("goGuardedClustersBtn").onclick = () => {
  $("clusterFilters").reset();
  $("clusterFilters").querySelector("input[name='chain_guarded']").checked = true;
  switchTab("clusters");
  switchClusterMode("explore");
  loadClusters().catch(report);
};

$("goItClustersBtn").onclick = () => {
  $("clusterFilters").reset();
  $("clusterFilters").querySelector("input[name='has_it']").checked = true;
  switchTab("clusters");
  switchClusterMode("explore");
  loadClusters().catch(report);
};

$("goBorderlineBtn").onclick = () => {
  switchTab("clusters");
  switchClusterMode("borderline");
};

$("goStatsBtn").onclick = () => switchTab("stats");

$("resetClusterFilterBtn").onclick = () => {
  $("clusterFilters").reset();
  loadClusters().catch(report);
};

$("clusterFilters").onsubmit = event => { event.preventDefault(); loadClusters().catch(report); };
for (const control of $("clusterFilters").querySelectorAll("select, input[type='checkbox']")) {
  control.addEventListener("change", () => loadClusters().catch(report));
}

$("companyFilters").onsubmit = event => { event.preventDefault(); loadCompanies().catch(report); };
for (const control of $("companyFilters").querySelectorAll("select, input[type='checkbox']")) {
  control.addEventListener("change", () => loadCompanies().catch(report));
}

$("demoCase1Btn").onclick = () => openDemoPair("tinix-m1-606878:3879:3899").catch(report);
$("demoCase2Btn").onclick = () => openDemoPair("tinix-m1-606878:8783:8785").catch(report);

$("filters").onsubmit = event => { event.preventDefault(); loadQueue().catch(report); };
for (const control of $("filters").querySelectorAll("select, input[type='checkbox']")) {
  control.addEventListener("change", () => loadQueue().catch(report));
}

$("publish").onclick = async () => {
  $("publish").disabled = true;
  notify("Đang tổng hợp MongoDB và dựng biểu đồ R…");
  try {
    showStats(await api("/api/publish", { method: "POST" }));
    await refreshOverview();
    notify("Đã cập nhật biểu đồ R trực tiếp.");
  } catch (error) {
    report(error);
  } finally {
    $("publish").disabled = false;
  }
};

$("lightboxClose").onclick = () => $("lightbox").close();
$("lightbox").addEventListener("click", event => {
  if (event.target === $("lightbox")) $("lightbox").close();
});

(async () => {
  researchSession = await api('/api/auth/me');
  if (!researchSession.user) {
    location.href = '/';
    return;
  }
  if (!['publisher', 'admin'].includes(researchSession.user.role)) {
    $('publish').hidden = true;
  }
  if (!['reviewer', 'publisher', 'admin'].includes(researchSession.user.role)) {
    $('goBorderlineBtn').hidden = true;
    $('modeBorderlineBtn').hidden = true;
  }
  const [runsList, overview] = await Promise.all([api("/api/runs"), api("/api/overview")]);
  renderOverview(overview);
  renderVisualGalleries(overview);

  for (const run of runsList) {
    const suffix = Number(run.split("-").at(-1));
    const option = el("option", Number.isFinite(suffix) ? numFmt.format(suffix) + " tin" : run);
    option.value = run;
    $("runs").append(option);
  }
  if ([...$("runs").options].some(option => option.value === "tinix-m1-606878")) {
    $("runs").value = "tinix-m1-606878";
  }

  await Promise.all([loadClusters(), loadCompanies(), ...(["reviewer", "publisher", "admin"].includes(researchSession.user.role) ? [loadQueue()] : [])]);
  const selected = new URLSearchParams(location.search).get("pair");
  if (selected && ["reviewer", "publisher", "admin"].includes(researchSession.user.role)) {
    switchTab("clusters");
    switchClusterMode("borderline");
    await openPair(selected);
  }
})().catch(report);
