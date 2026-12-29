/* Tinix User Dashboards: Thị trường việc làm (/#insights) & Tổng quan (/app#overview)
 * Interactive charts and account overview rendered with local DOM/SVG components.
 */
(() => {
  "use strict";

  const STATUS_LABELS = {
    draft: "Bản nháp",
    submitted: "Đã gửi",
    under_review: "Đang rà soát",
    needs_changes: "Cần bổ sung",
    approved: "Đã duyệt",
    published: "Đã công bố",
    duplicate: "Đã xác định trùng",
    rejected: "Từ chối",
    withdrawn: "Đã rút",
    archived: "Ngừng công bố"
  };

  const ACTION_LABELS = {
    create: "Tạo bản nháp",
    edit: "Cập nhật nội dung",
    update: "Cập nhật nội dung",
    analyze: "Kiểm tra tương tự",
    submit: "Gửi kiểm tra",
    withdraw: "Rút tin",
    start_review: "Nhận rà soát",
    request_changes: "Yêu cầu bổ sung",
    approve: "Duyệt nội dung",
    reject: "Từ chối",
    mark_duplicate: "Xác định trùng",
    publish: "Công bố tin",
    archive: "Ngừng công bố"
  };

  const STATUS_ORDER = [
    "draft", "submitted", "under_review", "needs_changes", "approved",
    "published", "duplicate", "rejected", "withdrawn", "archived"
  ];

  const SALARY_SHORT_LABELS = {
    lt10: "Dưới 10 triệu",
    "10_20": "10–20 triệu",
    "20_30": "20–30 triệu",
    gte30: "Từ 30 triệu"
  };

  const EXP_TIER_KEYS = ["lt1", "1_3", "3_5", "gte5"];

  let insightsReqId = 0;
  let overviewReqId = 0;

  function fmtPct(ratio) {
    const val = Number(ratio || 0) * 100;
    return `${val.toFixed(1).replace(".", ",")}%`;
  }

  function makeTableToggle(S, summaryText, columns, rows) {
    const details = S.make("details", "chart-table-toggle");
    details.append(S.make("summary", "", summaryText));
    const wrap = S.make("div", "chart-table-wrap");
    const table = document.createElement("table");
    table.className = "chart-data-table";
    const thead = document.createElement("thead");
    const hr = document.createElement("tr");
    columns.forEach((col) => {
      hr.append(S.make("th", col.num ? "is-num" : "", col.label));
    });
    thead.append(hr);
    const tbody = document.createElement("tbody");
    rows.forEach((row) => {
      const tr = document.createElement("tr");
      columns.forEach((col, i) => {
        tr.append(S.make("td", col.num ? "is-num" : "", row[i]));
      });
      tbody.append(tr);
    });
    table.append(thead, tbody);
    wrap.append(table);
    details.append(wrap);
    return details;
  }

  function makeHBarRow(S, opts) {
    const {
      label, count, maxCount, pctText, fillClass = "", rowClass = "",
      hintText = "", onClick = null, ariaLabel = "", titleAttr = ""
    } = opts;
    const widthPct = maxCount > 0 ? Math.max(0, Math.min(100, (Number(count || 0) / maxCount) * 100)) : 0;
    const tag = typeof onClick === "function" ? "button" : "div";
    const row = S.make(tag, `hbar-row${rowClass ? " " + rowClass : ""}`);
    if (tag === "button") {
      row.type = "button";
      row.addEventListener("click", onClick);
      if (ariaLabel) row.setAttribute("aria-label", ariaLabel);
    }
    if (titleAttr) row.title = titleAttr;

    const top = S.make("div", "hbar-row-top");
    const lbl = S.make("span", "hbar-label", label);
    const val = S.make("span", "hbar-value", S.formatCount(count));
    if (pctText) val.append(S.make("small", "", `(${pctText})`));
    top.append(lbl, val);

    const track = S.make("div", "hbar-track");
    const fill = S.make("div", `hbar-fill${fillClass ? " " + fillClass : ""}`);
    fill.style.width = `${widthPct.toFixed(1)}%`;
    track.append(fill);

    row.append(top, track);
    if (hintText) row.append(S.make("span", "hbar-hint", hintText));
    return row;
  }

  function makeKpiCard(S, opts) {
    const { label, value, sub, iconName, iconTone = "", valueClass = "", onClick = null } = opts;
    const el = S.make(onClick ? "button" : "div", "dash-kpi-card");
    if (onClick) {
      el.type = "button";
      el.addEventListener("click", onClick);
    }
    const top = S.make("div", "dash-kpi-top");
    top.append(S.make("span", "dash-kpi-label", label));
    const ic = S.make("span", `dash-kpi-icon${iconTone ? " " + iconTone : ""}`);
    ic.setAttribute("aria-hidden", "true");
    ic.append(S.svgIcon(iconName, 16));
    top.append(ic);
    el.append(top, S.make("span", `dash-kpi-value${valueClass ? " " + valueClass : ""}`, value));
    if (sub) el.append(S.make("span", "dash-kpi-sub", sub));
    return el;
  }

  function renderInsightsSkeleton(S, host) {
    host.replaceChildren();
    const kpis = S.make("div", "dash-kpi-grid");
    for (let i = 0; i < 3; i += 1) kpis.append(S.make("div", "dash-skel-card"));
    const grid = S.make("div", "insights-market-top");
    grid.append(S.make("div", "dash-skel-panel"), S.make("div", "dash-skel-panel"));
    host.append(kpis, grid);
  }

  function renderOverviewSkeleton(S, host) {
    host.replaceChildren();
    const kpis = S.make("div", "dash-kpi-grid is-four");
    for (let i = 0; i < 4; i += 1) kpis.append(S.make("div", "dash-skel-card"));
    const grid = S.make("div", "overview-grid");
    grid.append(S.make("div", "dash-skel-panel"), S.make("div", "dash-skel-panel"));
    host.append(kpis, grid);
  }

  /* =========================================================
   * Screen A: Thị trường việc làm (/#insights) — Phương án 1
   * ========================================================= */
  async function renderInsights(ctx) {
    const S = ctx.shared;
    const root = ctx.root;
    const initialYear = ctx.year ? String(ctx.year) : "";
    let selectedYear = initialYear;
    let activeRightTab = "year";
    let latestData = null;

    root.replaceChildren();
    const page = S.make("div", "dash-page");
    page.id = "insightsPage";

    // Compact hero banner with inline year switcher & methodology modal trigger
    const hero = S.make("section", "insights-hero");
    const heroTop = S.make("div", "insights-hero-top");
    heroTop.append(S.make("span", "eyebrow", "THỊ TRƯỜNG VIỆC LÀM · 2022–2026"));
    const infoBtn = S.button("", "insights-info-btn", () => {
      const t = latestData?.totals || {};
      const sc = latestData?.scope || {};
      S.openInfoModal("insights", {
        total_jobs: t.jobs,
        industry_groups: t.industry_groups,
        salary_numeric_jobs: t.salary_numeric_jobs,
        created_at: sc.created_at
      });
    });
    infoBtn.append(S.svgIcon("info", 14), S.make("span", "", "Cách tính & phạm vi"));
    heroTop.append(infoBtn);

    const heroMain = S.make("div", "insights-hero-main");
    const heroCopy = S.make("div", "insights-hero-copy");
    heroCopy.append(
      S.make("h1", "", "Thị trường việc làm tham khảo"),
      S.make("p", "", "Xem nhanh ngành nghề nổi bật, mặt bằng lương và mức kinh nghiệm để chọn hướng tìm việc phù hợp.")
    );
    const findBtn = S.button("Tìm việc làm", "button button-primary", () => {
      S.openDiscoverWithFilters(selectedYear ? { year: selectedYear } : {});
    });
    heroMain.append(heroCopy, findBtn);

    const yearBarHost = S.make("div", "insights-hero-years");
    yearBarHost.id = "insightsYearBar";
    yearBarHost.setAttribute("role", "group");
    yearBarHost.setAttribute("aria-label", "Chọn năm dữ liệu");

    hero.append(heroTop, heroMain, yearBarHost);

    const bodyHost = S.make("div", "dash-page");
    bodyHost.id = "insightsBody";

    page.append(hero, bodyHost);
    root.append(page);

    async function load(yearStr) {
      selectedYear = yearStr || "";
      if (typeof ctx.onYearChange === "function") ctx.onYearChange(selectedYear);
      const localReq = ++insightsReqId;
      renderInsightsSkeleton(S, bodyHost);
      const url = selectedYear ? `/api/jobs-insights?year=${encodeURIComponent(selectedYear)}` : "/api/jobs-insights";
      try {
        const data = await ctx.api(url);
        if (localReq !== insightsReqId || !bodyHost.isConnected) return;
        latestData = data;
        drawInsights(data);
      } catch (error) {
        if (localReq !== insightsReqId || !bodyHost.isConnected) return;
        bodyHost.replaceChildren();
        S.showNotice(bodyHost, "error", "Chưa tải được thông tin thị trường", error.message, () => load(selectedYear));
      }
    }

    function drawYearBar(availableYears) {
      yearBarHost.replaceChildren();
      const allBtn = S.button("Tất cả 2022–2026", `dash-year-pill${!selectedYear ? " is-active" : ""}`, () => load(""));
      allBtn.setAttribute("aria-pressed", String(!selectedYear));
      yearBarHost.append(allBtn);
      availableYears.forEach((yr) => {
        const yrStr = String(yr);
        const active = selectedYear === yrStr;
        const b = S.button(yrStr, `dash-year-pill${active ? " is-active" : ""}`, () => load(yrStr));
        b.setAttribute("aria-pressed", String(active));
        yearBarHost.append(b);
      });
    }

    function drawInsights(data) {
      const scope = data.scope || {};
      const totals = data.totals || {};
      const availableYears = Array.isArray(scope.available_years) ? scope.available_years : [];
      drawYearBar(availableYears);

      bodyHost.replaceChildren();
      const totalJobs = Number(totals.jobs || 0);
      const salNum = Number(totals.salary_numeric_jobs || 0);
      const advReady = Boolean(ctx.getAdvancedFiltersAvailable?.());
      const yearPatch = scope.selected_year ? { year: String(scope.selected_year) } : {};
      const scopeLabel = scope.selected_year ? `Năm ${scope.selected_year}` : "2022–2026";

      const ind = data.industry || {};
      const indTop = Array.isArray(ind.top) ? ind.top : [];
      const indOther = ind.other || null;
      const top0 = indTop[0] || null;

      const sal = data.salary || {};
      const salBands = Array.isArray(sal.bands) ? sal.bands : [];
      const salCov = Array.isArray(sal.coverage) ? sal.coverage : [];
      const peakBand = salBands.reduce((best, cur) => (Number(cur.count || 0) > Number(best?.count || -1) ? cur : best), null);

      // 1. 3 Job-Seeker Highlight Cards
      const kpis = S.make("div", "dash-kpi-grid");
      kpis.append(
        makeKpiCard(S, {
          label: scope.selected_year ? `Việc làm năm ${scope.selected_year}` : "Việc làm tham khảo",
          value: S.formatCount(totalJobs),
          sub: `Kho ${scopeLabel} · bấm để xem tất cả →`,
          iconName: "layers",
          onClick: () => S.openDiscoverWithFilters(yearPatch)
        }),
        makeKpiCard(S, {
          label: "Ngành nhiều cơ hội nhất",
          value: top0 ? top0.label : "—",
          valueClass: "is-text",
          sub: top0 ? `${S.formatCount(top0.count)} tin · Xem ngay →` : "Chưa có dữ liệu",
          iconName: "building",
          onClick: top0 && top0.filterable && top0.filter_value
            ? () => S.openDiscoverWithFilters({ industry: top0.filter_value, ...yearPatch })
            : null
        }),
        makeKpiCard(S, {
          label: "Mức lương phổ biến nhất",
          value: peakBand ? `${SALARY_SHORT_LABELS[peakBand.key] || peakBand.label}/tháng` : "—",
          valueClass: "is-text",
          sub: peakBand ? `Trên ${S.formatCount(salNum)} tin ghi rõ VND/tháng` : "Chưa có dữ liệu lương số",
          iconName: "wallet",
          iconTone: "is-green",
          onClick: advReady && peakBand && peakBand.filterable
            ? () => S.openDiscoverWithFilters({ salary_band: peakBand.filter_value, ...yearPatch })
            : null
        })
      );
      bodyHost.append(kpis);

      // 2. Row 1: Top 8 Specific Industries (Left) + Salary Distribution Columns (Right)
      const topGrid = S.make("div", "insights-market-top");

      // Industry Card
      const indCard = S.make("section", "dash-card");
      indCard.id = "insightsIndustryCard";
      const indHead = S.make("div", "dash-card-head");
      const indTitleWrap = S.make("div", "dash-card-title-group");
      indTitleWrap.append(
        S.make("h2", "", "Ngành có nhiều việc làm"),
        S.make("p", "dash-card-desc", "8 ngành nghề nổi bật nhất — bấm để mở danh sách việc làm.")
      );
      indHead.append(indTitleWrap, S.make("span", "dash-scope-chip is-neutral", scopeLabel));
      indCard.append(indHead);

      const maxInd = Math.max(1, ...indTop.map((r) => Number(r.count || 0)));
      const indList = S.make("div", "ind-rank-list");
      indTop.forEach((item, idx) => {
        const canFilter = Boolean(item.filterable && item.filter_value);
        const tag = canFilter ? "button" : "div";
        const row = S.make(tag, "ind-rank-row");
        if (tag === "button") {
          row.type = "button";
          row.setAttribute("aria-label", `Xem ${S.formatCount(item.count)} tin ngành ${item.label}`);
          row.addEventListener("click", () => S.openDiscoverWithFilters({ industry: item.filter_value, ...yearPatch }));
        }
        const top = S.make("div", "ind-rank-top");
        const left = S.make("span", "ind-rank-left");
        left.append(S.make("span", "ind-rank-num", String(idx + 1)), S.make("span", "ind-rank-name", item.label));
        const right = S.make("span", "ind-rank-right");
        right.append(S.make("span", "", S.formatCount(item.count)), S.make("small", "", `· ${fmtPct(item.share)}`));
        if (canFilter) {
          const arrow = S.make("span", "ind-rank-arrow");
          arrow.append(S.svgIcon("arrowRight", 13));
          right.append(arrow);
        }
        top.append(left, right);

        const track = S.make("div", "ind-rank-track");
        const fill = S.make("div", "ind-rank-fill");
        fill.style.width = `${Math.max(2, (Number(item.count || 0) / maxInd) * 100).toFixed(1)}%`;
        track.append(fill);

        row.append(top, track);
        indList.append(row);
      });
      indCard.append(indList);

      // Separated remainder group (includes Chưa xác định, Nghề nghiệp khác + remaining groups)
      const tailHost = S.make("div", "");
      if (indOther && Number(indOther.count || 0) > 0) {
        let tailOpen = false;
        const genericLabels = Array.isArray(indOther.generic_labels) ? indOther.generic_labels : [];
        const genericNote = genericLabels.length ? ` (gồm ${genericLabels.join(", ")})` : "";
        const trig = S.make("button", "other-ind-trigger");
        trig.type = "button";
        trig.setAttribute("aria-expanded", "false");
        const trigCopy = S.make("span", "");
        trigCopy.append(
          S.make("strong", "", "Các nhóm khác & chưa phân loại"),
          S.make("small", "", `${S.formatCount(indOther.count)} tin · ${S.formatCount(indOther.group_count)} nhóm${genericNote}`)
        );
        const caret = S.make("span", "", "▾");
        trig.append(trigCopy, caret);
        trig.addEventListener("click", () => {
          tailOpen = !tailOpen;
          trig.setAttribute("aria-expanded", String(tailOpen));
          caret.textContent = tailOpen ? "▴" : "▾";
          if (!tailOpen) {
            tailHost.replaceChildren();
            return;
          }
          const panel = S.make("div", "other-ind-panel");
          panel.append(S.make("h3", "", `Xem trước các nhóm còn lại (${(indOther.preview || []).length} / ${S.formatCount(indOther.group_count)} nhóm)`));
          const ul = S.make("ul", "other-ind-list");
          (indOther.preview || []).forEach((sub) => {
            const li = S.make("li", "other-ind-item");
            const nameEl = S.make("span", "other-ind-item-name", sub.label);
            if (sub.is_generic) nameEl.append(S.make("span", "other-ind-tag", "Chưa phân loại"));
            const meta = S.make("span", "other-ind-item-meta");
            meta.append(S.make("span", "", S.formatCount(sub.count)));
            if (sub.filterable && sub.filter_value) {
              meta.append(S.button("Xem tin", "button button-secondary button-sm", () => {
                S.openDiscoverWithFilters({ industry: sub.filter_value, ...yearPatch });
              }));
            } else {
              meta.append(S.make("span", "hbar-hint", "Ngoài bộ lọc nhanh"));
            }
            li.append(nameEl, meta);
            ul.append(li);
          });
          panel.append(ul, S.make("p", "field-hint", "Nhóm nằm ngoài 39 lựa chọn của bộ lọc nhanh chưa hỗ trợ lọc trực tiếp từ biểu đồ."));
          tailHost.replaceChildren(panel);
        });
        indCard.append(trig, tailHost);
      }

      const indTableRows = indTop.map((r) => [r.label, S.formatCount(r.count), fmtPct(r.share), r.filterable ? "Có" : "Không"]);
      if (indOther && Number(indOther.count || 0) > 0) {
        indTableRows.push([`Các nhóm khác & chưa phân loại (${S.formatCount(indOther.group_count)} nhóm)`, S.formatCount(indOther.count), fmtPct(indOther.share), "Xem mở rộng"]);
      }
      if (Number(ind.missing_count || 0) > 0) {
        indTableRows.push(["Thiếu nhãn ngành", S.formatCount(ind.missing_count), fmtPct(ind.missing_count / (ind.denominator || 1)), "Không"]);
      }
      indCard.append(makeTableToggle(S, "Xem bảng số liệu ngành", [
        { label: "Nhóm ngành" },
        { label: "Số tin", num: true },
        { label: "Tỷ trọng", num: true },
        { label: "Lọc nhanh" }
      ], indTableRows));

      // Salary Distribution Card (Vertical 4-column distribution)
      const salCard = S.make("section", "dash-card");
      salCard.id = "insightsSalaryCard";
      const salHead = S.make("div", "dash-card-head");
      const salTitleWrap = S.make("div", "dash-card-title-group");
      salTitleWrap.append(
        S.make("h2", "", "Mặt bằng lương VND/tháng"),
        S.make("p", "dash-card-desc", `Tính trên ${S.formatCount(sal.eligible_denominator)} tin ghi rõ VND/tháng · một tin có thể khớp nhiều khoảng.`)
      );
      salHead.append(salTitleWrap, S.make("span", "dash-scope-chip is-neutral", scopeLabel));
      salCard.append(salHead);

      const distChart = S.make("div", "sal-dist-chart");
      distChart.setAttribute("role", "group");
      distChart.setAttribute("aria-label", "Biểu đồ phân bố khoảng lương VND/tháng");
      salBands.forEach((b) => {
        const isPeak = Boolean(peakBand && peakBand.key === b.key && Number(b.count || 0) > 0);
        const canFilter = advReady && Boolean(b.filterable);
        const col = S.make(canFilter ? "button" : "div", `sal-dist-col${isPeak ? " is-peak" : ""}`);
        if (canFilter) {
          col.type = "button";
          col.setAttribute("aria-label", `Xem ${S.formatCount(b.count)} tin mức lương ${b.label}`);
          col.addEventListener("click", () => S.openDiscoverWithFilters({ salary_band: b.filter_value, ...yearPatch }));
        }
        const badgeSlot = isPeak ? S.make("span", "sal-peak-pill", "Phổ biến nhất") : S.make("span", "sal-peak-spacer");
        const meta = S.make("span", "sal-dist-meta");
        meta.append(
          S.make("strong", "", S.formatCount(b.count)),
          S.make("small", "", Number(sal.eligible_denominator || 0) > 0 ? fmtPct(b.share_of_eligible) : "—")
        );
        const track = S.make("span", "sal-dist-track");
        const bar = S.make("span", "sal-dist-bar");
        const pctHeight = Number(sal.eligible_denominator || 0) > 0
          ? Math.max(Number(b.count || 0) > 0 ? 6 : 0, Math.min(100, Number(b.share_of_eligible || 0) * 100))
          : 0;
        bar.style.height = `${pctHeight.toFixed(1)}%`;
        track.append(bar);
        col.append(badgeSlot, meta, track, S.make("span", "sal-dist-label", SALARY_SHORT_LABELS[b.key] || b.label));
        distChart.append(col);
      });
      salCard.append(distChart);

      // Quick filter pills for Negotiable & Unknown
      const covByKey = Object.fromEntries(salCov.map((c) => [c.key, c]));
      const quickRow = S.make("div", "sal-quick-row");
      [["negotiable", "Thỏa thuận / thương lượng"], ["unknown", "Chưa rõ mức lương"]].forEach(([key, lbl]) => {
        const entry = covByKey[key];
        if (!entry) return;
        const canFilter = advReady && Boolean(entry.filterable);
        const pill = S.make(canFilter ? "button" : "span", "sal-quick-pill");
        if (canFilter) {
          pill.type = "button";
          pill.addEventListener("click", () => S.openDiscoverWithFilters({ salary_band: entry.filter_value, ...yearPatch }));
        }
        pill.append(S.make("span", "", `${lbl} · ${S.formatCount(entry.count)}`));
        if (canFilter) pill.append(S.svgIcon("arrowRight", 12));
        quickRow.append(pill);
      });
      salCard.append(quickRow);

      // Collapsible 6-group Salary Coverage & Table
      const salToggle = S.make("details", "chart-table-toggle");
      salToggle.append(S.make("summary", "", `Độ bao phủ mức lương (6 nhóm) & bảng số liệu`));
      const salToggleBody = S.make("div", "insights-p2-body");
      salToggleBody.append(S.make("p", "field-hint", `6 nhóm loại trừ nhau cộng đúng ${S.formatCount(sal.total_denominator)} tin. Phần lớn tin nguồn thiếu kỳ trả lương nên không quy đổi sang VND/tháng.`));
      const segBar = S.make("div", "seg-bar");
      segBar.setAttribute("role", "img");
      segBar.setAttribute("aria-label", "Cơ cấu độ bao phủ mức lương trên tổng phạm vi");
      salCov.forEach((c) => {
        if (!Number(c.count || 0)) return;
        const slice = S.make("div", `seg-slice seg-${c.key}`);
        slice.style.width = `${(Number(c.share || 0) * 100).toFixed(3)}%`;
        slice.title = `${c.label}: ${S.formatCount(c.count)} (${fmtPct(c.share)})`;
        segBar.append(slice);
      });
      const legend = S.make("div", "seg-legend");
      salCov.forEach((c) => {
        const canFilter = advReady && Boolean(c.filterable && c.filter_value);
        const item = S.make(canFilter ? "button" : "div", "seg-legend-item");
        if (canFilter) {
          item.type = "button";
          item.addEventListener("click", () => S.openDiscoverWithFilters({ salary_band: c.filter_value, ...yearPatch }));
        }
        const left = S.make("span", "seg-legend-left");
        left.append(S.make("span", `seg-swatch seg-${c.key}`), S.make("span", "seg-legend-label", c.label));
        item.append(left, S.make("span", "seg-legend-count", `${S.formatCount(c.count)} · ${fmtPct(c.share)}`));
        legend.append(item);
      });
      salToggleBody.append(segBar, legend);
      const salTblWrap = S.make("div", "chart-table-wrap");
      const salTbl = document.createElement("table");
      salTbl.className = "chart-data-table";
      const sTh = document.createElement("thead");
      const sHr = document.createElement("tr");
      [{ label: "Nhóm" }, { label: "Số tin", num: true }, { label: "Tỷ lệ", num: true }, { label: "Loại" }].forEach((c) => sHr.append(S.make("th", c.num ? "is-num" : "", c.label)));
      sTh.append(sHr);
      const sTb = document.createElement("tbody");
      [
        ...salBands.map((b) => [b.label, S.formatCount(b.count), fmtPct(b.share_of_eligible), "Giao nhau"]),
        ...salCov.map((c) => [c.label, S.formatCount(c.count), fmtPct(c.share), "Bao phủ"])
      ].forEach((r) => {
        const tr = document.createElement("tr");
        r.forEach((val, i) => tr.append(S.make("td", i === 1 || i === 2 ? "is-num" : "", val)));
        sTb.append(tr);
      });
      salTbl.append(sTh, sTb);
      salTblWrap.append(salTbl);
      salToggleBody.append(salTblWrap);
      salToggle.append(salToggleBody);
      salCard.append(salToggle);

      topGrid.append(indCard, salCard);
      bodyHost.append(topGrid);

      // 3. Row 2: Experience 2x2 Tiers (Left) + Tabbed Year/Education Card (Right)
      const midGrid = S.make("div", "insights-market-mid");

      // Experience Card
      const exp = data.experience || {};
      const expBands = Array.isArray(exp.bands) ? exp.bands : [];
      const expUnknown = exp.unknown || null;
      const expDenom = Number(exp.eligible_denominator || 0) || 1;
      const expCard = S.make("section", "dash-card");
      expCard.id = "insightsExperienceCard";
      const expHead = S.make("div", "dash-card-head");
      const expTitleWrap = S.make("div", "dash-card-title-group");
      expTitleWrap.append(
        S.make("h2", "", "Việc làm theo số năm kinh nghiệm"),
        S.make("p", "dash-card-desc", `${S.formatCount(exp.eligible_denominator)} tin đọc được số năm · khoảng rộng có thể khớp nhiều nhóm.`)
      );
      expHead.append(expTitleWrap, S.make("span", "dash-scope-chip is-neutral", scopeLabel));
      expCard.append(expHead);

      const tierGrid = S.make("div", "exp-tier-grid");
      expBands.filter((b) => EXP_TIER_KEYS.includes(b.key)).forEach((b) => {
        const canFilter = advReady && Boolean(b.filterable);
        const tile = S.make(canFilter ? "button" : "div", "exp-tier-card");
        if (canFilter) {
          tile.type = "button";
          tile.setAttribute("aria-label", `Xem ${S.formatCount(b.count)} tin nhóm ${b.label}`);
          tile.addEventListener("click", () => S.openDiscoverWithFilters({ experience_band: b.filter_value, ...yearPatch }));
        }
        const top = S.make("div", "exp-tier-top");
        top.append(S.make("span", "exp-tier-label", b.label));
        if (canFilter) top.append(S.svgIcon("arrowRight", 14));
        const val = S.make("div", "exp-tier-val", S.formatCount(b.count));
        if (Number(exp.eligible_denominator || 0) > 0) val.append(S.make("small", "", fmtPct(b.share_of_eligible)));
        const track = S.make("div", "hbar-track");
        const fill = S.make("div", "hbar-fill is-exp");
        fill.style.width = `${Math.max(0, Math.min(100, Number(b.share_of_eligible || 0) * 100)).toFixed(1)}%`;
        track.append(fill);
        tile.append(top, val, track);
        tierGrid.append(tile);
      });
      expCard.append(tierGrid);

      const expMetaRow = S.make("div", "exp-unknown-row");
      if (expUnknown) {
        const canFilter = advReady && Boolean(expUnknown.filterable);
        const uPill = S.make(canFilter ? "button" : "span", "sal-quick-pill");
        if (canFilter) {
          uPill.type = "button";
          uPill.addEventListener("click", () => S.openDiscoverWithFilters({ experience_band: expUnknown.filter_value, ...yearPatch }));
        }
        uPill.append(S.make("span", "", `Chưa rõ (gồm nhãn “Không”) · ${S.formatCount(expUnknown.count)} (${fmtPct(expUnknown.share_of_total)})`));
        if (canFilter) uPill.append(S.svgIcon("arrowRight", 12));
        expMetaRow.append(uPill);
      }
      const noExp = expBands.find((b) => b.key === "no_experience");
      if (noExp) {
        expMetaRow.append(S.make("span", "field-hint", `Ghi rõ “không yêu cầu kinh nghiệm”: ${S.formatCount(noExp.count)} tin`));
      }
      expCard.append(expMetaRow);

      expCard.append(makeTableToggle(S, "Xem bảng số liệu kinh nghiệm", [
        { label: "Nhóm kinh nghiệm" },
        { label: "Số tin", num: true },
        { label: "Tỷ lệ", num: true }
      ], [
        ...expBands.map((b) => [b.label, S.formatCount(b.count), `${fmtPct(b.share_of_eligible)} nhóm đọc được`]),
        ...(expUnknown ? [[expUnknown.label, S.formatCount(expUnknown.count), `${fmtPct(expUnknown.share_of_total)} tổng tin`]] : [])
      ]));

      // Right Card: Tabbed Year (2022–2026) | Education
      const rightCard = S.make("section", "dash-card");
      rightCard.id = "insightsYearEduCard";
      const rightHead = S.make("div", "dash-card-head");
      const rightTitle = S.make("div", "dash-card-title-group");
      const rightHeading = S.make("h2", "", "");
      const rightDesc = S.make("p", "dash-card-desc", "");
      rightTitle.append(rightHeading, rightDesc);

      const tabBar = S.make("div", "card-tab-bar");
      tabBar.setAttribute("role", "tablist");
      tabBar.setAttribute("aria-label", "Chuyển xem theo năm hoặc học vấn");
      const tabYear = S.button("Theo năm", "card-tab-btn", () => switchRightTab("year"));
      tabYear.setAttribute("role", "tab");
      const tabEdu = S.button("Học vấn", "card-tab-btn", () => switchRightTab("education"));
      tabEdu.setAttribute("role", "tab");
      tabBar.append(tabYear, tabEdu);
      rightHead.append(rightTitle, tabBar);

      const tabPanel = S.make("div", "dash-col");
      rightCard.append(rightHead, tabPanel);

      function switchRightTab(tab) {
        activeRightTab = tab;
        tabYear.classList.toggle("is-active", tab === "year");
        tabYear.setAttribute("aria-selected", String(tab === "year"));
        tabEdu.classList.toggle("is-active", tab === "education");
        tabEdu.setAttribute("aria-selected", String(tab === "education"));
        tabPanel.replaceChildren();

        if (tab === "year") {
          const yrData = data.year || {};
          const yrItems = Array.isArray(yrData.items) ? yrData.items : [];
          rightHeading.textContent = "Tin theo năm (2022–2026)";
          rightDesc.textContent = "Toàn bộ các năm trong kho · năm 2026 là dữ liệu một phần năm.";
          tabPanel.id = "insightsYearCard";

          const maxYr = Math.max(1, ...yrItems.map((it) => Number(it.count || 0)));
          const vChart = S.make("div", "vbar-chart");
          vChart.setAttribute("role", "group");
          vChart.setAttribute("aria-label", "Biểu đồ cột số tin theo năm");
          yrItems.forEach((it) => {
            const isCurrent = scope.selected_year === it.year;
            const col = S.make("button", `vbar-col${isCurrent ? " is-active" : ""}`);
            col.type = "button";
            col.setAttribute("aria-pressed", String(isCurrent));
            col.setAttribute("aria-label", `Lọc theo năm ${it.year}: ${S.formatCount(it.count)} tin`);
            col.addEventListener("click", () => load(isCurrent ? "" : String(it.year)));
            const track = S.make("div", "vbar-track");
            const bar = S.make("div", "vbar-bar");
            bar.style.height = `${Math.max(4, Math.round((Number(it.count || 0) / maxYr) * 100))}%`;
            track.append(bar);
            col.append(S.make("span", "vbar-count", S.formatCount(it.count)), track, S.make("span", "vbar-year", String(it.year)));
            vChart.append(col);
          });
          tabPanel.append(vChart);

          const yrFoot = S.make("div", "vbar-footer");
          yrFoot.append(S.make("span", "field-hint", `Tổng cộng: ${S.formatCount(yrData.denominator)} tin nguồn`));
          yrFoot.append(S.button(
            scope.selected_year ? `Xem tin năm ${scope.selected_year}` : "Xem tất cả tin",
            "button button-secondary button-sm",
            () => S.openDiscoverWithFilters(yearPatch)
          ));
          tabPanel.append(yrFoot);
          tabPanel.append(makeTableToggle(S, "Xem bảng số liệu theo năm", [
            { label: "Năm" },
            { label: "Số tin", num: true },
            { label: "Tỷ trọng", num: true }
          ], yrItems.map((it) => [String(it.year), S.formatCount(it.count), fmtPct(it.share)])));
        } else {
          const edu = data.education || {};
          const eduItems = Array.isArray(edu.items) ? edu.items : [];
          const eduDenom = Number(edu.denominator || 0) || 1;
          rightHeading.textContent = "Học vấn trong tin";
          rightDesc.textContent = "Giữ riêng Cử nhân, Kỹ sư, Đại học; nhãn “Không” chưa chứng minh không yêu cầu bằng cấp.";
          tabPanel.id = "insightsEducationCard";

          const eduList = S.make("div", "insights-edu-list");
          eduItems.forEach((item) => {
            const canFilter = advReady && Boolean(item.filterable);
            eduList.append(makeHBarRow(S, {
              label: item.label,
              count: item.count,
              maxCount: eduDenom,
              pctText: fmtPct(item.share),
              fillClass: item.key === "không" ? "is-unknown" : "is-edu",
              onClick: canFilter ? () => S.openDiscoverWithFilters({ education: item.filter_value, ...yearPatch }) : null
            }));
          });
          tabPanel.append(eduList);
          tabPanel.append(makeTableToggle(S, "Xem bảng số liệu học vấn", [
            { label: "Nhãn học vấn" },
            { label: "Số tin", num: true },
            { label: "Tỷ trọng", num: true }
          ], [
            ...eduItems.map((e) => [e.label, S.formatCount(e.count), fmtPct(e.share)]),
            ...(Number(edu.missing_count || 0) > 0 ? [["Thiếu nhãn học vấn", S.formatCount(edu.missing_count), fmtPct(edu.missing_count / eduDenom)]] : [])
          ]));
        }
      }

      switchRightTab(activeRightTab);
      midGrid.append(expCard, rightCard);
      bodyHost.append(midGrid);
    }

    await load(initialYear);
  }

  /* =========================================================
   * Screen B: Tổng quan của tôi (/app#overview)
   * ========================================================= */
  async function renderOverview(ctx) {
    const S = ctx.shared;
    const root = ctx.root;
    const localReq = ++overviewReqId;
    root.replaceChildren();

    const page = S.make("div", "dash-page");
    page.id = "overviewPage";

    const displayName = ctx.user?.display_name || ctx.user?.username || "bạn";
    const head = S.make("section", "dash-head");
    const copy = S.make("div", "dash-head-copy");
    copy.append(
      S.make("p", "eyebrow", "TỔNG QUAN CỦA TÔI"),
      S.make("h1", "", `Xin chào, ${displayName}`),
      S.make("p", "page-description", "Theo dõi các tin bạn đã lưu, tiến trình duyệt tin đã gửi và những việc cần xử lý tiếp.")
    );
    const actions = S.make("div", "dash-head-actions");
    actions.append(
      S.button("Khám phá việc làm", "button button-secondary", () => S.setRoute("discover")),
      S.button("+ Soạn tin mới", "button button-primary", () => window.TinixWorkflow.openEditor(null))
    );
    head.append(copy, actions);

    const bodyHost = S.make("div", "dash-page");
    bodyHost.id = "overviewBody";
    page.append(head, bodyHost);
    root.append(page);

    renderOverviewSkeleton(S, bodyHost);

    let data;
    try {
      data = await ctx.api("/api/me/overview");
    } catch (error) {
      if (localReq !== overviewReqId || !bodyHost.isConnected) return;
      if (error.status === 401) {
        S.showNotice(bodyHost, "error", "Phiên đăng nhập đã hết hạn", "Vui lòng đăng nhập lại để xem tổng quan của bạn.", () => S.openLogin(), "Đăng nhập");
      } else {
        S.showNotice(bodyHost, "error", "Chưa tải được tổng quan", error.message, () => renderOverview(ctx));
      }
      return;
    }
    if (localReq !== overviewReqId || !bodyHost.isConnected) return;
    bodyHost.replaceChildren();

    const kpis = data.kpis || {};
    const savedTotal = Number(kpis.saved_total || 0);
    const subTotal = Number(kpis.submissions_total || 0);

    // Friendly onboarding state when account has no saved jobs and no submissions yet
    if (savedTotal === 0 && subTotal === 0) {
      const ob = S.make("div", "onboarding-grid");
      const c1 = S.make("section", "onboarding-card");
      c1.append(
        S.make("span", "dash-kpi-icon", S.svgIcon("search", 18)),
        S.make("h2", "", "1. Tìm và lưu việc làm"),
        S.make("p", "", "Tra cứu tin đã công bố và kho tin tham khảo theo ngành nghề, tỉnh/thành, khoảng lương hoặc kinh nghiệm; nhấn “Lưu tin” để giữ lại đối chiếu."),
        S.button("Khám phá việc làm", "button button-primary", () => S.setRoute("discover"))
      );
      const c2 = S.make("section", "onboarding-card");
      c2.append(
        S.make("span", "dash-kpi-icon is-green", S.svgIcon("edit", 18)),
        S.make("h2", "", "2. Gửi tin tuyển dụng đầu tiên"),
        S.make("p", "", "Lưu bản nháp bất cứ lúc nào, gửi kiểm tra khi điền đủ thông tin và theo dõi trạng thái duyệt ngay trong “Tin của tôi”."),
        S.button("Soạn tin mới", "button button-secondary", () => window.TinixWorkflow.openEditor(null))
      );
      ob.append(c1, c2);
      bodyHost.append(ob);
      return;
    }

    // 1. 4 Actionable KPI Cards
    const kpiGrid = S.make("div", "dash-kpi-grid is-four");
    kpiGrid.append(
      makeKpiCard(S, {
        label: "Tin đã lưu",
        value: S.formatCount(savedTotal),
        sub: "Từ tin đã công bố và tin tham khảo",
        iconName: "bookmark",
        onClick: () => S.setRoute("saved")
      }),
      makeKpiCard(S, {
        label: "Bản nháp",
        value: S.formatCount(kpis.draft || 0),
        sub: "Chưa gửi kiểm tra",
        iconName: "edit",
        iconTone: "is-slate",
        onClick: () => S.openMineWithStatus("draft")
      }),
      makeKpiCard(S, {
        label: "Cần bổ sung",
        value: S.formatCount(kpis.needs_changes || 0),
        sub: Number(kpis.needs_changes || 0) > 0 ? "Xem góp ý để gửi lại" : "Không có tin chờ sửa",
        iconName: "alert",
        iconTone: "is-amber",
        onClick: () => S.openMineWithStatus("needs_changes")
      }),
      makeKpiCard(S, {
        label: "Đang công bố",
        value: S.formatCount(kpis.published || 0),
        sub: `${S.formatCount(kpis.in_progress || 0)} tin đang trong luồng duyệt`,
        iconName: "check",
        iconTone: "is-green",
        onClick: () => S.openMineWithStatus("published")
      })
    );
    bodyHost.append(kpiGrid);

    // 2. Two-column main content
    const grid = S.make("div", "overview-grid");
    const leftCol = S.make("div", "dash-col");
    const rightCol = S.make("div", "dash-col");

    // Left P1: Status Distribution of Own Submissions
    const statusCard = S.make("section", "dash-card");
    statusCard.id = "overviewStatusCard";
    const sHead = S.make("div", "dash-card-head");
    const sTitleWrap = S.make("div", "dash-card-title-group");
    sTitleWrap.append(
      S.make("h2", "", "Tin của bạn đang ở đâu?"),
      S.make("p", "dash-card-desc", subTotal > 0
        ? `Trạng thái hiện tại của ${S.formatCount(subTotal)} tin do bạn tạo (mỗi tin có đúng một trạng thái).`
        : "Bạn chưa tạo tin tuyển dụng nào.")
    );
    sHead.append(sTitleWrap, S.button("Xem Tin của tôi", "button button-quiet button-sm", () => S.openMineWithStatus("")));
    statusCard.append(sHead);

    if (Number(kpis.needs_changes || 0) > 0) {
      statusCard.append(S.make("p", "dash-overlap-note", `Có ${S.formatCount(kpis.needs_changes)} tin cần bạn bổ sung thông tin trước khi gửi lại.`));
    }

    if (subTotal === 0) {
      const emptyBox = S.make("div", "state-card state-empty");
      emptyBox.append(
        S.make("div", "state-copy", (() => {
          const d = S.make("div", "");
          d.append(S.make("h3", "", "Chưa có tin đã gửi"), S.make("p", "", "Soạn bản nháp đầu tiên để bắt đầu theo dõi trạng thái duyệt."));
          return d;
        })()),
        S.button("Soạn tin mới", "button button-primary button-sm", () => window.TinixWorkflow.openEditor(null))
      );
      statusCard.append(emptyBox);
    } else {
      const byStatus = data.submissions_by_status || {};
      const presentStatuses = STATUS_ORDER.filter((s) => Number(byStatus[s] || 0) > 0);
      const list = S.make("div", "hbar-list");
      presentStatuses.forEach((st) => {
        const cnt = Number(byStatus[st] || 0);
        list.append(makeHBarRow(S, {
          label: STATUS_LABELS[st] || st,
          count: cnt,
          maxCount: subTotal,
          pctText: fmtPct(cnt / subTotal),
          fillClass: `is-status-${st}`,
          hintText: "Bấm để lọc Tin của tôi theo trạng thái này",
          onClick: () => S.openMineWithStatus(st)
        }));
      });
      statusCard.append(list);
      statusCard.append(makeTableToggle(S, "Xem bảng trạng thái", [
        { label: "Trạng thái" },
        { label: "Số tin", num: true },
        { label: "Tỷ trọng", num: true }
      ], presentStatuses.map((st) => [
        STATUS_LABELS[st] || st,
        S.formatCount(byStatus[st] || 0),
        fmtPct((byStatus[st] || 0) / subTotal)
      ])));
    }
    leftCol.append(statusCard);

    // Left P2: Recent Personal Activity Timeline
    const actCard = S.make("section", "dash-card");
    actCard.id = "overviewActivityCard";
    actCard.append(
      S.make("div", "dash-card-head", (() => {
        const wrap = S.make("div", "dash-card-title-group");
        wrap.append(
          S.make("h2", "", "Hoạt động gần đây"),
          S.make("p", "dash-card-desc", "Các cập nhật mới nhất trên toàn bộ tin do tài khoản của bạn tạo.")
        );
        return wrap;
      })())
    );
    const activities = Array.isArray(data.recent_activity) ? data.recent_activity : [];
    if (!activities.length) {
      actCard.append(S.make("p", "muted-text", "Chưa có hoạt động xử lý tin nào."));
    } else {
      const aList = S.make("div", "ov-activity-list");
      activities.forEach((ev) => {
        const btn = S.make("button", "ov-activity-item");
        btn.type = "button";
        btn.addEventListener("click", () => window.TinixWorkflow.openDetail(ev.submission_id));
        const top = S.make("div", "ov-activity-head");
        top.append(
          S.make("strong", "", ACTION_LABELS[ev.action] || ev.action),
          S.make("span", "ov-activity-time", S.safeDate(ev.at))
        );
        btn.append(top, S.make("span", "ov-activity-sub", `${ev.job_title} · ${ev.actor || "hệ thống"}`));
        if (ev.reason) btn.append(S.make("span", "ov-activity-sub", `Ghi chú: ${ev.reason}`));
        aList.append(btn);
      });
      actCard.append(aList);
    }
    leftCol.append(actCard);

    // Right: Action Items ("Cần bạn xử lý")
    const actionCard = S.make("section", "dash-card");
    actionCard.id = "overviewActionCard";
    const actionItems = Array.isArray(data.action_items) ? data.action_items : [];
    const actionTotal = Number(data.action_items_total || 0);
    const aHead = S.make("div", "dash-card-head");
    const aTitle = S.make("div", "dash-card-title-group");
    aTitle.append(
      S.make("h2", "", "Cần bạn xử lý"),
      S.make("p", "dash-card-desc", actionTotal > 0
        ? `Hiển thị ${S.formatCount(actionItems.length)} / ${S.formatCount(actionTotal)} tin nháp hoặc cần bổ sung.`
        : "Tất cả tin của bạn hiện không cần thao tác thêm.")
    );
    aHead.append(aTitle);
    actionCard.append(aHead);

    if (!actionItems.length) {
      actionCard.append(S.make("p", "muted-text", "Không có bản nháp hoặc tin cần sửa ở thời điểm này."));
    } else {
      const list = S.make("ul", "ov-action-list");
      actionItems.forEach((item) => {
        const isNeeds = item.status === "needs_changes";
        const li = S.make("li", `ov-action-item${isNeeds ? " is-needs-changes" : ""}`);
        const top = S.make("div", "ov-item-top");
        const titleBtn = S.button(item.job_title, "ov-item-title-btn", () => window.TinixWorkflow.openDetail(item.id));
        top.append(titleBtn, S.make("span", `wf-badge wf-status-${item.status}`, STATUS_LABELS[item.status] || item.status));
        li.append(top);
        const meta = S.make("div", "ov-item-meta");
        if (item.company_name) meta.append(S.make("span", "", item.company_name));
        meta.append(S.make("span", "", `Cập nhật: ${S.safeDate(item.updated_at)}`));
        li.append(meta);
        if (item.reason) li.append(S.make("p", "ov-item-reason", `Góp ý: ${item.reason}`));
        const acts = S.make("div", "ov-item-actions");
        acts.append(S.button(
          isNeeds ? "Sửa và gửi lại" : "Xem & tiếp tục",
          `button ${isNeeds ? "button-primary" : "button-secondary"} button-sm`,
          () => window.TinixWorkflow.openDetail(item.id)
        ));
        li.append(acts);
        list.append(li);
      });
      actionCard.append(list);
    }
    rightCol.append(actionCard);

    // Right: Recent Saved Jobs
    const savedCard = S.make("section", "dash-card");
    savedCard.id = "overviewSavedCard";
    const svHead = S.make("div", "dash-card-head");
    const svTitle = S.make("div", "dash-card-title-group");
    svTitle.append(
      S.make("h2", "", "Tin đã lưu gần đây"),
      S.make("p", "dash-card-desc", "Từ tin đã công bố và kho tin tham khảo 2022–2026.")
    );
    svHead.append(svTitle, S.button(`Xem tất cả (${S.formatCount(savedTotal)})`, "button button-quiet button-sm", () => S.setRoute("saved")));
    savedCard.append(svHead);

    const recentSaved = Array.isArray(data.recent_saved) ? data.recent_saved : [];
    if (!recentSaved.length) {
      savedCard.append(S.make("p", "muted-text", "Bạn chưa lưu tin nào. Hãy vào mục “Khám phá việc làm” để lưu vị trí bạn quan tâm."));
    } else {
      const svList = S.make("ul", "ov-saved-list");
      recentSaved.forEach((job) => {
        const ident = S.jobIdentity(job);
        const li = S.make("li", "ov-saved-item");
        if (!ident.available) {
          const top = S.make("div", "ov-item-top");
          top.append(
            S.make("span", "ov-item-title is-muted", "Tin không còn hiển thị"),
            S.button("Bỏ lưu", "button button-secondary button-sm", () => S.unsaveSavedItem(job, () => renderOverview(ctx)))
          );
          const meta = S.make("div", "ov-item-meta");
          meta.append(S.make("span", "tag tag-muted", ident.source === "published" ? "Tin đã công bố" : "Tin tham khảo"));
          li.append(top, meta, S.make("span", "hbar-hint", `Lưu lúc ${S.safeDate(job.saved_at)}`));
          svList.append(li);
          return;
        }
        const top = S.make("div", "ov-item-top");
        top.append(S.button(S.valueText(job.job_title, "Chưa có tên vị trí"), "ov-item-title-btn", () => S.openJob(job)));
        top.append(S.make("span", `tag ${ident.source === "published" ? "tag-source-pub" : "tag-source"}`, ident.source === "published" ? "Đã công bố" : "Tham khảo"));
        li.append(top);
        const meta = S.make("div", "ov-item-meta");
        meta.append(S.make("span", "", S.valueText(job.company_name, "Chưa rõ doanh nghiệp")));
        if (job.location) meta.append(S.make("span", "", job.location));
        if (job.salary) {
          const sf = S.formatSalaryDisplay(job.salary);
          const sp = S.make("span", "", sf.text);
          if (sf.title) sp.title = `Dữ liệu gốc: ${sf.title}`;
          meta.append(sp);
        }
        const timeText = ident.source === "published" && job.published_at
          ? `Công bố: ${S.safeDate(job.published_at)} · Lưu lúc ${S.safeDate(job.saved_at)}`
          : `Lưu lúc ${S.safeDate(job.saved_at)}`;
        li.append(meta, S.make("span", "hbar-hint", timeText));
        svList.append(li);
      });
      savedCard.append(svList);
    }
    rightCol.append(savedCard);

    grid.append(leftCol, rightCol);
    bodyHost.append(grid);
  }

  window.TinixDashboard = { renderInsights, renderOverview };
})();
