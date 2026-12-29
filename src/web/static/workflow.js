/* Tinix submission, comparison & staff moderation workflows (vanilla JS, no innerHTML for data) */
(() => {
  "use strict";

  const STATUS_META = {
    draft: { label: "Bản nháp", icon: "edit" },
    submitted: { label: "Đã gửi", icon: "send" },
    under_review: { label: "Đang rà soát", icon: "clock" },
    needs_changes: { label: "Cần bổ sung", icon: "alert" },
    approved: { label: "Đã duyệt", icon: "check" },
    published: { label: "Đã công bố", icon: "check" },
    duplicate: { label: "Đã xác định trùng", icon: "copy" },
    rejected: { label: "Từ chối", icon: "xCircle" },
    withdrawn: { label: "Đã rút", icon: "arrowLeft" },
    archived: { label: "Ngừng công bố", icon: "archive" }
  };

  const ACTION_LABELS = {
    create: "Tạo bản nháp",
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

  const FLAG_LABELS = {
    location_diff: "Khác địa điểm",
    experience_diff: "Khác kinh nghiệm khai báo",
    experience_unresolved: "Kinh nghiệm chưa phân giải",
    requirement_exp_years_diff: "Khác số năm kinh nghiệm trong yêu cầu",
    requirements_missing: "Thiếu yêu cầu ứng viên"
  };

  const FIELD_GROUPS = [
    {
      title: "1. Thông tin công ty và vị trí",
      fields: [
        { key: "company_name", label: "Tên công ty", max: 160, required: true, hint: "Không dùng tên giữ chỗ như “Công ty”, “Nhà tuyển dụng”, “Phòng nhân sự”." },
        { key: "job_title", label: "Vị trí tuyển dụng", max: 200, required: true },
        { key: "job_industry", label: "Ngành nghề", max: 160, required: false },
        { key: "year", label: "Năm đăng tin", type: "number", min: 1900, max: 2100, required: true }
      ]
    },
    {
      title: "2. Địa điểm, kinh nghiệm và mức lương",
      fields: [
        { key: "location", label: "Địa điểm làm việc", max: 200, rows: 2, required: true, wide: true },
        { key: "experience_level", label: "Yêu cầu kinh nghiệm", max: 120, required: true, hint: "Nếu chưa rõ, để trống khi lưu nháp; giá trị “Không” được giữ là chưa phân giải, không tự hiểu là 0 năm." },
        { key: "salary", label: "Mức lương (nếu có)", max: 120, required: false }
      ]
    },
    {
      title: "3. Mô tả công việc và yêu cầu ứng viên",
      fields: [
        { key: "job_description", label: "Mô tả công việc", max: 8000, minCheck: 50, rows: 6, required: true, wide: true },
        { key: "requirements", label: "Yêu cầu ứng viên", max: 6000, minCheck: 20, rows: 5, required: true, wide: true }
      ]
    }
  ];

  const ALL_FIELDS = FIELD_GROUPS.flatMap((g) => g.fields);
  const PLACEHOLDERS = new Set(["phòng nhân sự", "công ty", "nhà tuyển dụng", ".", "company confidential"]);
  const FLOW_STEPS = ["draft", "submitted", "under_review", "approved", "published"];
  const STAFF_QUICK_REASONS = [
    "Nội dung rõ ràng, đủ điều kiện duyệt.",
    "Cần bổ sung chi tiết mô tả hoặc yêu cầu ứng viên.",
    "Trùng khớp với tin đã đối chiếu.",
    "Không đủ thông tin xác thực trong phạm vi rà soát."
  ];

  let context = null;
  let listCursor = null;
  let loadedItems = [];
  let summaryData = null;
  let queueFilter = "submitted";
  let selectedAdminId = null;
  let selectedAdminRow = null;
  let adminReasonDraft = "";
  let adminDuplicateTarget = "";
  let adminChartOpen = false;
  let publishedFilters = { q: "", location: "" };
  let mineStatusFilter = "";
  let listRequestSerial = 0;

  function S() {
    return window.TinixShared;
  }

  function make(tag, cls, text) {
    return S().make(tag, cls, text);
  }

  function btn(label, cls = "button button-secondary", fn = null) {
    return S().button(label, cls, fn);
  }

  function icon(name, size = 14) {
    return S().svgIcon(name, size);
  }

  function statusBadge(status) {
    const meta = STATUS_META[status] || { label: status || "Không rõ", icon: "info" };
    const badge = make("span", `wf-badge wf-status-${status || "draft"}`);
    const ic = make("span", "wf-badge-icon");
    ic.setAttribute("aria-hidden", "true");
    ic.append(icon(meta.icon, 13));
    badge.append(ic, make("span", "", meta.label));
    return badge;
  }

  function formatSimilarity(score) {
    const pct = Number(score || 0) * 100;
    return `Độ tương đồng từ khóa ${pct.toFixed(1).replace(".", ",")}%`;
  }

  function sourceLabelFromRef(reference) {
    const ref = String(reference || "");
    if (ref.startsWith("tinix:")) return "Nguồn Tinix lịch sử";
    if (ref.startsWith("submission:")) return "Tin đã công bố";
    return "Nguồn đối chiếu";
  }

  function latestReason(row, actions) {
    const events = Array.isArray(row?.timeline) ? row.timeline : [];
    for (let i = events.length - 1; i >= 0; i -= 1) {
      if (actions.includes(events[i].action) && events[i].reason) return events[i];
    }
    return null;
  }

  function normalizeText(value) {
    return String(value || "").trim().replace(/\s+/g, " ");
  }

  function completenessChecks(content) {
    const company = normalizeText(content.company_name);
    const title = normalizeText(content.job_title);
    const location = normalizeText(content.location);
    const exp = normalizeText(content.experience_level);
    const desc = normalizeText(content.job_description);
    const req = normalizeText(content.requirements);
    return [
      { key: "company_name", label: "Tên công ty rõ ràng (≥ 2 ký tự)", ok: company.length >= 2 && !PLACEHOLDERS.has(company.toLocaleLowerCase("vi-VN")) },
      { key: "job_title", label: "Vị trí tuyển dụng (≥ 3 ký tự)", ok: title.length >= 3 },
      { key: "location", label: "Địa điểm (≥ 2 ký tự)", ok: location.length >= 2 },
      { key: "experience_level", label: "Kinh nghiệm (≥ 2 ký tự)", ok: exp.length >= 2 },
      { key: "job_description", label: "Mô tả công việc (≥ 50 ký tự)", ok: desc.length >= 50 },
      { key: "requirements", label: "Yêu cầu ứng viên (≥ 20 ký tự)", ok: req.length >= 20 }
    ];
  }

  async function write(path, body, method = "POST") {
    return context.api(path, { method, write: true, body: JSON.stringify(body) });
  }

  function getWorkflowDialog(title, eyebrow = "QUY TRÌNH XỬ LÝ TIN") {
    let dialog = document.getElementById("workflowDialog");
    let body = document.getElementById("workflowDialogBody");
    if (!dialog) {
      dialog = make("dialog", "dialog-card detail-dialog");
      dialog.id = "workflowDialog";
      body = make("div", "detail-dialog-body");
      body.id = "workflowDialogBody";
      dialog.append(body);
      document.body.append(dialog);
    }
    body.replaceChildren();
    const head = make("div", "detail-header");
    const titleWrap = make("div", "");
    const h2 = make("h2", "", title);
    h2.id = "workflowDialogTitle";
    titleWrap.append(make("p", "eyebrow", eyebrow), h2);
    const close = btn("", "icon-button dialog-close", () => dialog.close());
    close.setAttribute("aria-label", "Đóng hộp thoại");
    close.append(icon("x", 20));
    head.append(titleWrap, close);
    body.append(head);
    S().openDialog("workflowDialog");
    return { dialog, body, heading: h2 };
  }

  function renderErrorBox(box, error, extraNode = null) {
    box.replaceChildren();
    if (!error) return;
    const p = make("p", "form-error", error.message || String(error));
    p.setAttribute("role", "alert");
    box.append(p);
    if (extraNode) box.append(extraNode);
  }

  function renderReadableContent(content) {
    const wrap = make("div", "");
    wrap.append(S().renderHighlights([
      ["building", "Công ty", content?.company_name],
      ["mapPin", "Địa điểm", content?.location],
      ["wallet", "Mức lương", S().formatSalaryDisplay(content?.salary)],
      ["briefcase", "Kinh nghiệm", content?.experience_level],
      ["layers", "Ngành nghề", content?.job_industry],
      ["calendar", "Năm đăng", content?.year]
    ]));
    const prose = make("div", "detail-prose-group");
    [
      ["job_description", "Mô tả công việc"],
      ["requirements", "Yêu cầu ứng viên"]
    ].forEach(([key, label]) => {
      const sec = make("section", "detail-prose-section");
      sec.append(
        make("h3", "", label),
        make("p", "detail-prose-text", S().readableText(content?.[key]) || "Chưa có thông tin")
      );
      prose.append(sec);
    });
    wrap.append(prose);
    return wrap;
  }

  function renderStepper(status) {
    const ol = make("ol", "wf-stepper");
    ol.setAttribute("aria-label", "Tiến trình xử lý tin");
    const activeIndex = FLOW_STEPS.indexOf(status);
    FLOW_STEPS.forEach((step, idx) => {
      const meta = STATUS_META[step];
      const li = make("li", "wf-step");
      if (activeIndex >= 0 && idx < activeIndex) li.classList.add("is-done");
      else if (step === status) li.classList.add("is-current");
      li.append(icon(meta.icon, 13), make("span", "", meta.label));
      ol.append(li);
    });
    if (!FLOW_STEPS.includes(status) && STATUS_META[status]) {
      const branch = make("li", "wf-step is-branch");
      branch.append(icon(STATUS_META[status].icon, 13), make("span", "", STATUS_META[status].label));
      ol.append(branch);
    }
    return ol;
  }

  function renderTimeline(timeline) {
    const box = make("section", "wf-timeline-box");
    box.append(make("h3", "", "Lịch sử xử lý"));
    const events = Array.isArray(timeline) ? timeline : [];
    if (!events.length) {
      box.append(make("p", "muted-text", "Chưa có sự kiện nào."));
      return box;
    }
    const list = make("ol", "wf-timeline");
    events.forEach((ev) => {
      const item = make("li", "wf-timeline-item");
      const head = make("div", "wf-timeline-head");
      head.append(
        make("strong", "", `${ACTION_LABELS[ev.action] || ev.action} · ${S().valueText(ev.actor, "hệ thống")}`),
        make("span", "wf-timeline-time", S().safeDate(ev.at))
      );
      item.append(head);
      if (ev.reason) item.append(make("p", "wf-timeline-reason", `Lý do: ${ev.reason}`));
      if (ev.duplicate_of) item.append(make("p", "field-hint", `Liên kết đối chiếu: ${ev.duplicate_of}`));
      list.append(item);
    });
    box.append(list);
    return box;
  }

  function renderSideBySide(currentContent, candidateContent, candidateTitle) {
    const grid = make("div", "wf-side-by-side");
    const left = make("div", "wf-compare-pane");
    const right = make("div", "wf-compare-pane");

    const lHead = make("div", "wf-compare-pane-head");
    lHead.append(make("h4", "", "Tin đang xử lý"));
    left.append(lHead);

    const rHead = make("div", "wf-compare-pane-head");
    rHead.append(make("h4", "", candidateTitle || "Tin đối chiếu"));
    right.append(rHead);

    const ldl = make("dl", "wf-compare-dl");
    const rdl = make("dl", "wf-compare-dl");
    const compareKeys = [
      ["job_title", "Vị trí"],
      ["company_name", "Công ty"],
      ["year", "Năm"],
      ["location", "Địa điểm"],
      ["experience_level", "Kinh nghiệm"],
      ["salary", "Mức lương"],
      ["requirements", "Yêu cầu ứng viên"],
      ["job_description", "Mô tả công việc"]
    ];
    compareKeys.forEach(([key, label]) => {
      const long = key === "requirements" || key === "job_description";
      let curVal;
      let othVal;
      let curTitle = "";
      let othTitle = "";
      let shouldDiff = true;
      if (key === "salary") {
        const curSal = S().formatSalaryDisplay(currentContent?.[key]);
        const othSal = S().formatSalaryDisplay(candidateContent?.[key]);
        curVal = S().valueText(curSal.text);
        othVal = S().valueText(othSal.text);
        curTitle = curSal.title ? `Dữ liệu gốc: ${curSal.title}` : "";
        othTitle = othSal.title ? `Dữ liệu gốc: ${othSal.title}` : "";
        shouldDiff = S().compareSalaryMeaning(currentContent?.[key], candidateContent?.[key]) === "different";
      } else {
        curVal = long ? S().readableText(currentContent?.[key]) || "Chưa có thông tin" : S().valueText(currentContent?.[key]);
        othVal = long ? S().readableText(candidateContent?.[key]) || "Chưa có thông tin" : S().valueText(candidateContent?.[key]);
      }
      const limit = key === "job_description" ? 1200 : key === "requirements" ? 1000 : 240;

      const lRow = make("div", "wf-compare-row");
      const ldd = make("dd", "");
      if (shouldDiff) S().appendTextDifference(ldd, curVal, othVal, limit);
      else ldd.textContent = curVal;
      if (curTitle) ldd.title = curTitle;
      lRow.append(make("dt", "", label), ldd);
      ldl.append(lRow);

      const rRow = make("div", "wf-compare-row");
      const rdd = make("dd", "");
      if (shouldDiff) S().appendTextDifference(rdd, othVal, curVal, limit);
      else rdd.textContent = othVal;
      if (othTitle) rdd.title = othTitle;
      rRow.append(make("dt", "", label), rdd);
      rdl.append(rRow);
    });
    left.append(ldl);
    right.append(rdl);
    grid.append(left, right);
    return grid;
  }

  function renderComparisonSection(analysis, currentContent, options = {}) {
    const { defaultOpenFirst = false, pickedRef = "", onPickDuplicate = null } = options;
    const isStaffMode = Boolean(onPickDuplicate);
    const section = make(isStaffMode ? "section" : "details", "wf-analysis-box");
    if (!isStaffMode) section.append(make("summary", "", "Xem các tin tương tự"));

    const head = make("div", "wf-analysis-head");
    head.append(make("h3", "", isStaffMode ? "Kết quả đối chiếu tương tự" : "Tin có nội dung tương tự"));
    if (analysis) {
      head.append(make("span", "wf-meta-pill", `Kiểm tra lúc ${S().safeDate(analysis.checked_at)}`));
    }
    section.append(head);

    const methodNote = make("details", "wf-callout consumer-method-note");
    if (isStaffMode) {
      methodNote.append(
        make("summary", "", "Cách kiểm tra nội dung và giới hạn"),
        make("strong", "", "Phạm vi đối chiếu trực tuyến"),
        make("span", "", "So khớp trong cùng công ty–năm (tối đa 200 đại diện Tinix lịch sử và 100 tin đã công bố). Độ tương đồng là chỉ số từ vựng Jaccard — không phải xác suất và không thay thế xác minh thủ công.")
      );
    } else {
      methodNote.append(
        make("summary", "", "Cách đối chiếu và giới hạn"),
        make("strong", "", "Đối chiếu cùng công ty và năm đăng"),
        make("span", "", "Hệ thống kiểm tra các tin cùng công ty và năm đăng để hỗ trợ phát hiện nội dung tương tự. Kết quả chỉ mang tính tham khảo, không khẳng định tin là duy nhất.")
      );
    }
    section.append(methodNote);

    if (!analysis) {
      section.append(make("p", "muted-text", isStaffMode
        ? "Chưa chạy kiểm tra tương tự cho phiên bản hiện tại. Hãy nhấn “Kiểm tra tương tự” hoặc “Gửi kiểm tra”."
        : "Tin sẽ được đối chiếu tự động khi bạn nhấn “Kiểm tra tương tự” hoặc “Gửi kiểm tra”."));
      return section;
    }

    if (isStaffMode) {
      const meta = make("div", "wf-analysis-meta");
      meta.append(
        make("span", "", `Đã quét ${S().formatCount(analysis.scanned_tinix)} đại diện Tinix lịch sử`),
        make("span", "", `Đã quét ${S().formatCount(analysis.scanned_published)} tin đã công bố`),
        make("span", "", "Ngưỡng hiển thị: ≥ 60% hoặc khớp chính xác")
      );
      section.append(meta);
    }

    if (analysis.candidate_limit_reached) {
      const warn = make("div", "wf-callout wf-callout-warn");
      warn.append(
        make("strong", "", isStaffMode ? "Đã chạm giới hạn tìm kiếm tin đối chiếu" : "Danh sách tin tương tự có thể chưa đầy đủ"),
        make("span", "", isStaffMode
          ? "Danh sách bên dưới có thể chưa đầy đủ. Cần rà soát thủ công kỹ hơn và không dùng kết quả này để kết luận trên toàn bộ dữ liệu."
          : "Có nhiều tin cùng công ty trong năm này nên danh sách bên dưới chỉ mang tính tham khảo.")
      );
      section.append(warn);
    }

    const candidates = Array.isArray(analysis.candidates) ? analysis.candidates : [];
    const zeroScanned = Number(analysis.scanned_tinix) === 0
      && Number(analysis.scanned_published) === 0
      && !analysis.candidate_limit_reached
      && Boolean(analysis.checked_at);
    if (!candidates.length) {
      const empty = make("div", "wf-callout");
      if (zeroScanned) {
        empty.append(
          make("strong", "", "Chưa có tin cùng doanh nghiệp và năm đăng để đối chiếu."),
          make("span", "", "Kho Tinix lịch sử và tin đã công bố chưa ghi nhận tin nào cùng doanh nghiệp trong năm đăng này. Kết quả này không khẳng định tin là duy nhất trên toàn thị trường.")
        );
      } else {
        empty.append(
          make("strong", "", isStaffMode ? "Chưa tìm thấy tin tương tự trong phạm vi kiểm tra" : "Chưa thấy tin tương tự"),
          make("span", "", isStaffMode
            ? "Chưa có tin đạt ngưỡng hiển thị trong các tin đã quét. Kết quả này không khẳng định tin là duy nhất trên toàn thị trường."
            : "Chưa ghi nhận tin trùng nội dung trong phạm vi kiểm tra. Kết quả này không khẳng định tin là duy nhất.")
        );
      }
      section.append(empty);
    } else {
      candidates.forEach((cand, idx) => {
        const card = make("article", `wf-candidate-card${pickedRef && pickedRef === cand.reference ? " is-picked" : ""}`);
        card.dataset.ref = cand.reference;

        const top = make("div", "wf-candidate-top");
        const info = make("div", "");
        info.append(
          make("p", "wf-candidate-title", S().valueText(cand.content?.job_title, "Tin đối chiếu")),
          make("p", "wf-candidate-sub", `${S().valueText(cand.content?.company_name)} · ${S().valueText(cand.content?.location)} · năm ${S().valueText(cand.content?.year)}`)
        );
        const badges = make("div", "job-tags");
        badges.append(make("span", `tag ${String(cand.reference).startsWith("tinix:") ? "tag-source" : "tag-source-pub"}`, sourceLabelFromRef(cand.reference)));
        if (cand.exact_match) badges.append(make("span", "tag tag-danger", "Thông tin và nội dung trùng khớp"));
        top.append(info, badges);
        card.append(top);

        const simRow = make("div", "wf-sim-row");
        const pct = Math.max(0, Math.min(100, Number(cand.jaccard || 0) * 100));
        const bar = make("div", "wf-sim-bar");
        const fill = make("div", `wf-sim-fill${pct >= 80 ? " is-high" : ""}`);
        fill.style.width = `${pct.toFixed(1)}%`;
        bar.append(fill);
        simRow.append(
          bar,
          make("span", "wf-sim-text", formatSimilarity(cand.jaccard)),
          make("span", "wf-sim-detail", `${S().formatCount(cand.shared_token_count)}/${S().formatCount(cand.union_token_count)} từ khóa chung`)
        );
        card.append(simRow);

        const flagWrap = make("div", "wf-flag-list");
        const flags = Array.isArray(cand.flags) ? cand.flags : [];
        if (flags.length) {
          flags.forEach((f) => flagWrap.append(make("span", "tag tag-warm", FLAG_LABELS[f] || S().flagLabel(f))));
        } else {
          flagWrap.append(make("span", "tag tag-muted", "Không có cảnh báo về địa điểm hoặc yêu cầu kinh nghiệm"));
        }
        card.append(flagWrap);
        const salaryCmp = S().compareSalaryMeaning(currentContent?.salary, cand.content?.salary);
        if (salaryCmp === "different") {
          const salNote = make("div", "wf-salary-note");
          salNote.append(make("span", "tag tag-note", "Mức lương khác nhau"));
          card.append(salNote);
        }
        if (cand.suggestion && isStaffMode) {
          card.append(make("p", "field-hint", `Gợi ý xử lý: ${({ review_needed: "Cần rà soát khác biệt", likely_duplicate: "Có dấu hiệu trùng nội dung", similar_content: "Nội dung tương tự" })[cand.suggestion] || "Cần xem lại"}`));
        }

        const compareHost = make("div", "");
        let isOpen = Boolean(defaultOpenFirst && idx === 0);
        const toggleBtn = btn(isOpen ? "Ẩn so sánh song song" : "So sánh song song", "button button-secondary button-sm", () => {
          isOpen = !isOpen;
          toggleBtn.textContent = isOpen ? "Ẩn so sánh song song" : "So sánh song song";
          if (isOpen) compareHost.replaceChildren(renderSideBySide(currentContent, cand.content, sourceLabelFromRef(cand.reference)));
          else compareHost.replaceChildren();
        });
        if (isOpen) compareHost.append(renderSideBySide(currentContent, cand.content, sourceLabelFromRef(cand.reference)));

        const actRow = make("div", "wf-candidate-actions");
        actRow.append(toggleBtn);
        if (typeof onPickDuplicate === "function") {
          const pickBtn = btn(
            pickedRef === cand.reference ? "Đang chọn làm tin trùng" : "Chọn làm tin trùng",
            `button ${pickedRef === cand.reference ? "button-warn" : "button-secondary"} button-sm`,
            () => onPickDuplicate(cand.reference)
          );
          pickBtn.dataset.pickRef = cand.reference;
          actRow.append(pickBtn);
        }
        card.append(actRow, compareHost);

        if (isStaffMode) {
          const tech = make("details", "details-tech");
          tech.append(
            make("summary", "", "Thông số kỹ thuật tin đối chiếu"),
            make("div", "details-tech-body", `reference: ${cand.reference} · Jaccard thô: ${Number(cand.jaccard || 0).toFixed(4)} · method: ${analysis.method || "bounded_exact_jaccard_rules_v1"}`)
          );
          card.append(tech);
        }
        section.append(card);
      });
    }

    if (isStaffMode) {
      const techAll = make("details", "details-tech");
      techAll.append(
        make("summary", "", "Thông tin thuật toán đối chiếu"),
        make("div", "details-tech-body", `method: ${analysis.method || "bounded_exact_jaccard_rules_v1"} · threshold: ${analysis.threshold ?? 0.8} · scope: ${analysis.scope || "same_normalized_company_and_year"}`)
      );
      section.append(techAll);
    }
    return section;
  }

  /* Registration modal (viewer-only, no role picker, no fake email/reset) */
  function registration(apiFn, notify) {
    const { dialog, body } = getWorkflowDialog("Tạo tài khoản", "ĐĂNG KÝ TÀI KHOẢN");
    const notice = make("div", "wf-callout");
    notice.style.marginTop = "12px";
    notice.append(
      make("strong", "", "Tài khoản cá nhân"),
      make("span", "", "Dùng để lưu việc làm, gửi tin tuyển dụng và theo dõi trạng thái duyệt. Hệ thống hiện chưa hỗ trợ xác minh email hoặc khôi phục mật khẩu.")
    );
    body.append(notice);

    const form = make("form", "wf-form");
    form.noValidate = true;
    form.style.marginTop = "14px";

    function addInput(name, label, type, opts = {}) {
      const wrap = make("div", "wf-field");
      const lab = make("label", "wf-field-label", label);
      lab.htmlFor = `reg_${name}`;
      if (opts.required) lab.append(make("span", "wf-req-mark", "*"));
      wrap.append(lab);

      const input = document.createElement("input");
      input.id = `reg_${name}`;
      input.name = name;
      input.type = type;
      input.required = Boolean(opts.required);
      if (opts.maxLength) input.maxLength = opts.maxLength;
      if (opts.minLength) input.minLength = opts.minLength;
      if (opts.placeholder) input.placeholder = opts.placeholder;
      if (opts.autocomplete) input.autocomplete = opts.autocomplete;

      if (type === "password") {
        const pwWrap = make("div", "password-input-wrap");
        const toggle = btn("Hiện", "password-toggle", () => {
          const showing = input.type === "text";
          input.type = showing ? "password" : "text";
          toggle.textContent = showing ? "Hiện" : "Ẩn";
          toggle.setAttribute("aria-label", showing ? `Hiện ${label.toLowerCase()}` : `Ẩn ${label.toLowerCase()}`);
        });
        toggle.setAttribute("aria-label", `Hiện ${label.toLowerCase()}`);
        pwWrap.append(input, toggle);
        wrap.append(pwWrap);
      } else {
        wrap.append(input);
      }
      if (opts.hint) wrap.append(make("p", "field-hint", opts.hint));
      form.append(wrap);
      return input;
    }

    const displayName = addInput("display_name", "Tên hiển thị", "text", { required: true, minLength: 3, maxLength: 64, placeholder: "Ví dụ: Nguyễn Văn A" });
    const username = addInput("username", "Tên đăng nhập", "text", { required: true, minLength: 3, maxLength: 64, autocomplete: "username", placeholder: "nguyen_van_a", hint: "Từ 3–64 ký tự chữ thường a–z, số 0–9, dấu chấm (.), gạch dưới (_) hoặc gạch ngang (-)." });
    const password = addInput("password", "Mật khẩu", "password", { required: true, minLength: 10, maxLength: 128, autocomplete: "new-password", placeholder: "Tối thiểu 10 ký tự" });
    const confirmPassword = addInput("confirm_password", "Xác nhận mật khẩu", "password", { required: true, minLength: 10, maxLength: 128, autocomplete: "new-password", placeholder: "Nhập lại mật khẩu" });

    const consentLabel = make("label", "wf-consent-row");
    const consent = document.createElement("input");
    consent.type = "checkbox";
    consent.required = true;
    consentLabel.append(consent, make("span", "", "Tôi hiểu hệ thống chưa xác minh doanh nghiệp và không bảo đảm vị trí còn tuyển dụng."));
    form.append(consentLabel);

    const errorBox = make("div", "");
    const actions = make("div", "wf-form-actions");
    const cancelBtn = btn("Hủy", "button button-secondary", () => dialog.close());
    const submitBtn = make("button", "button button-primary", "Đăng ký tài khoản");
    submitBtn.type = "submit";
    actions.append(cancelBtn, submitBtn);
    form.append(errorBox, actions);

    form.addEventListener("submit", async (e) => {
      e.preventDefault();
      if (submitBtn.disabled) return;
      errorBox.replaceChildren();
      [displayName, username, password, confirmPassword].forEach((el) => el.classList.remove("wf-input-error"));

      const cleanDisplay = displayName.value.trim();
      const cleanUser = username.value.trim().toLowerCase();
      username.value = cleanUser;
      const pw = password.value;
      const cpw = confirmPassword.value;

      if (cleanDisplay.length < 3) {
        displayName.classList.add("wf-input-error");
        renderErrorBox(errorBox, { message: "Tên hiển thị cần ít nhất 3 ký tự." });
        displayName.focus();
        return;
      }
      if (!/^[a-z0-9._-]{3,64}$/.test(cleanUser)) {
        username.classList.add("wf-input-error");
        renderErrorBox(errorBox, { message: "Tên đăng nhập chỉ gồm 3–64 ký tự thường a–z, số 0–9, ., _ hoặc -." });
        username.focus();
        return;
      }
      if (pw.length < 10 || pw.length > 128) {
        password.classList.add("wf-input-error");
        renderErrorBox(errorBox, { message: "Mật khẩu cần từ 10 đến 128 ký tự." });
        password.focus();
        return;
      }
      if (pw !== cpw) {
        confirmPassword.classList.add("wf-input-error");
        renderErrorBox(errorBox, { message: "Mật khẩu xác nhận chưa khớp." });
        confirmPassword.focus();
        return;
      }
      if (!consent.checked) {
        renderErrorBox(errorBox, { message: "Vui lòng xác nhận thông tin lưu ý trước khi đăng ký." });
        consent.focus();
        return;
      }

      submitBtn.disabled = true;
      submitBtn.textContent = "Đang tạo tài khoản…";
      try {
        await apiFn("/api/auth/register", {
          method: "POST",
          body: JSON.stringify({
            username: cleanUser,
            display_name: cleanDisplay,
            password: pw
          })
        });
        form.reset();
        dialog.close();
        notify("Đăng ký thành công. Hãy đăng nhập bằng tài khoản vừa tạo.", "success");
        S().openLogin(cleanUser);
      } catch (error) {
        const msg = error.status === 429
          ? "Hệ thống đã chạm giới hạn đăng ký demo trong giờ này. Vui lòng thử lại sau."
          : error.message;
        renderErrorBox(errorBox, { message: msg });
      } finally {
        submitBtn.disabled = false;
        submitBtn.textContent = "Đăng ký tài khoản";
      }
    });

    body.append(form);
    requestAnimationFrame(() => displayName.focus());
  }

  /* Submission editor modal with 3 grouped sections, live checklist progress & safe save-then-submit */
  function editor(row = null) {
    let savedRow = row ? { ...row } : null;
    const isRevising = Boolean(row && row.status === "needs_changes");
    const { dialog, body } = getWorkflowDialog(
      row ? (isRevising ? "Sửa và gửi lại tin" : "Chỉnh sửa bản nháp") : "Soạn tin tuyển dụng mới",
      row ? (row.version === 1 ? "CẬP NHẬT LẦN ĐẦU" : `LẦN CẬP NHẬT THỨ ${row.version}`) : "TIN TUYỂN DỤNG MỚI"
    );

    if (isRevising) {
      const ev = latestReason(row, ["request_changes"]);
      const banner = make("div", "wf-callout wf-callout-warn");
      banner.style.marginTop = "12px";
      banner.append(
        make("strong", "", "Lý do nhân sự yêu cầu bổ sung"),
        make("span", "", ev?.reason || "Hãy rà soát lại nội dung, bổ sung chi tiết còn thiếu rồi gửi kiểm tra lại.")
      );
      body.append(banner);
    }

    const intro = make("p", "muted-text", "Bạn có thể lưu bản nháp khi chưa điền đủ thông tin. Sau khi gửi kiểm tra, tin sẽ vào hàng chờ duyệt.");
    intro.style.marginTop = "12px";
    body.append(intro);

    const form = make("form", "wf-form");
    form.noValidate = true;
    form.style.marginTop = "12px";
    const inputs = {};
    const counters = {};
    const fieldErrorNodes = {};

    const checklistBox = make("div", "wf-checklist");
    const clHead = make("div", "wf-checklist-head");
    clHead.append(make("p", "wf-checklist-title", "Thông tin cần có trước khi gửi"));
    const clCount = make("span", "wf-checklist-count", "0 / 6 hoàn tất");
    clHead.append(clCount);
    const clBar = make("div", "wf-checklist-progress");
    const clFill = make("div", "wf-checklist-progress-fill");
    clBar.append(clFill);
    const checklistList = make("ul", "wf-checklist-items");
    checklistBox.append(clHead, clBar, checklistList);
    form.append(checklistBox);

    FIELD_GROUPS.forEach((group) => {
      const sec = make("section", "wf-form-section");
      sec.append(make("h3", "", group.title));
      const grid = make("div", "wf-form-grid");
      group.fields.forEach((f) => {
        const wrap = make("div", `wf-field${f.wide ? " wf-field-wide" : ""}`);
        const head = make("div", "wf-field-head");
        const lab = make("label", "wf-field-label", f.label);
        lab.htmlFor = `sub_${f.key}`;
        if (f.required) lab.append(make("span", "wf-req-mark", "*"));
        head.append(lab);
        if (f.minCheck) {
          const counter = make("span", "wf-char-count");
          counters[f.key] = counter;
          head.append(counter);
        }
        wrap.append(head);

        const input = document.createElement(f.rows ? "textarea" : "input");
        input.id = `sub_${f.key}`;
        input.name = f.key;
        if (f.type === "number") {
          input.type = "number";
          input.min = String(f.min);
          input.max = String(f.max);
          input.value = String(savedRow?.content?.[f.key] ?? new Date().getFullYear());
        } else {
          input.maxLength = f.max;
          if (f.rows) input.rows = f.rows;
          input.value = String(savedRow?.content?.[f.key] ?? "");
        }
        inputs[f.key] = input;
        wrap.append(input);
        if (f.hint) wrap.append(make("p", "field-hint", f.hint));
        const errNode = make("p", "wf-field-error");
        errNode.hidden = true;
        fieldErrorNodes[f.key] = errNode;
        wrap.append(errNode);
        grid.append(wrap);
      });
      sec.append(grid);
      form.append(sec);
    });

    function readFormContent() {
      const content = {};
      ALL_FIELDS.forEach((f) => {
        content[f.key] = f.key === "year" ? Number(inputs[f.key].value) : inputs[f.key].value;
      });
      return content;
    }

    function updateChecklist() {
      const content = readFormContent();
      const checks = completenessChecks(content);
      const done = checks.filter((c) => c.ok).length;
      clCount.textContent = `${done} / ${checks.length} hoàn tất`;
      clFill.style.width = `${Math.round((done / checks.length) * 100)}%`;
      clFill.classList.toggle("is-done", done === checks.length);

      checklistList.replaceChildren();
      checks.forEach((c) => {
        const li = make("li", `wf-check-item ${c.ok ? "is-ok" : "is-missing"}`);
        li.append(icon(c.ok ? "check" : "clock", 13), make("span", "", c.label));
        checklistList.append(li);
      });
      ["job_description", "requirements"].forEach((key) => {
        const counter = counters[key];
        const min = key === "job_description" ? 50 : 20;
        const max = key === "job_description" ? 8000 : 6000;
        const len = normalizeText(content[key]).length;
        counter.textContent = `${len} / ${min} tối thiểu (tối đa ${S().formatCount(max)})`;
        counter.className = `wf-char-count ${len >= min ? "is-ok" : "is-missing"}`;
      });
      return checks;
    }

    function clearFieldErrors() {
      Object.values(inputs).forEach((el) => el.classList.remove("wf-input-error"));
      Object.values(fieldErrorNodes).forEach((el) => {
        el.hidden = true;
        el.textContent = "";
      });
    }

    function highlightFields(fieldKeys, message = "Cần bổ sung trường này trước khi gửi.") {
      let first = null;
      fieldKeys.forEach((key) => {
        if (inputs[key]) {
          inputs[key].classList.add("wf-input-error");
          if (!first) first = inputs[key];
        }
        if (fieldErrorNodes[key]) {
          fieldErrorNodes[key].textContent = message;
          fieldErrorNodes[key].hidden = false;
        }
      });
      if (first) first.focus();
    }

    Object.values(inputs).forEach((el) => {
      el.addEventListener("input", () => {
        el.classList.remove("wf-input-error");
        if (fieldErrorNodes[el.name]) fieldErrorNodes[el.name].hidden = true;
        updateChecklist();
      });
    });
    updateChecklist();

    const errorBox = make("div", "");
    const actionBar = make("div", "wf-form-actions");
    const cancelBtn = btn("Hủy", "button button-secondary", () => dialog.close());
    const saveDraftBtn = btn("Lưu bản nháp", "button button-secondary", () => handleSave(false));
    const saveSubmitBtn = btn(isRevising ? "Lưu & gửi lại kiểm tra" : "Lưu & gửi kiểm tra", "button button-primary", () => handleSave(true));
    actionBar.append(cancelBtn, saveDraftBtn, saveSubmitBtn);
    form.append(errorBox, actionBar);

    async function handleSave(submitAfter) {
      if (saveDraftBtn.disabled || saveSubmitBtn.disabled) return;
      errorBox.replaceChildren();
      clearFieldErrors();
      const content = readFormContent();
      if (!Number.isInteger(content.year) || content.year < 1900 || content.year > 2100) {
        highlightFields(["year"], "Năm phải là số nguyên từ 1900 đến 2100.");
        renderErrorBox(errorBox, { message: "Vui lòng nhập năm hợp lệ (1900–2100)." });
        return;
      }

      if (submitAfter) {
        const missing = completenessChecks(content).filter((c) => !c.ok).map((c) => c.key);
        if (missing.length) {
          highlightFields(missing);
          renderErrorBox(errorBox, { message: "Chưa đủ thông tin để gửi kiểm tra. Hãy bổ sung các mục được đánh dấu hoặc nhấn “Lưu bản nháp”." });
          return;
        }
      }

      saveDraftBtn.disabled = true;
      saveSubmitBtn.disabled = true;
      saveDraftBtn.textContent = submitAfter ? "Đang lưu…" : "Đang lưu nháp…";
      saveSubmitBtn.textContent = submitAfter ? "Đang lưu & gửi…" : saveSubmitBtn.textContent;

      try {
        const saved = await write(
          savedRow ? `/api/submissions/${savedRow.id}` : "/api/submissions",
          { content, ...(savedRow ? { expected_version: savedRow.version } : {}) },
          savedRow ? "PATCH" : "POST"
        );
        savedRow = saved;
        if (submitAfter) {
          await write(`/api/submissions/${savedRow.id}/actions`, {
            action: "submit",
            expected_version: savedRow.version
          });
        }
        await refreshSummary();
        await loadList();
        await detail(savedRow.id, false);
        context.announce(
          submitAfter ? "Đã gửi tin, đang chờ duyệt." : "Đã lưu bản nháp.",
          "success"
        );
      } catch (error) {
        if (error.fields && error.fields.length) highlightFields(error.fields, "Giá trị chưa đạt yêu cầu.");
        let extra = null;
        if (error.status === 409 && savedRow) {
          extra = btn("Tải phiên bản mới", "button button-secondary button-sm", () => detail(savedRow.id, false));
        } else if (submitAfter && savedRow) {
          extra = btn("Mở bản nháp đã lưu", "button button-secondary button-sm", () => detail(savedRow.id, false));
        }
        const msg = error.status === 409
          ? "Dữ liệu đã thay đổi ở phiên khác. Nội dung bạn nhập vẫn được giữ — không tự gửi lại để tránh ghi đè."
          : error.message;
        renderErrorBox(errorBox, { message: msg }, extra);
      } finally {
        saveDraftBtn.disabled = false;
        saveSubmitBtn.disabled = false;
        saveDraftBtn.textContent = "Lưu bản nháp";
        saveSubmitBtn.textContent = isRevising ? "Lưu & gửi lại kiểm tra" : "Lưu & gửi kiểm tra";
      }
    }

    form.addEventListener("submit", (e) => {
      e.preventDefault();
      handleSave(false);
    });
    body.append(form);
    requestAnimationFrame(() => inputs.company_name?.focus());
  }

  /* User submission detail or public published job detail */
  async function detail(id, publicOnly = false) {
    const { dialog, body, heading } = getWorkflowDialog(
      "Đang tải chi tiết…",
      publicOnly ? "TIN MỚI ĐĂNG" : "CHI TIẾT TIN ĐÃ GỬI"
    );
    try {
      const row = await context.api(`${publicOnly ? "/api/published-jobs" : "/api/submissions"}/${encodeURIComponent(id)}`);
      heading.textContent = row.content?.job_title || "Bản nháp chưa có tiêu đề";

      if (publicOnly) {
        const metaRow = make("div", "wf-detail-head-meta");
        metaRow.style.marginTop = "12px";
        const okTag = make("span", "tag tag-source-pub");
        okTag.append(icon("check", 13), make("span", "", "Đã được duyệt"));
        metaRow.append(okTag, make("span", "wf-meta-pill", `Công bố: ${S().safeDate(row.published_at)}`));
        const strip = make("div", "source-strip source-strip-warn");
        strip.style.marginBottom = "12px";
        strip.append(
          icon("info", 16),
          make("span", "", "Tin do người dùng gửi và đã được duyệt hiển thị. Hệ thống chưa xác minh doanh nghiệp hoặc tình trạng còn tuyển.")
        );
        body.append(metaRow, strip, renderReadableContent(row.content));
        return;
      }

      const metaRow = make("div", "wf-detail-head-meta");
      metaRow.style.marginTop = "12px";
      metaRow.append(
        statusBadge(row.status),
        make("span", "wf-meta-pill", row.version === 1 ? "Cập nhật lần đầu" : `Lần cập nhật thứ ${row.version}`),
        make("span", "wf-meta-pill", `Cập nhật: ${S().safeDate(row.updated_at)}`)
      );
      body.append(metaRow);

      if (row.status === "needs_changes") {
        const ev = latestReason(row, ["request_changes"]);
        const callout = make("div", "wf-callout wf-callout-warn");
        callout.append(
          make("strong", "", "Cần bổ sung nội dung trước khi gửi lại"),
          make("span", "", ev?.reason || "Nhân sự rà soát yêu cầu chỉnh sửa thêm thông tin.")
        );
        if (row.owner_username === context.user?.username) {
          const cAct = make("div", "wf-callout-actions");
          cAct.append(btn("Sửa và gửi lại", "button button-primary button-sm", () => editor(row)));
          callout.append(cAct);
        }
        body.append(callout);
      } else if (row.status === "duplicate") {
        const ev = latestReason(row, ["mark_duplicate"]);
        const callout = make("div", "wf-callout wf-callout-warn");
        callout.append(
          make("strong", "", "Tin trùng với một tin đã có"),
          make("span", "", ev?.reason || "Bạn có thể xem tin được liên kết để đối chiếu nội dung.")
        );
        body.append(callout);
      } else if (row.status === "rejected") {
        const ev = latestReason(row, ["reject"]);
        const callout = make("div", "wf-callout wf-callout-danger");
        callout.append(
          make("strong", "", "Tin đã bị từ chối"),
          make("span", "", ev?.reason || "Vui lòng xem lịch sử xử lý bên dưới.")
        );
        body.append(callout);
      }

      body.append(renderStepper(row.status));

      const isOwner = Boolean(context.user && row.owner_username === context.user.username);
      const canEdit = isOwner && ["draft", "needs_changes"].includes(row.status);
      const canWithdraw = isOwner && ["draft", "needs_changes", "submitted"].includes(row.status);

      if (canEdit || canWithdraw) {
        const panel = make("section", "wf-actions-panel");
        panel.append(make("h3", "", "Thao tác trên tin của bạn"));
        const errBox = make("div", "");
        const confirmHost = make("div", "");
        const buttons = make("div", "wf-action-buttons");

        const runOwnerAction = async (actionName, successMsg) => {
          buttons.querySelectorAll("button").forEach((b) => { b.disabled = true; });
          errBox.replaceChildren();
          try {
            await write(`/api/submissions/${row.id}/actions`, {
              action: actionName,
              expected_version: row.version
            });
            await refreshSummary();
            await loadList();
            await detail(row.id, false);
            context.announce(successMsg, "success");
          } catch (error) {
            const extra = error.status === 409
              ? btn("Tải phiên bản mới", "button button-secondary button-sm", () => detail(row.id, false))
              : null;
            const msg = error.status === 409
              ? "Dữ liệu đã thay đổi ở nơi khác. Hãy tải phiên bản mới trước khi thao tác tiếp."
              : error.message;
            renderErrorBox(errBox, { message: msg }, extra);
          } finally {
            buttons.querySelectorAll("button").forEach((b) => { b.disabled = false; });
          }
        };

        if (canEdit) {
          buttons.append(
            btn("Sửa nội dung", "button button-secondary", () => editor(row)),
            btn("Kiểm tra tương tự", "button button-secondary", () => runOwnerAction("analyze", "Đã cập nhật kết quả đối chiếu.")),
            btn("Gửi kiểm tra", "button button-primary", () => runOwnerAction("submit", "Đã gửi tin, đang chờ duyệt."))
          );
        }
        if (canWithdraw) {
          buttons.append(btn("Rút tin", "button button-danger", () => {
            const box = make("div", "wf-confirm-inline");
            box.append(make("p", "", "Bạn chắc chắn muốn rút tin này? Tin đã rút sẽ không tiếp tục được kiểm tra hoặc công bố."));
            const rowBtns = make("div", "wf-confirm-inline-actions");
            rowBtns.append(
              btn("Hủy", "button button-secondary button-sm", () => confirmHost.replaceChildren()),
              btn("Xác nhận rút tin", "button button-danger-solid button-sm", () => {
                confirmHost.replaceChildren();
                runOwnerAction("withdraw", "Đã rút tin.");
              })
            );
            box.append(rowBtns);
            confirmHost.replaceChildren(box);
          }));
        }
        panel.append(buttons, confirmHost, errBox);
        body.append(panel);
      }

      const contentCard = make("section", "wf-content-card");
      contentCard.append(make("h3", "", "Nội dung tin tuyển dụng"), renderReadableContent(row.content));
      body.append(contentCard);

      body.append(renderComparisonSection(row.analysis, row.content, { defaultOpenFirst: false }));
      body.append(renderTimeline(row.timeline));

      const tech = make("details", "details-tech");
      tech.append(
        make("summary", "", "Thông tin đối chiếu"),
        make("div", "details-tech-body", `submission_id: ${row.id} · version: ${row.version}${row.duplicate_of ? ` · duplicate_of: ${row.duplicate_of}` : ""}`)
      );
      body.append(tech);
    } catch (error) {
      const box = make("div", "");
      renderErrorBox(box, error, btn("Đóng", "button button-secondary button-sm", () => dialog.close()));
      body.append(box);
    }
  }

  /* Summary API strip + default-collapsed chart for staff */
  async function refreshSummary() {
    if (!context || context.route === "publishedFeed") return;
    const host = context.root.querySelector("#wfSummaryHost");
    if (!host) return;
    try {
      const endpoint = context.route === "submissionQueue" ? "/api/admin/submission-summary" : "/api/submission-summary";
      summaryData = await context.api(endpoint);
      renderSummary(host);
      updateListCountLabel();
    } catch (_error) {
      host.replaceChildren(make("p", "field-hint", "Chưa tải được thống kê trạng thái. Danh sách bên dưới vẫn dùng bình thường."));
    }
  }

  function renderSummary(host) {
    if (!summaryData || !host) return;
    host.replaceChildren();
    const byStatus = summaryData.by_status || {};
    const total = Number(summaryData.total || 0);
    const wrap = make("div", `wf-summary-wrap${context.route === "submissionQueue" ? " wf-summary-admin" : ""}`);

    if (context.route === "submissionQueue") {
      const strip = make("div", "wf-summary-strip");
      strip.setAttribute("aria-label", "Tổng quan hàng chờ hiện tại");
      const primary = ["submitted", "under_review", "approved", "published"];
      primary.forEach((status) => {
        const meta = STATUS_META[status];
        const count = Number(byStatus[status] || 0);
        const pill = make("button", `wf-stat-pill${queueFilter === status ? " is-active" : ""}`);
        pill.type = "button";
        pill.setAttribute("aria-pressed", String(queueFilter === status));
        pill.addEventListener("click", () => applyQueueFilter(status));
        const labelSpan = make("span", "wf-badge-icon");
        labelSpan.append(icon(meta.icon, 14), make("span", "", ` ${meta.label}`));
        pill.append(labelSpan, make("span", "wf-stat-pill-value", S().formatCount(count)));
        strip.append(pill);
      });
      strip.append(make("span", "wf-strip-meta", `Tổng: ${S().formatCount(total)} tin · trạng thái hiện tại`));
      wrap.append(strip);

      const details = make("details", "wf-chart-details");
      details.open = adminChartOpen;
      details.addEventListener("toggle", () => {
        adminChartOpen = details.open;
      });
      details.append(
        make("summary", "wf-chart-summary", "Phân bố theo 8 trạng thái hiện tại (mở biểu đồ / lọc nhanh)")
      );
      const bars = make("div", "wf-chart-bars");
      const allQueueStatuses = ["submitted", "under_review", "needs_changes", "approved", "published", "duplicate", "rejected", "archived"];
      allQueueStatuses.forEach((status) => {
        const meta = STATUS_META[status];
        const count = Number(byStatus[status] || 0);
        const pct = total > 0 ? (count / total) * 100 : 0;
        const row = make("button", `wf-bar-row${queueFilter === status ? " is-active" : ""}`);
        row.type = "button";
        row.addEventListener("click", () => applyQueueFilter(status));
        const label = make("span", "wf-bar-label");
        label.append(icon(meta.icon, 13), make("span", "", meta.label));
        const track = make("span", "wf-bar-track");
        const fill = make("span", `wf-bar-fill wf-bar-fill-${status}`);
        fill.style.width = `${pct.toFixed(1)}%`;
        track.append(fill);
        const countEl = make("span", "wf-bar-count", `${S().formatCount(count)} (${total > 0 ? Math.round(pct) : 0}%)`);
        row.append(label, track, countEl);
        bars.append(row);
      });
      details.append(bars);
      wrap.append(details);
    } else {
      wrap.classList.add("consumer-mine-summary");
      const needs = Number(byStatus.needs_changes || 0);
      const waiting = Number(byStatus.submitted || 0) + Number(byStatus.under_review || 0) + Number(byStatus.approved || 0);
      wrap.append(make("strong", "", needs ? `${needs} tin cần bạn bổ sung` : waiting ? `${waiting} tin đang chờ xử lý` : "Theo dõi tiến trình các tin bạn đã gửi"));
      wrap.append(make("p", "", needs ? "Mở tin có nhãn Cần bổ sung để xem góp ý, sửa nội dung rồi gửi lại." : "Nhấn vào từng tin để xem trạng thái hiện tại, góp ý rà soát và lịch sử xử lý."));
      const pillRow = make("div", "mine-pill-row");
      ["draft", "submitted", "needs_changes", "published"].forEach((k) => {
        if (byStatus[k]) {
          const pill = make("span", `wf-badge wf-status-${k}`);
          pill.append(icon(STATUS_META[k].icon, 12), make("span", "", `${STATUS_META[k].label}: ${S().formatCount(byStatus[k])}`));
          pillRow.append(pill);
        }
      });
      if (pillRow.children.length) wrap.append(pillRow);
      if (total > 0) {
        const filterBar = make("div", "mine-status-bar");
        filterBar.setAttribute("role", "group");
        filterBar.setAttribute("aria-label", "Lọc Tin của tôi theo trạng thái");
        const allPill = btn(`Tất cả (${S().formatCount(total)})`, `mine-status-pill${!mineStatusFilter ? " is-active" : ""}`, () => {
          mineStatusFilter = "";
          if (typeof context.onMineStatusChange === "function") context.onMineStatusChange("");
          renderSummary(host);
          loadList(false);
        });
        allPill.setAttribute("aria-pressed", String(!mineStatusFilter));
        filterBar.append(allPill);
        for (const key of ["draft", "submitted", "under_review", "needs_changes", "approved", "published", "duplicate", "rejected", "withdrawn", "archived"]) {
          if (!byStatus[key]) continue;
          const active = mineStatusFilter === key;
          const fPill = btn(`${STATUS_META[key].label} (${S().formatCount(byStatus[key])})`, `mine-status-pill${active ? " is-active" : ""}`, () => {
            mineStatusFilter = active ? "" : key;
            if (typeof context.onMineStatusChange === "function") context.onMineStatusChange(mineStatusFilter);
            renderSummary(host);
            loadList(false);
          });
          fPill.setAttribute("aria-pressed", String(active));
          filterBar.append(fPill);
        }
        wrap.append(filterBar);
      }
      const more = make("details", "consumer-personal-counts");
      more.append(make("summary", "", `Xem đầy đủ theo trạng thái (Tổng: ${S().formatCount(total)} tin)`));
      const list = make("ul", "");
      for (const key of ["draft", "submitted", "under_review", "needs_changes", "approved", "published", "rejected", "duplicate", "withdrawn", "archived"]) {
        if (byStatus[key]) list.append(make("li", "", `${STATUS_META[key].label}: ${S().formatCount(byStatus[key])}`));
      }
      if (!list.children.length) list.append(make("li", "", "Bạn chưa tạo tin nào."));
      more.append(list);
      wrap.append(more);
    }

    host.append(wrap);
  }

  function updateListCountLabel() {
    const label = context?.root?.querySelector("#wfListCount");
    if (!label) return;
    if (context.route === "publishedFeed") {
      label.textContent = `Đang hiển thị ${S().formatCount(loadedItems.length)} tin công bố`;
      return;
    }
    if (context.route === "submissionQueue") {
      const expected = queueFilter === "all"
        ? Number(summaryData?.total ?? loadedItems.length)
        : Number(summaryData?.by_status?.[queueFilter] ?? loadedItems.length);
      label.textContent = `Đang hiển thị ${S().formatCount(loadedItems.length)} / ${S().formatCount(expected)} tin`;
      return;
    }
    if (context.route === "mine" && mineStatusFilter) {
      const expected = Number(summaryData?.by_status?.[mineStatusFilter] ?? loadedItems.length);
      const stLabel = STATUS_META[mineStatusFilter]?.label || mineStatusFilter;
      label.textContent = `Đang hiển thị ${S().formatCount(loadedItems.length)} / ${S().formatCount(expected)} tin · ${stLabel}`;
      return;
    }
    const total = Number(summaryData?.total ?? loadedItems.length);
    label.textContent = `Đang hiển thị ${S().formatCount(loadedItems.length)} / ${S().formatCount(total)} tin`;
  }

  function applyQueueFilter(status) {
    queueFilter = status;
    const select = context.root.querySelector("#submissionStatus");
    if (select) {
      select.value = status;
      select._syncCustom?.();
    }
    selectedAdminId = null;
    selectedAdminRow = null;
    adminReasonDraft = "";
    adminDuplicateTarget = "";
    if (summaryData) renderSummary(context.root.querySelector("#wfSummaryHost"));
    const workPane = context.root.querySelector("#wfWorkPane");
    if (workPane) workPane.replaceChildren(make("div", "wf-work-placeholder", "Chọn một tin ở hàng chờ bên trái để xem đối chiếu và xử lý."));
    loadList(false);
  }

  /* Staff split workbench right pane */
  function availableStaffActions(row) {
    const role = context.user?.role;
    if (!row || row.owner_username === context.user?.username) return [];
    const list = [];
    if (["reviewer", "admin"].includes(role)) {
      if (row.status === "submitted") list.push("start_review");
      if (["submitted", "under_review"].includes(row.status)) {
        list.push("approve", "request_changes", "mark_duplicate", "reject");
      } else if (row.status === "approved") {
        list.push("request_changes");
      }
    }
    if (["publisher", "admin"].includes(role)) {
      if (row.status === "approved") list.push("publish");
      if (row.status === "published") list.push("archive");
    }
    return list;
  }

  async function openAdminSubmission(id) {
    if (selectedAdminId !== id) {
      adminReasonDraft = "";
      adminDuplicateTarget = "";
    }
    selectedAdminId = id;
    context.root.querySelectorAll(".wf-queue-item").forEach((el) => {
      el.classList.toggle("is-selected", el.dataset.id === String(id));
    });
    const pane = context.root.querySelector("#wfWorkPane");
    if (!pane) return;
    S().showNotice(pane, "loading", "Đang tải hồ sơ tin gửi", "Đang lấy nội dung, kết quả đối chiếu và lịch sử.");
    try {
      const row = await context.api(`/api/submissions/${encodeURIComponent(id)}`);
      if (selectedAdminId !== id) return;
      selectedAdminRow = row;
      renderAdminWorkPane(pane, row);
    } catch (error) {
      S().showNotice(pane, "error", "Chưa tải được tin", error.message, () => openAdminSubmission(id));
    }
  }

  function renderAdminWorkPane(pane, row) {
    pane.replaceChildren();
    const isSelf = row.owner_username === context.user?.username;
    const actions = availableStaffActions(row);

    const top = make("div", "wf-work-top");
    const topCopy = make("div", "");
    const metaRow = make("div", "wf-detail-head-meta");
    metaRow.append(
      statusBadge(row.status),
      make("span", "wf-meta-pill", `v${row.version}`),
      make("span", "wf-meta-pill", `Người gửi: @${S().valueText(row.owner_username)}`),
      make("span", "wf-meta-pill", `Cập nhật: ${S().safeDate(row.updated_at)}`)
    );
    topCopy.append(metaRow, make("h2", "", row.content?.job_title || "Bản nháp chưa có tiêu đề"));
    topCopy.append(make("p", "detail-company", `${S().valueText(row.content?.company_name)} · ${S().valueText(row.content?.location)} · năm ${S().valueText(row.content?.year)}`));
    top.append(topCopy);
    pane.append(top);

    const latestNote = latestReason(row, ["request_changes", "reject", "mark_duplicate", "approve", "publish", "archive"]);
    if (latestNote) {
      const noteCls = ["request_changes", "mark_duplicate"].includes(latestNote.action)
        ? "wf-callout-warn"
        : latestNote.action === "reject"
          ? "wf-callout-danger"
          : "wf-callout-success";
      const noteBox = make("div", `wf-callout ${noteCls}`);
      noteBox.append(
        make("strong", "", `Ghi chú gần nhất (${ACTION_LABELS[latestNote.action] || latestNote.action} · ${latestNote.actor})`),
        make("span", "", latestNote.reason)
      );
      pane.append(noteBox);
    }

    const actionPanel = make("section", "wf-actions-panel");
    actionPanel.append(make("h3", "", "Bảng xử lý nhanh"));
    if (isSelf) {
      const warn = make("div", "wf-callout wf-callout-warn");
      warn.append(
        make("strong", "", "Giới hạn kiểm soát chéo"),
        make("span", "", "Không thể tự duyệt, từ chối hoặc tự công bố tin do chính bạn gửi (kể cả quản trị viên).")
      );
      actionPanel.append(warn);
    } else if (!actions.length) {
      actionPanel.append(make("p", "muted-text", "Trạng thái hiện tại hoặc vai trò của bạn không có thao tác khả dụng trên tin này."));
    } else {
      const reasonLab = make("label", "wf-field-label", "Lý do xử lý (bắt buộc)");
      reasonLab.htmlFor = "staffActionReason";
      const reasonInput = document.createElement("textarea");
      reasonInput.id = "staffActionReason";
      reasonInput.rows = 2;
      reasonInput.maxLength = 1000;
      reasonInput.placeholder = "Ghi ngắn gọn cơ sở rà soát, lý do yêu cầu sửa, duyệt hoặc công bố.";
      reasonInput.value = adminReasonDraft;
      reasonInput.addEventListener("input", () => { adminReasonDraft = reasonInput.value; });

      const quickWrap = make("div", "wf-quick-reasons");
      STAFF_QUICK_REASONS.forEach((text) => {
        quickWrap.append(btn(text, "wf-reason-chip", () => {
          reasonInput.value = text;
          adminReasonDraft = text;
          reasonInput.focus();
        }));
      });
      actionPanel.append(reasonLab, reasonInput, quickWrap);

      let dupSelect = null;
      const candidates = Array.isArray(row.analysis?.candidates) ? row.analysis.candidates : [];
      if (actions.includes("mark_duplicate")) {
        const dupLab = make("label", "wf-field-label", "Tin đối chiếu khi xác định trùng");
        dupLab.htmlFor = "duplicateTarget";
        dupSelect = document.createElement("select");
        dupSelect.id = "duplicateTarget";
        dupSelect.append(new Option(
          candidates.length ? "Chọn tin đối chiếu…" : "Chưa có tin tương tự trong kết quả đối chiếu",
          ""
        ));
        candidates.forEach((c) => {
          dupSelect.append(new Option(
            `${c.content?.job_title || "Tin"} · ${formatSimilarity(c.jaccard)} · ${sourceLabelFromRef(c.reference)}`,
            c.reference
          ));
        });
        dupSelect.value = candidates.some((c) => c.reference === adminDuplicateTarget) ? adminDuplicateTarget : "";
        adminDuplicateTarget = dupSelect.value;
        dupSelect.addEventListener("change", () => {
          adminDuplicateTarget = dupSelect.value;
          syncPickedCandidate(pane, adminDuplicateTarget);
        });
        actionPanel.append(dupLab, dupSelect);
        S().enhanceSelect(dupSelect, { minMenuWidth: 280 });
      }

      const errBox = make("div", "");
      const btnRow = make("div", "wf-action-buttons");
      const btnClassFor = (name) => {
        if (name === "approve" || name === "publish") return "button button-success";
        if (name === "reject" || name === "archive") return "button button-danger";
        if (name === "request_changes" || name === "mark_duplicate") return "button button-warn";
        return "button button-primary";
      };

      actions.forEach((name) => {
        const b = btn(ACTION_LABELS[name], btnClassFor(name), async () => {
          if (b.disabled) return;
          errBox.replaceChildren();
          const reason = reasonInput.value.trim();
          if (!reason) {
            renderErrorBox(errBox, { message: "Vui lòng nhập lý do xử lý trước khi thực hiện." });
            reasonInput.focus();
            return;
          }
          if (name === "mark_duplicate" && (!dupSelect || !dupSelect.value)) {
            renderErrorBox(errBox, { message: "Vui lòng chọn tin đối chiếu khi xác định trùng." });
            dupSelect?.focus();
            return;
          }
          btnRow.querySelectorAll("button").forEach((x) => { x.disabled = true; });
          try {
            const payload = {
              action: name,
              expected_version: row.version,
              reason,
              ...(name === "mark_duplicate" ? { duplicate_of: dupSelect.value } : {})
            };
            await write(`/api/submissions/${row.id}/actions`, payload);
            adminReasonDraft = "";
            adminDuplicateTarget = "";
            context.announce(`Đã thực hiện: ${ACTION_LABELS[name]}.`, "success");
            await refreshSummary();
            await loadList(false);
            await openAdminSubmission(row.id);
          } catch (error) {
            const extra = error.status === 409
              ? btn("Tải phiên bản mới", "button button-secondary button-sm", () => openAdminSubmission(row.id))
              : null;
            const msg = error.status === 409
              ? "Tin đã thay đổi phiên bản. Lý do bạn nhập vẫn được giữ lại — hãy tải phiên bản mới trước khi thao tác tiếp."
              : error.message;
            renderErrorBox(errBox, { message: msg }, extra);
          } finally {
            btnRow.querySelectorAll("button").forEach((x) => { x.disabled = false; });
          }
        });
        btnRow.append(b);
      });
      actionPanel.append(btnRow, errBox);
    }
    pane.append(actionPanel);

    const pickHandler = actions.includes("mark_duplicate")
      ? (ref) => {
          adminDuplicateTarget = ref;
          const dupEl = pane.querySelector("#duplicateTarget");
          if (dupEl) {
            dupEl.value = ref;
            dupEl._syncCustom?.();
          }
          syncPickedCandidate(pane, ref);
        }
      : null;

    pane.append(renderComparisonSection(row.analysis, row.content, {
      defaultOpenFirst: true,
      pickedRef: adminDuplicateTarget,
      onPickDuplicate: pickHandler
    }));

    const contentCard = make("section", "wf-content-card");
    contentCard.append(make("h3", "", "Toàn bộ nội dung tin gửi"), renderReadableContent(row.content));
    pane.append(contentCard);
    pane.append(renderTimeline(row.timeline));

    const tech = make("details", "details-tech");
    tech.append(
      make("summary", "", "Mã đối chiếu kỹ thuật"),
      make("div", "details-tech-body", `submission_id: ${row.id} · version: ${row.version}${row.duplicate_of ? ` · duplicate_of: ${row.duplicate_of}` : ""}`)
    );
    pane.append(tech);
  }

  function syncPickedCandidate(pane, ref) {
    pane.querySelectorAll(".wf-candidate-card").forEach((card) => {
      card.classList.toggle("is-picked", Boolean(ref) && card.dataset.ref === ref);
    });
    pane.querySelectorAll("[data-pick-ref]").forEach((b) => {
      const active = Boolean(ref) && b.dataset.pickRef === ref;
      b.textContent = active ? "Đang chọn làm tin trùng" : "Chọn làm tin trùng";
      b.className = `button ${active ? "button-warn" : "button-secondary"} button-sm`;
    });
  }

  function renderPublishedActiveFilters() {
    const bar = context?.root?.querySelector("#wfPubActiveFilters");
    if (!bar) return;
    bar.replaceChildren();
    const defs = [
      ["q", "Từ khóa", publishedFilters.q],
      ["location", "Địa điểm", publishedFilters.location]
    ].filter(([, , val]) => Boolean(val));
    if (!defs.length) {
      bar.hidden = true;
      return;
    }
    bar.hidden = false;
    bar.append(make("span", "active-filters-label", "Đang lọc:"));
    defs.forEach(([key, label, value]) => {
      const chip = make("span", "filter-chip");
      chip.append(make("span", "filter-chip-text", `${label}: ${value}`));
      const rm = btn("×", "filter-chip-remove", () => {
        publishedFilters[key] = "";
        render(context);
      });
      rm.setAttribute("aria-label", `Bỏ lọc ${label}: ${value}`);
      chip.append(rm);
      bar.append(chip);
    });
    bar.append(btn("Xóa tất cả", "button button-quiet button-sm", () => {
      publishedFilters = { q: "", location: "" };
      render(context);
    }));
  }

  /* List loader shared by mine, publishedFeed & submissionQueue */
  async function loadList(append = false) {
    const requestSerial = ++listRequestSerial;
    const { root, route } = context;
    const list = root.querySelector("#workflowList");
    const errHost = root.querySelector("#workflowError");
    const nextBtn = root.querySelector("#workflowNext");
    if (!list) return;
    if (route === "publishedFeed") renderPublishedActiveFilters();
    if (!append) {
      listCursor = null;
      loadedItems = [];
      if (route === "submissionQueue") {
        S().showNotice(list, "loading", "Đang tải danh sách", "Đang lấy dữ liệu từ máy chủ.");
      } else {
        S().renderSkeletons(list, 3);
      }
    }
    list.setAttribute("aria-busy", "true");
    if (nextBtn) nextBtn.disabled = true;

    try {
      const endpoint = route === "publishedFeed"
        ? "/api/published-jobs"
        : route === "submissionQueue"
          ? "/api/admin/submissions"
          : "/api/submissions";
      const params = new URLSearchParams({ limit: route === "submissionQueue" ? "30" : "20" });
      if (route === "submissionQueue") params.set("status", queueFilter);
      if (route === "mine" && mineStatusFilter) params.set("status", mineStatusFilter);
      if (route === "publishedFeed") {
        for (const [key, value] of Object.entries(publishedFilters)) {
          if (value) params.set(key, value);
        }
      }
      if (listCursor) params.set("after", listCursor);

      const data = await context.api(`${endpoint}?${params}`);
      if (requestSerial !== listRequestSerial || !list.isConnected) return;
      const items = Array.isArray(data?.items) ? data.items : [];
      loadedItems = append ? [...loadedItems, ...items] : items;
      listCursor = data?.next_cursor || null;

      if (!append) list.replaceChildren();
      if (!loadedItems.length) {
        if (route === "publishedFeed") {
          const box = make("div", "state-card state-empty");
          const marker = make("span", "state-marker");
          marker.append(icon("search", 16));
          const copy = make("div", "state-copy");
          copy.append(
            make("h3", "", "Chưa có tin mới phù hợp"),
            make("p", "", "Bạn có thể đổi từ khóa, địa điểm hoặc khám phá kho tin tham khảo. Tin mới sẽ hiển thị sau khi được duyệt và công bố.")
          );
          const acts = make("div", "state-actions");
          if (publishedFilters.q || publishedFilters.location) {
            acts.append(btn("Xóa bộ lọc", "button button-secondary button-sm", () => {
              publishedFilters = { q: "", location: "" };
              render(context);
            }));
          }
          acts.append(btn("Khám phá tin tham khảo", "button button-secondary button-sm", () => S().setRoute("discover")));
          if (context.user) acts.append(btn("Gửi tin tuyển dụng", "button button-primary button-sm", () => S().setRoute("mine")));
          else acts.append(btn("Đăng nhập để gửi tin", "button button-primary button-sm", () => S().openLogin()));
          box.append(marker, copy, acts);
          list.replaceChildren(box);
        } else if (route === "mine") {
          if (mineStatusFilter) {
            const stLabel = STATUS_META[mineStatusFilter]?.label || mineStatusFilter;
            S().showNotice(
              list,
              "empty",
              `Không có tin ở trạng thái “${stLabel}”`,
              "Chọn trạng thái khác hoặc xem toàn bộ danh sách tin của bạn.",
              () => {
                mineStatusFilter = "";
                if (typeof context.onMineStatusChange === "function") context.onMineStatusChange("");
                if (summaryData) renderSummary(context.root.querySelector("#wfSummaryHost"));
                loadList(false);
              },
              "Xem tất cả tin"
            );
          } else {
            S().showNotice(
              list,
              "empty",
              "Bạn chưa gửi tin nào",
              "Tạo bản nháp đầu tiên để lưu trữ hoặc gửi kiểm tra.",
              () => editor(null),
              "Soạn tin mới"
            );
          }
        } else {
          S().showNotice(list, "empty", "Hàng chờ trống ở trạng thái này", "Thử chọn trạng thái khác trong bộ lọc hoặc nhấn vào thanh thống kê phía trên.");
        }
      } else {
        items.forEach((item) => {
          list.append(route === "submissionQueue" ? queueCard(item) : userOrPublicCard(item, route === "publishedFeed"));
        });
      }

      if (errHost) errHost.replaceChildren();
      if (nextBtn) nextBtn.hidden = !listCursor;
      updateListCountLabel();
    } catch (error) {
      if (errHost) renderErrorBox(errHost, error, btn("Thử lại", "button button-secondary button-sm", () => loadList(append)));
      if (!append) list.replaceChildren();
    } finally {
      list.setAttribute("aria-busy", "false");
      if (nextBtn) nextBtn.disabled = false;
    }
  }

  function queueCard(r) {
    const item = make("button", `wf-queue-item${String(selectedAdminId) === String(r.id) ? " is-selected" : ""}`);
    item.type = "button";
    item.dataset.id = String(r.id);
    const top = make("div", "wf-detail-head-meta");
    top.style.marginBottom = "0";
    top.append(statusBadge(r.status), make("span", "wf-meta-pill", `v${r.version}`));
    item.append(
      top,
      make("span", "wf-queue-item-title", r.content?.job_title || "Bản nháp chưa có tiêu đề"),
      make("span", "wf-queue-item-sub", r.content?.company_name || "Chưa có tên công ty")
    );
    const meta = make("span", "wf-queue-item-meta");
    meta.append(
      make("span", "", `@${S().valueText(r.owner_username)}`),
      make("span", "", S().safeDate(r.updated_at))
    );
    if (r.analysis && Array.isArray(r.analysis.candidates)) {
      meta.append(make("span", "", `${r.analysis.candidates.length} tin tương tự`));
    }
    item.append(meta);
    item.addEventListener("click", () => openAdminSubmission(r.id));
    return item;
  }

  function userOrPublicCard(r, publicOnly) {
    const card = make("article", "wf-card");
    const top = make("div", "wf-card-top");
    const avatar = make("span", "company-avatar", S().companyInitials(r.content?.company_name));
    avatar.setAttribute("aria-hidden", "true");
    const titleWrap = make("div", "wf-card-title-wrap");
    titleWrap.append(
      btn(r.content?.job_title || "Bản nháp chưa có tiêu đề", "job-title-button", () => detail(r.id, publicOnly)),
      make("p", "job-company", r.content?.company_name || "Chưa rõ doanh nghiệp")
    );
    top.append(avatar, titleWrap);
    if (publicOnly) {
      const okTag = make("span", "tag tag-source-pub");
      okTag.append(icon("check", 12), make("span", "", "Đã được duyệt"));
      top.append(okTag);
    } else {
      top.append(statusBadge(r.status));
    }
    card.append(top);

    const meta = make("div", "wf-card-meta");
    const locItem = make("span", "wf-card-meta-item");
    locItem.append(icon("mapPin", 14), make("span", "", r.content?.location || "Chưa ghi địa điểm"));
    meta.append(locItem);
    if (r.content?.salary) {
      const salFmt = S().formatSalaryDisplay(r.content.salary);
      const salItem = make("span", "wf-card-meta-item");
      salItem.append(icon("wallet", 14), make("span", "", salFmt.text));
      if (salFmt.title) salItem.title = `Dữ liệu gốc: ${salFmt.title}`;
      meta.append(salItem);
    }
    const yearItem = make("span", "wf-card-meta-item");
    yearItem.append(icon("calendar", 14), make("span", "", r.content?.year ? `Năm ${r.content.year}` : "Chưa rõ năm"));
    meta.append(yearItem);
    if (r.content?.job_industry) meta.append(make("span", "tag", r.content.job_industry));
    card.append(meta);

    if (!publicOnly && r.status === "needs_changes") {
      const ev = latestReason(r, ["request_changes"]);
      const box = make("div", "wf-callout wf-callout-warn");
      box.append(
        make("strong", "", "Cần bổ sung nội dung"),
        make("span", "", ev?.reason || "Nhân sự yêu cầu cập nhật thêm thông tin trước khi gửi lại.")
      );
      card.append(box);
    }

    const footer = make("div", "wf-card-footer");
    const footMeta = publicOnly
      ? `Công bố: ${S().safeDate(r.published_at)} · Nội dung do người dùng gửi`
      : `Cập nhật: ${S().safeDate(r.updated_at)}${r.analysis && Array.isArray(r.analysis.candidates) ? ` · ${r.analysis.candidates.length} tin tương tự` : ""}`;
    footer.append(make("span", "field-hint", footMeta));
    const fActions = make("div", "wf-callout-actions");
    if (!publicOnly && r.status === "needs_changes") {
      fActions.append(btn("Sửa và gửi lại", "button button-primary button-sm", () => editor(r)));
    }
    fActions.append(btn("Xem chi tiết", "button button-secondary button-sm", () => detail(r.id, publicOnly)));
    footer.append(fActions);
    card.append(footer);
    return card;
  }

  /* Route entry point */
  async function render(ctx) {
    context = ctx;
    const { root, route } = ctx;
    if (route === "publishedFeed") {
      S().openDiscoverWithFilters({ source: "published", ...(publishedFilters.q ? { q: publishedFilters.q } : {}), ...(publishedFilters.location ? { location: publishedFilters.location } : {}) });
      return;
    }
    root.replaceChildren();

    if (route === "mine") {
      mineStatusFilter = typeof ctx.initialMineStatus === "string" ? ctx.initialMineStatus : "";
    }
    if (route === "submissionQueue") {
      queueFilter = ctx.user?.role === "publisher" ? "approved" : "submitted";
      selectedAdminId = null;
      selectedAdminRow = null;
      adminReasonDraft = "";
      adminDuplicateTarget = "";
      adminChartOpen = false;
    }

    if (route === "publishedFeed" && ctx.renderSourceSwitcher) {
      const switchWrap = make("div", "hero-top-row");
      switchWrap.style.marginBottom = "12px";
      switchWrap.append(ctx.renderSourceSwitcher("publishedFeed"));
      root.append(switchWrap);
    }

    const head = make("section", `wf-page-head${route === "submissionQueue" ? " wf-page-head-compact" : ""}`);
    const copy = make("div", "wf-page-head-copy");
    if (route === "submissionQueue") {
      copy.append(
        make("p", "eyebrow", "HÀNG CHỜ TIẾP NHẬN"),
        make("h1", "", "Tiếp nhận và duyệt tin mới"),
        make("p", "page-description", "Tách biệt khỏi rà soát cặp nghi trùng bộ dữ liệu Tinix 2022–2026. Reviewer rà soát/duyệt, Publisher thực hiện công bố hoặc ngừng công bố.")
      );
    } else if (route === "publishedFeed") {
      copy.append(
        make("p", "eyebrow", "TIN DO NGƯỜI DÙNG GỬI"),
        make("h1", "", "Tin mới đăng"),
        make("p", "page-description", "Các vị trí do người dùng gửi và đã được duyệt hiển thị. Hệ thống chưa xác minh doanh nghiệp hoặc tình trạng còn tuyển.")
      );
    } else {
      copy.append(
        make("p", "eyebrow", "QUẢN LÝ TIN TUYỂN DỤNG"),
        make("h1", "", "Tin của tôi"),
        make("p", "page-description", "Lưu bản nháp, gửi tin tuyển dụng và theo dõi trạng thái duyệt.")
      );
    }
    head.append(copy);
    const headActions = make("div", "wf-page-head-actions");
    if (route === "mine") headActions.append(btn("+ Soạn tin mới", "button button-primary", () => editor(null)));
    if (route === "publishedFeed" && ctx.user) headActions.append(btn("+ Gửi tin để kiểm tra", "button button-primary", () => S().setRoute("mine")));
    if (headActions.children.length) head.append(headActions);
    root.append(head);

    if (route === "publishedFeed") {
      const form = make("form", "consumer-search wf-pub-search");
      form.setAttribute("role", "search");
      const fields = make("div", "consumer-search-primary");

      const qGroup = make("div", "search-input-group");
      const qLabel = make("label", "search-input-label", "Vị trí hoặc tên công ty");
      qLabel.htmlFor = "pubQuery";
      const qWrap = make("div", "input-with-icon");
      qWrap.append(icon("search", 16));
      const query = document.createElement("input");
      query.type = "search";
      query.id = "pubQuery";
      query.maxLength = 80;
      query.placeholder = "Bạn quan tâm công việc gì?";
      query.value = publishedFilters.q;
      qWrap.append(query);
      qGroup.append(qLabel, qWrap);

      const lGroup = make("div", "search-input-group");
      const lLabel = make("label", "search-input-label", "Địa điểm");
      lLabel.htmlFor = "pubLocation";
      const lWrap = make("div", "input-with-icon");
      lWrap.append(icon("mapPin", 16));
      const loc = document.createElement("input");
      loc.type = "search";
      loc.id = "pubLocation";
      loc.maxLength = 80;
      loc.placeholder = "Tỉnh, thành phố";
      loc.value = publishedFilters.location;
      lWrap.append(loc);
      lGroup.append(lLabel, lWrap);

      const submit = make("button", "button button-primary", "Tìm công việc");
      submit.type = "submit";
      fields.append(qGroup, lGroup, submit);
      form.append(fields);
      form.addEventListener("submit", (event) => {
        event.preventDefault();
        publishedFilters = { q: query.value.trim(), location: loc.value.trim() };
        loadList(false);
      });
      root.append(form);

      const activeBar = make("div", "active-filters-bar");
      activeBar.id = "wfPubActiveFilters";
      activeBar.hidden = true;
      root.append(activeBar);
    }

    const summaryHost = make("div", "");
    summaryHost.id = "wfSummaryHost";
    root.append(summaryHost);

    const errHost = make("div", "");
    errHost.id = "workflowError";
    root.append(errHost);

    const nextBtn = btn("Xem thêm", "button button-secondary", () => loadList(true));
    nextBtn.id = "workflowNext";
    nextBtn.hidden = true;

    if (route === "submissionQueue") {
      const layout = make("div", "wf-admin-layout");
      const queuePane = make("section", "wf-queue-pane");
      queuePane.setAttribute("aria-label", "Hàng chờ tin mới");
      const filterWrap = make("div", "wf-queue-filter");
      const filterLab = make("label", "wf-field-label", "Lọc theo trạng thái");
      filterLab.htmlFor = "submissionStatus";
      const select = document.createElement("select");
      select.id = "submissionStatus";
      ["submitted", "under_review", "needs_changes", "approved", "published", "duplicate", "rejected", "archived", "all"].forEach((s) => {
        select.append(new Option(s === "all" ? "Tất cả (trừ nháp/đã rút)" : STATUS_META[s].label, s));
      });
      select.value = queueFilter;
      select.addEventListener("change", () => applyQueueFilter(select.value));
      const countEl = make("span", "wf-list-count", "");
      countEl.id = "wfListCount";
      filterWrap.append(filterLab, select, countEl);
      S().enhanceSelect(select, { minMenuWidth: 240 });

      const list = make("div", "wf-queue-items");
      list.id = "workflowList";
      list.setAttribute("aria-live", "polite");
      queuePane.append(filterWrap, list, nextBtn);

      const workPane = make("section", "wf-work-pane");
      workPane.id = "wfWorkPane";
      workPane.setAttribute("aria-label", "Chi tiết và xử lý tin");
      workPane.append(make("div", "wf-work-placeholder", "Chọn một tin ở hàng chờ bên trái để xem đối chiếu và xử lý."));

      layout.append(queuePane, workPane);
      root.append(layout);
    } else {
      const toolbar = make("div", "wf-list-toolbar");
      const countEl = make("span", "wf-list-count", "");
      countEl.id = "wfListCount";
      toolbar.append(countEl);
      const list = make("div", "wf-list");
      list.id = "workflowList";
      list.setAttribute("aria-live", "polite");
      const pager = make("div", "pagination-row");
      pager.append(nextBtn);
      root.append(toolbar, list, pager);
    }

    await refreshSummary();
    await loadList(false);
  }

  window.TinixWorkflow = {
    render,
    registration,
    openDetail: (id) => detail(id, false),
    openEditor: (row = null) => editor(row),
    setMineStatusFilter: (status) => { mineStatusFilter = status || ""; }
  };
})();
