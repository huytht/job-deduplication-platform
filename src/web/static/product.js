(() => {
  "use strict";

  const $ = (selector, root = document) => root.querySelector(selector);
  const app = $("#appContent");
  const nav = $("#primaryNav");
  const userArea = $("#userArea");
  const toastRegion = $("#toastRegion");
  const numberFormat = new Intl.NumberFormat("vi-VN");
  const SVG_NS = "http://www.w3.org/2000/svg";

  const SVG_PATHS = {
    search: ["circle:cx=11,cy=11,r=7", "path:d=m20 20-3.5-3.5"],
    mapPin: ["path:d=M20 10c0 5-8 12-8 12s-8-7-8-12a8 8 0 0 1 16 0Z", "circle:cx=12,cy=10,r=3"],
    briefcase: ["rect:x=3,y=7,width=18,height=13,rx=2", "path:d=M8 7V5a2 2 0 0 1 2-2h4a2 2 0 0 1 2 2v2M3 12h18"],
    building: ["rect:x=4,y=3,width=16,height=18,rx=2", "path:d=M9 8h1M14 8h1M9 12h1M14 12h1M9 16h6"],
    calendar: ["rect:x=3,y=5,width=18,height=16,rx=2", "path:d=M16 3v4M8 3v4M3 10h18"],
    wallet: ["path:d=M3 7a2 2 0 0 1 2-2h14v14H5a2 2 0 0 1-2-2V7Z", "path:d=M16 12h2"],
    bookmark: ["path:d=M6 4a2 2 0 0 1 2-2h8a2 2 0 0 1 2 2v18l-6-4-6 4V4Z"],
    bookmarkFill: ["path:d=M6 4a2 2 0 0 1 2-2h8a2 2 0 0 1 2 2v18l-6-4-6 4V4Z,fill=currentColor"],
    send: ["path:d=m22 2-7 20-4-9-9-4 20-7Z", "path:d=M22 2 11 13"],
    fileText: ["path:d=M14 2H6a2 2 0 0 0-2 2v16a2 2 0 0 0 2 2h12a2 2 0 0 0 2-2V8Z", "path:d=M14 2v6h6M8 13h8M8 17h6"],
    check: ["path:d=m5 12 5 5L20 7"],
    clock: ["circle:cx=12,cy=12,r=9", "path:d=M12 7v5l3 2"],
    alert: ["path:d=M12 9v4M12 17h.01", "path:d=M10.3 3.9 2.2 18a2 2 0 0 0 1.7 3h16.2a2 2 0 0 0 1.7-3L13.7 3.9a2 2 0 0 0-3.4 0Z"],
    xCircle: ["circle:cx=12,cy=12,r=9", "path:d=m9 9 6 6M15 9l-6 6"],
    sliders: ["path:d=M4 21v-7M4 10V3M12 21v-9M12 8V3M20 21v-5M20 12V3M2 14h4M10 8h4M18 16h4"],
    x: ["path:d=M18 6 6 18M6 6l12 12"],
    externalLink: ["path:d=M14 3h7v7M10 14 21 3", "path:d=M21 14v5a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2V5a2 2 0 0 1 2-2h5"],
    shield: ["path:d=M12 22s8-4 8-10V5l-8-3-8 3v7c0 6 8 10 8 10Z"],
    users: ["path:d=M16 21v-2a4 4 0 0 0-4-4H6a4 4 0 0 0-4 4v2", "circle:cx=9,cy=7,r=4", "path:d=M22 21v-2a4 4 0 0 0-3-3.9M16 3.1a4 4 0 0 1 0 7.8"],
    layers: ["path:d=m12 2 10 5-10 5L2 7l10-5Z", "path:d=m2 17 10 5 10-5M2 12l10 5 10-5"],
    info: ["circle:cx=12,cy=12,r=9", "path:d=M12 11v5M12 8h.01"],
    inbox: ["path:d=M22 12h-6l-2 3h-4l-2-3H2", "path:d=M5.5 5h13l3.5 7v6a2 2 0 0 1-2 2H4a2 2 0 0 1-2-2v-6l3.5-7Z"],
    archive: ["rect:x=3,y=4,width=18,height=5,rx=1", "path:d=M5 9v10a2 2 0 0 0 2 2h10a2 2 0 0 0 2-2V9M10 14h4"],
    copy: ["rect:x=9,y=9,width=12,height=12,rx=2", "path:d=M5 15H4a2 2 0 0 1-2-2V4a2 2 0 0 1 2-2h9a2 2 0 0 1 2 2v1"],
    arrowRight: ["path:d=M5 12h14M13 6l6 6-6 6"],
    arrowLeft: ["path:d=M19 12H5M11 6l-6 6 6 6"],
    refresh: ["path:d=M21 12a9 9 0 1 1-2.6-6.4L21 8", "path:d=M21 3v5h-5"],
    user: ["path:d=M19 21v-2a4 4 0 0 0-4-4H9a4 4 0 0 0-4 4v2", "circle:cx=12,cy=7,r=4"],
    lock: ["rect:x=5,y=11,width=14,height=10,rx=2", "path:d=M8 11V7a4 4 0 0 1 8 0v4"],
    logout: ["path:d=M9 21H5a2 2 0 0 1-2-2V5a2 2 0 0 1 2-2h4", "path:d=m16 17 5-5-5-5M21 12H9"],
    edit: ["path:d=M12 20h9", "path:d=M16.5 3.5a2.1 2.1 0 0 1 3 3L7 19l-4 1 1-4Z"],
    upload: ["path:d=M21 15v4a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2v-4", "path:d=m17 8-5-5-5 5M12 3v12"],
    graduation: ["path:d=m22 10-10-5-10 5 10 5 10-5Z", "path:d=M6 12v5c0 1.5 2.7 3 6 3s6-1.5 6-3v-5"],
    chevronDown: ["path:d=m6 9 6 6 6-6"],
    chevronLeft: ["path:d=m15 18-6-6 6-6"],
    chevronRight: ["path:d=m9 18 6-6-6-6"],
    barChart: ["path:d=M12 20V10M18 20V4M6 20v-4"],
    home: ["path:d=M3 10.5 12 3l9 7.5V20a1 1 0 0 1-1 1h-5v-6H9v6H4a1 1 0 0 1-1-1v-9.5Z"]
  };

  function svgIcon(name, size = 16) {
    const svg = document.createElementNS(SVG_NS, "svg");
    svg.setAttribute("viewBox", "0 0 24 24");
    svg.setAttribute("width", String(size));
    svg.setAttribute("height", String(size));
    svg.setAttribute("fill", "none");
    svg.setAttribute("stroke", "currentColor");
    svg.setAttribute("stroke-width", "1.85");
    svg.setAttribute("stroke-linecap", "round");
    svg.setAttribute("stroke-linejoin", "round");
    svg.setAttribute("aria-hidden", "true");
    svg.classList.add("svg-icon");
    const defs = SVG_PATHS[name] || SVG_PATHS.info;
    for (const def of defs) {
      const colonIdx = def.indexOf(":");
      const tag = def.slice(0, colonIdx);
      const attrStr = def.slice(colonIdx + 1);
      const node = document.createElementNS(SVG_NS, tag);
      for (const pair of attrStr.split(",")) {
        const eq = pair.indexOf("=");
        if (eq > 0) node.setAttribute(pair.slice(0, eq), pair.slice(eq + 1));
      }
      svg.append(node);
    }
    return svg;
  }

  const roleLabels = {
    viewer: "Người xem",
    reviewer: "Người rà soát",
    publisher: "Người xuất bản",
    admin: "Quản trị viên"
  };
  const roleIcons = {
    viewer: "user",
    reviewer: "check",
    publisher: "upload",
    admin: "shield"
  };
  const staffRoles = new Set(["reviewer", "publisher", "admin"]);
  const reviewLabels = {
    pending: "Chờ rà soát",
    merged: "Đã gộp",
    kept_separate: "Giữ riêng",
    uncertain: "Chưa chắc"
  };
  const reviewIcons = {
    pending: "clock",
    merged: "check",
    kept_separate: "layers",
    uncertain: "alert"
  };
  const fieldLabels = {
    company_name: "Tên công ty",
    job_title: "Vị trí tuyển dụng",
    year: "Năm đăng",
    job_industry: "Ngành nghề",
    location: "Địa điểm",
    experience_level: "Kinh nghiệm",
    salary: "Mức lương",
    job_description: "Mô tả công việc",
    requirements: "Yêu cầu ứng viên",
    username: "Tên đăng nhập",
    display_name: "Tên hiển thị",
    password: "Mật khẩu",
    current_password: "Mật khẩu hiện tại",
    new_password: "Mật khẩu mới",
    reason: "Lý do xử lý",
    duplicate_of: "Tin đối chiếu"
  };
  const searchModeLabels = {
    bm25: "Phù hợp nhất trong tiêu đề",
    title_terms: "Đủ từ trong tiêu đề",
    contains: "Tìm trong toàn bộ nội dung"
  };
  const sourceLabels = {
    all: "Tất cả nguồn",
    published: "Tin đã công bố",
    historical: "Tin tham khảo"
  };
  const dialogFocusReturn = new Map();
  const savingIds = new Set();

  const emptyJobFilters = () => ({
    source: "all", q: "", location: "", company: "", industry: "", year: "",
    salary_band: "", experience_band: "", education: "", representative_only: ""
  });
  const advancedFilterDefs = [
    ["salary_band", "Mức lương", "jobSalary", "Tất cả mức lương"],
    ["experience_band", "Kinh nghiệm", "jobExperience", "Tất cả kinh nghiệm"],
    ["education", "Học vấn", "jobEducation", "Tất cả học vấn"]
  ];

  const state = {
    user: null,
    csrfToken: null,
    route: "discover",
    returnToRoute: null,
    insightsYear: "",
    mineStatusFilter: "",
    savedIds: new Set(),
    filters: emptyJobFilters(),
    searchMode: "contains",
    searchModeSelected: false,
    industryCounts: {},
    advancedFiltersAvailable: false,
    advancedFilterOptions: {},
    titleIndexAvailable: false,
    bm25Available: false,
    industries: [],
    locations: [],
    years: [],
    page: 1,
    pageSize: 20,
    pageCursors: { 1: null },
    knownMaxPage: 1,
    hasMoreAfterKnown: false,
    exactTotal: null,
    nextCursor: null,
    jobs: [],
    jobsLoading: false,
    jobsRequestId: 0,
    filterRequestId: 0,
    openJobRequestId: 0,
    runs: [],
    pairs: [],
    pairsLoading: false,
    pairFilters: { run_id: "tinix-m1-606878", algorithm: "all", review: "pending", company: "", cross: false },
    selectedPairId: null,
    selectedPair: null,
    stats: null,
    openJobId: null,
    openJobKey: null
  };

  function isAdminPath() {
    return location.pathname === "/admin";
  }

  function isStaff(user = state.user) {
    return Boolean(user && staffRoles.has(user.role));
  }

  function make(tag, className, text) {
    const node = document.createElement(tag);
    if (className) node.className = className;
    if (text instanceof Node) node.append(text);
    else if (text !== undefined && text !== null) node.textContent = String(text);
    return node;
  }

  function button(label, className = "button button-secondary", action = null) {
    const node = make("button", className, label);
    node.type = "button";
    if (action) node.addEventListener("click", action);
    return node;
  }

  function valueText(value, fallback = "Chưa có thông tin") {
    if (value === null || value === undefined || value === "") return fallback;
    if (Array.isArray(value)) return value.map((part) => String(part ?? "")).filter(Boolean).join(", ") || fallback;
    if (typeof value === "object") {
      return Object.entries(value).map(([key, part]) => `${key}: ${String(part ?? "")}`).join(" · ") || fallback;
    }
    return String(value);
  }

  function normalizeSource(value) {
    return ["all", "published", "historical"].includes(value) ? value : "all";
  }

  function jobIdentity(item, sourceHint = null) {
    if (item && typeof item === "object") {
      const rawJobId = item.job_id !== undefined && item.job_id !== null && item.job_id !== "" ? String(item.job_id) : "";
      const rawId = item.id !== undefined && item.id !== null && item.id !== "" ? String(item.id) : "";
      const isPub = item.source === "published" || sourceHint === "published" || rawJobId.startsWith("published:") || rawId.startsWith("published:");
      const source = isPub ? "published" : "historical";
      const bareId = rawId.startsWith("published:") ? rawId.slice(10) : rawId;
      const bareKeyId = rawJobId.startsWith("published:") ? rawJobId.slice(10) : rawJobId;
      const id = bareId || bareKeyId;
      const saveKey = rawJobId || (source === "published" ? (id ? `published:${id}` : "") : id);
      const available = item.available !== false;
      return { source, id, saveKey, available };
    }
    const raw = item === undefined || item === null ? "" : String(item);
    const isPub = sourceHint === "published" || raw.startsWith("published:");
    const source = isPub ? "published" : "historical";
    const id = raw.startsWith("published:") ? raw.slice(10) : raw;
    const saveKey = source === "published" ? (id ? `published:${id}` : "") : id;
    return { source, id, saveKey, available: true };
  }

  function effectiveSearchMode(source = state.filters.source) {
    const src = normalizeSource(source);
    if (src === "published") {
      return state.searchMode === "contains" ? "contains" : "title_terms";
    }
    if (state.searchMode === "bm25" && !state.bm25Available) {
      return state.titleIndexAvailable ? "title_terms" : "contains";
    }
    if (state.searchMode === "title_terms" && !state.titleIndexAvailable) {
      return "contains";
    }
    return state.searchMode || "contains";
  }

  function readableText(value) {
    const source = valueText(value, "");
    if (!source) return source;
    const normalizedSource = source.replace(/&(\d{2,});/g, "&#$1;");
    const hasMarkup = /<\/?[a-z][^>]*>/i.test(source);
    const hasEntity = /&(?:#\d+|#x[a-f0-9]+|\d{2,}|[a-z][a-z0-9]+);/i.test(source);
    if (!hasMarkup && !hasEntity) return source;
    const parsed = new DOMParser().parseFromString(normalizedSource, "text/html");
    parsed.querySelectorAll("script,style,template,noscript").forEach((node) => node.remove());
    parsed.querySelectorAll("br").forEach((node) => node.replaceWith("\n"));
    parsed.querySelectorAll("p,li,h1,h2,h3,div,tr").forEach((node) => node.append("\n"));
    return (parsed.body.textContent || "")
      .replace(/\u00a0/g, " ")
      .replace(/[\t ]+\n/g, "\n")
      .replace(/\n{3,}/g, "\n\n")
      .trim();
  }

  const DIFF_TOKEN_RE = /(?:\.[a-zA-Z][\p{L}\p{N}]*|[\p{L}\p{N}]+(?:[.,]\d+)*(?:[-–—]\d+(?:[.,]\d+)*)?(?:[+#]+|\.[a-zA-Z]+)*|[%$€₫])/gu;

  function truncateAtWordBoundary(text, limit) {
    if (text.length <= limit) return { text, truncated: false };
    let cut = limit;
    const ws = text.lastIndexOf(" ", limit);
    if (ws > limit * 0.7) cut = ws;
    return { text: text.slice(0, cut), truncated: true };
  }

  function tokenizeForDiff(text) {
    const tokens = [];
    DIFF_TOKEN_RE.lastIndex = 0;
    let m;
    while ((m = DIFF_TOKEN_RE.exec(text)) !== null) {
      const raw = m[0];
      const key = raw
        .normalize("NFC")
        .toLocaleLowerCase("vi-VN")
        .replace(/(\d)[–—](\d)/g, "$1-$2");
      tokens.push({ start: m.index, end: m.index + raw.length, raw, key });
    }
    return tokens;
  }

  function appendTextDifference(parent, currentValue, otherValue, limit = 1200) {
    const curFull = String(currentValue ?? "").normalize("NFC");
    const othFull = String(otherValue ?? "").normalize("NFC");
    if (!curFull) {
      parent.textContent = "";
      return;
    }
    const { text: current, truncated } = truncateAtWordBoundary(curFull, limit);
    const other = othFull.slice(0, Math.max(limit * 2, 2400));

    const tokA = tokenizeForDiff(current);
    const tokB = tokenizeForDiff(other);

    if (!tokA.length) {
      const plain = current.trim();
      const otherTrim = other.trim();
      if (plain && plain !== otherTrim) {
        parent.append(make("mark", "text-diff", current));
      } else {
        parent.textContent = current;
      }
      if (truncated) parent.append(document.createTextNode("…"));
      return;
    }

    let p = 0;
    const minLen = Math.min(tokA.length, tokB.length);
    while (p < minLen && tokA[p].key === tokB[p].key) p += 1;

    let s = 0;
    while (
      s < tokA.length - p &&
      s < tokB.length - p &&
      tokA[tokA.length - 1 - s].key === tokB[tokB.length - 1 - s].key
    ) s += 1;

    const changed = new Uint8Array(tokA.length);
    const midStart = p;
    const midEndA = tokA.length - s;
    const midEndB = tokB.length - s;
    const nA = midEndA - midStart;
    const nB = midEndB - midStart;

    if (nA > 0) {
      if (nB === 0) {
        for (let i = midStart; i < midEndA; i += 1) changed[i] = 1;
      } else if (nA * nB <= 160000) {
        const cols = nB + 1;
        const dp = new Uint16Array((nA + 1) * cols);
        for (let i = nA - 1; i >= 0; i -= 1) {
          const kA = tokA[midStart + i].key;
          const row = i * cols;
          const nextRow = (i + 1) * cols;
          for (let j = nB - 1; j >= 0; j -= 1) {
            if (kA === tokB[midStart + j].key) {
              dp[row + j] = dp[nextRow + j + 1] + 1;
            } else {
              const down = dp[nextRow + j];
              const right = dp[row + j + 1];
              dp[row + j] = down >= right ? down : right;
            }
          }
        }
        let i = 0;
        let j = 0;
        while (i < nA && j < nB) {
          if (tokA[midStart + i].key === tokB[midStart + j].key) {
            i += 1;
            j += 1;
          } else if (dp[(i + 1) * cols + j] >= dp[i * cols + j + 1]) {
            changed[midStart + i] = 1;
            i += 1;
          } else {
            j += 1;
          }
        }
        while (i < nA) {
          changed[midStart + i] = 1;
          i += 1;
        }
      } else {
        const countsB = new Map();
        for (let j = midStart; j < midEndB; j += 1) {
          const k = tokB[j].key;
          countsB.set(k, (countsB.get(k) || 0) + 1);
        }
        for (let i = midStart; i < midEndA; i += 1) {
          const k = tokA[i].key;
          const rem = countsB.get(k) || 0;
          if (rem > 0) countsB.set(k, rem - 1);
          else changed[i] = 1;
        }
      }
    }

    let cursor = 0;
    let i = 0;
    while (i < tokA.length) {
      if (!changed[i]) {
        i += 1;
        continue;
      }
      const startTok = tokA[i];
      let endIdx = i;
      while (endIdx + 1 < tokA.length && changed[endIdx + 1]) {
        const gap = current.slice(tokA[endIdx].end, tokA[endIdx + 1].start);
        if (gap.includes("\n")) break;
        endIdx += 1;
      }
      const endTok = tokA[endIdx];
      if (startTok.start > cursor) {
        parent.append(document.createTextNode(current.slice(cursor, startTok.start)));
      }
      parent.append(make("mark", "text-diff", current.slice(startTok.start, endTok.end)));
      cursor = endTok.end;
      i = endIdx + 1;
    }
    if (cursor < current.length) {
      parent.append(document.createTextNode(current.slice(cursor)));
    }
    if (truncated) parent.append(document.createTextNode("…"));
  }

  function formatCount(value) {
    const parsed = Number(value);
    return Number.isFinite(parsed) ? numberFormat.format(parsed) : "—";
  }

  const SALARY_PERIOD_LABELS = {
    MONTH: "/tháng",
    YEAR: "/năm",
    DAY: "/ngày",
    HOUR: "/giờ",
    WEEK: "/tuần"
  };
  const SALARY_CURRENCY_LABELS = {
    VND: "VND",
    "VNĐ": "VND",
    USD: "USD",
    EUR: "EUR"
  };

  function formatSalaryDisplay(raw) {
    const source = String(raw ?? "").trim().replace(/\s+/g, " ");
    if (!source) return { text: "", title: "" };

    if (/^0\s+VN[DĐ]$/iu.test(source)) {
      return { text: "Chưa xác định", title: source, isPlaceholder: true };
    }

    let m = source.match(/^(\d{1,12})\s*[-–—]\s*(\d{1,12})\s+(VND|VNĐ|USD|EUR)\s+(MONTH|YEAR|DAY|HOUR|WEEK)$/i);
    if (m) {
      const n1 = Number(m[1]);
      const n2 = Number(m[2]);
      if (n1 > 0 && n2 > 0) {
        const cur = SALARY_CURRENCY_LABELS[m[3].toUpperCase()];
        const per = SALARY_PERIOD_LABELS[m[4].toUpperCase()];
        const text = `${formatCount(n1)} – ${formatCount(n2)} ${cur}${per}`;
        return { text, title: text !== source ? source : "" };
      }
      return { text: source, title: "" };
    }

    m = source.match(/^(\d{1,12})\s+(VND|VNĐ|USD|EUR)\s+(MONTH|YEAR|DAY|HOUR|WEEK)$/i);
    if (m) {
      const n = Number(m[1]);
      if (n > 0) {
        const cur = SALARY_CURRENCY_LABELS[m[2].toUpperCase()];
        const per = SALARY_PERIOD_LABELS[m[3].toUpperCase()];
        const text = `${formatCount(n)} ${cur}${per}`;
        return { text, title: text !== source ? source : "" };
      }
      return { text: source, title: "" };
    }

    m = source.match(/^(\d{4,12})\s*[-–—]\s*(\d{4,12})\s+(VND|VNĐ|USD|EUR)$/i);
    if (m) {
      const n1 = Number(m[1]);
      const n2 = Number(m[2]);
      if (n1 > 0 && n2 > 0) {
        const cur = SALARY_CURRENCY_LABELS[m[3].toUpperCase()];
        const text = `${formatCount(n1)} – ${formatCount(n2)} ${cur}`;
        return { text, title: text !== source ? source : "" };
      }
      return { text: source, title: "" };
    }

    m = source.match(/^(\d{4,12})\s+(VND|VNĐ|USD|EUR)$/i);
    if (m) {
      const n = Number(m[1]);
      if (n > 0) {
        const cur = SALARY_CURRENCY_LABELS[m[2].toUpperCase()];
        const text = `${formatCount(n)} ${cur}`;
        return { text, title: text !== source ? source : "" };
      }
      return { text: source, title: "" };
    }

    return { text: source, title: "" };
  }

  function _parseSalaryNumber(rawNum, isMillion = false) {
    const s = String(rawNum || "").trim();
    if (!s) return NaN;
    if (isMillion) {
      const normalized = s.replace(/\s+/g, "").replace(",", ".");
      const val = Number(normalized);
      return Number.isFinite(val) ? Math.round(val * 1000000) : NaN;
    }
    if (/^\d{1,3}(?:[.,]\d{3})+$/.test(s)) {
      return Number(s.replace(/[.,]/g, ""));
    }
    const val = Number(s.replace(/,/g, ""));
    return Number.isFinite(val) ? val : NaN;
  }

  function _parseStructuredSalary(raw) {
    const source = String(raw ?? "").normalize("NFC").trim().replace(/\s+/g, " ");
    if (!source) return { kind: "empty" };
    const lower = source.toLocaleLowerCase("vi-VN");
    if (["chưa cập nhật", "chưa xác định", "chưa công bố", "chưa rõ", "không", "none", "null", "n/a", "-"].includes(lower) || /^0\s+vn[dđ]$/iu.test(source)) {
      return { kind: "placeholder" };
    }
    if (["thỏa thuận", "thoả thuận", "thương lượng", "cạnh tranh"].includes(lower)) {
      return { kind: "negotiable" };
    }
    const periodMap = {
      month: "month", "tháng": "month", thang: "month",
      year: "year", "năm": "year", nam: "year",
      day: "day", "ngày": "day", ngay: "day",
      hour: "hour", "giờ": "hour", gio: "hour",
      week: "week", "tuần": "week", tuan: "week"
    };
    const mTrieuRange = source.match(/^(\d+(?:[.,]\d+)?)\s*(?:triệu|tr)?\s*[-–—]\s*(\d+(?:[.,]\d+)?)\s*(?:triệu|tr)(?:\s*(?:\/|\s)\s*(tháng|năm|ngày|giờ|tuần|month|year|day|hour|week))?$/iu);
    if (mTrieuRange) {
      const a = _parseSalaryNumber(mTrieuRange[1], true);
      const b = _parseSalaryNumber(mTrieuRange[2], true);
      const p = mTrieuRange[3] ? periodMap[mTrieuRange[3].toLocaleLowerCase("vi-VN")] : "";
      if (Number.isFinite(a) && Number.isFinite(b) && a > 0 && b > 0) {
        return { kind: "range", currency: "VND", period: p, min: Math.min(a, b), max: Math.max(a, b) };
      }
    }
    const mTrieuSingle = source.match(/^(\d+(?:[.,]\d+)?)\s*(?:triệu|tr)(?:\s*(?:\/|\s)\s*(tháng|năm|ngày|giờ|tuần|month|year|day|hour|week))?$/iu);
    if (mTrieuSingle) {
      const a = _parseSalaryNumber(mTrieuSingle[1], true);
      const p = mTrieuSingle[2] ? periodMap[mTrieuSingle[2].toLocaleLowerCase("vi-VN")] : "";
      if (Number.isFinite(a) && a > 0) {
        return { kind: "range", currency: "VND", period: p, min: a, max: a };
      }
    }
    const mStdRange = source.match(/^(\d[\d.,]*)\s*[-–—]\s*(\d[\d.,]*)\s*(VND|VNĐ|USD|EUR)(?:\s*(?:\/|\s)\s*(month|year|day|hour|week|tháng|năm|ngày|giờ|tuần))?$/iu);
    if (mStdRange) {
      const a = _parseSalaryNumber(mStdRange[1], false);
      const b = _parseSalaryNumber(mStdRange[2], false);
      const cur = mStdRange[3].toUpperCase() === "VNĐ" ? "VND" : mStdRange[3].toUpperCase();
      const rawPer = mStdRange[4] ? mStdRange[4].toLocaleLowerCase("vi-VN") : "";
      const p = rawPer ? periodMap[rawPer] : "";
      if (Number.isFinite(a) && Number.isFinite(b) && (a > 0 || b > 0) && b >= 0) {
        return { kind: "range", currency: cur, period: p, min: Math.min(a, b), max: Math.max(a, b) };
      }
    }
    const mStdSingle = source.match(/^(\d[\d.,]*)\s*(VND|VNĐ|USD|EUR)(?:\s*(?:\/|\s)\s*(month|year|day|hour|week|tháng|năm|ngày|giờ|tuần))?$/iu);
    if (mStdSingle) {
      const a = _parseSalaryNumber(mStdSingle[1], false);
      const cur = mStdSingle[2].toUpperCase() === "VNĐ" ? "VND" : mStdSingle[2].toUpperCase();
      const rawPer = mStdSingle[3] ? mStdSingle[3].toLocaleLowerCase("vi-VN") : "";
      const p = rawPer ? periodMap[rawPer] : "";
      if (Number.isFinite(a) && a > 0) {
        return { kind: "range", currency: cur, period: p, min: a, max: a };
      }
    }
    return { kind: "other", norm: lower };
  }

  function compareSalaryMeaning(leftRaw, rightRaw) {
    const left = _parseStructuredSalary(leftRaw);
    const right = _parseStructuredSalary(rightRaw);
    if (["empty", "placeholder"].includes(left.kind) || ["empty", "placeholder"].includes(right.kind)) {
      return "insufficient";
    }
    if (left.kind === "negotiable" || right.kind === "negotiable") {
      return left.kind === "negotiable" && right.kind === "negotiable" ? "same" : "insufficient";
    }
    if (left.kind === "range" && right.kind === "range") {
      if (left.currency !== right.currency) return "insufficient";
      if (left.period !== right.period) return "insufficient";
      if (!left.period || !right.period) {
        if (left.currency !== "VND") return "insufficient";
      }
      return left.min === right.min && left.max === right.max ? "same" : "different";
    }
    if (left.kind === "other" && right.kind === "other" && left.norm === right.norm) {
      return "same";
    }
    return "insufficient";
  }

  function safeDate(value) {
    if (!value) return "—";
    // Older MongoDB responses omitted the UTC offset. Never use the browser's zone.
    const source = typeof value === "string" ? value.trim() : value;
    if (source === "") return "—";
    const dateOnly = typeof source === "string" && /^\d{4}-\d{2}-\d{2}$/.test(source);
    const naiveTimestamp = typeof source === "string"
      && /^\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}(?:\.\d+)?$/.test(source);
    const date = new Date(naiveTimestamp ? `${source}Z` : source);
    return Number.isNaN(date.getTime())
      ? valueText(value)
      : new Intl.DateTimeFormat("vi-VN", dateOnly
        ? { dateStyle: "medium", timeZone: "UTC" }
        : { dateStyle: "medium", timeStyle: "short", timeZone: "Asia/Ho_Chi_Minh" }).format(date);
  }

  function foldAscii(word) {
    return String(word || "")
      .toLocaleLowerCase("vi-VN")
      .normalize("NFD")
      .replace(/[\u0300-\u036f]/g, "")
      .replace(/đ/g, "d");
  }

  function firstChars(word, count = 1) {
    return Array.from(String(word || "")).slice(0, count).join("");
  }

  function initials(name) {
    const raw = String(name || "").normalize("NFC");
    const stripped = raw.replace(/\([^)]*\)|\[[^\]]*]|\{[^}]*\}/g, " ");
    let tokens = stripped.match(/[\p{L}\p{N}]+/gu) || [];
    if (!tokens.length) tokens = raw.match(/[\p{L}\p{N}]+/gu) || [];
    if (!tokens.length) return "ND";
    if (tokens.length === 1) return firstChars(tokens[0], 2).toLocaleUpperCase("vi-VN");
    return (firstChars(tokens[tokens.length - 2], 1) + firstChars(tokens[tokens.length - 1], 1)).toLocaleUpperCase("vi-VN");
  }

  const COMPANY_LEGAL_PHRASES = [
    ["tong", "cong", "ty"],
    ["trach", "nhiem", "huu", "han"],
    ["van", "phong", "dai", "dien"],
    ["doanh", "nghiep", "tu", "nhan"],
    ["mot", "thanh", "vien"],
    ["hop", "tac", "xa"],
    ["cong", "ty"],
    ["co", "phan"],
    ["chi", "nhanh"],
    ["tap", "doan"],
    ["doanh", "nghiep"]
  ];

  const COMPANY_LEGAL_PREFIXES = new Set([
    "cty", "ct", "tnhh", "cp", "mtv", "tm", "dv", "sx", "xnk", "vpdd",
    "dntn", "htx", "cn", "jsc", "ltd", "llc", "inc", "corp", "co", "company"
  ]);

  const COMPANY_LEGAL_SUFFIXES = new Set([
    "tnhh", "cp", "mtv", "jsc", "ltd", "llc", "inc", "corp", "co", "company", "limited", "pte", "gmbh"
  ]);

  function companyInitials(name) {
    const raw = String(name || "").normalize("NFC");
    const stripped = raw.replace(/\([^)]*\)|\[[^\]]*]|\{[^}]*\}/g, " ");
    let tokens = stripped.match(/[\p{L}\p{N}]+/gu) || [];
    if (!tokens.length) tokens = raw.match(/[\p{L}\p{N}]+/gu) || [];
    if (!tokens.length) return "DN";

    const originalTokens = tokens.slice();
    let changed = true;
    while (changed && tokens.length > 1) {
      changed = false;
      const folded = tokens.map(foldAscii);
      for (const phrase of COMPANY_LEGAL_PHRASES) {
        if (tokens.length > phrase.length && phrase.every((word, idx) => folded[idx] === word)) {
          tokens = tokens.slice(phrase.length);
          changed = true;
          break;
        }
      }
      if (!changed && tokens.length > 1 && COMPANY_LEGAL_PREFIXES.has(folded[0])) {
        tokens = tokens.slice(1);
        changed = true;
      }
    }

    while (tokens.length > 1 && COMPANY_LEGAL_SUFFIXES.has(foldAscii(tokens[tokens.length - 1]))) {
      tokens = tokens.slice(0, -1);
    }

    const foldedRemaining = tokens.map(foldAscii);
    if (tokens.length < originalTokens.length && foldedRemaining.every((w) => COMPANY_LEGAL_PREFIXES.has(w) || COMPANY_LEGAL_SUFFIXES.has(w))) {
      tokens = originalTokens;
    }

    if (tokens.length === 1) return firstChars(tokens[0], 2).toLocaleUpperCase("vi-VN");
    return (firstChars(tokens[0], 1) + firstChars(tokens[1], 1)).toLocaleUpperCase("vi-VN");
  }

  function flagLabel(flag) {
    return ({
      industry_diff: "Khác ngành nghề",
      requirements_missing: "Thiếu yêu cầu ứng viên",
      requirements_empty: "Thiếu yêu cầu ứng viên",
      location_diff: "Khác địa điểm",
      experience_diff: "Khác kinh nghiệm khai báo",
      requirement_exp_years_diff: "Khác số năm kinh nghiệm trong yêu cầu",
      experience_unresolved: "Kinh nghiệm chưa phân giải",
      unresolved: "Kinh nghiệm chưa phân giải"
    })[flag] || valueText(flag);
  }

  function parseApiError(data, fallback = "Yêu cầu chưa hoàn tất. Vui lòng thử lại.") {
    const detail = data && typeof data === "object" ? (data.detail ?? data.message) : data;
    if (typeof detail === "string" && detail.trim()) {
      return { message: detail.trim(), fields: [] };
    }
    if (Array.isArray(detail)) {
      const fields = [];
      const parts = [];
      detail.forEach((item) => {
        if (!item || typeof item !== "object") {
          if (item) parts.push(String(item));
          return;
        }
        const loc = Array.isArray(item.loc) ? item.loc : [];
        const fieldKey = String(loc[loc.length - 1] || "");
        if (fieldKey && fieldKey !== "body" && !fields.includes(fieldKey)) fields.push(fieldKey);
        const label = fieldLabels[fieldKey] || fieldKey;
        const msg = item.msg ? String(item.msg) : "giá trị chưa hợp lệ";
        parts.push(label ? `${label}: ${msg}` : msg);
      });
      return { message: parts.join(" · ") || fallback, fields };
    }
    if (detail && typeof detail === "object") {
      const fields = Array.isArray(detail.fields) ? detail.fields.map(String) : [];
      const baseMsg = typeof detail.message === "string" && detail.message.trim()
        ? detail.message.trim()
        : fallback;
      if (fields.length) {
        const prettyFields = fields.map((f) => fieldLabels[f] || f).join(", ");
        return { message: `${baseMsg} (${prettyFields})`, fields };
      }
      return { message: baseMsg, fields };
    }
    return { message: fallback, fields: [] };
  }

  class ApiError extends Error {
    constructor(status, message, fields = []) {
      super(message);
      this.status = status;
      this.fields = fields;
    }
  }

  async function api(path, options = {}) {
    const reqOptions = { ...options };
    const headers = new Headers(reqOptions.headers || {});
    if (reqOptions.body !== undefined && !headers.has("Content-Type")) {
      headers.set("Content-Type", "application/json");
    }
    if (reqOptions.write) {
      if (state.csrfToken) headers.set("X-CSRF-Token", state.csrfToken);
      delete reqOptions.write;
    }
    let response;
    try {
      response = await fetch(path, { ...reqOptions, headers, credentials: "same-origin" });
    } catch (_error) {
      throw new ApiError(0, "Không kết nối được với máy chủ. Kiểm tra mạng rồi thử lại.");
    }
    const contentType = response.headers.get("content-type") || "";
    let data = null;
    if (contentType.includes("application/json")) {
      try { data = await response.json(); } catch (_error) { data = null; }
    } else if (!response.ok) {
      try { data = await response.text(); } catch (_error) { data = null; }
    }
    if (!response.ok) {
      const parsed = parseApiError(data);
      throw new ApiError(response.status, parsed.message, parsed.fields);
    }
    return data;
  }

  function parseHashRoute() {
    const raw = location.hash.replace(/^#/, "");
    const qIdx = raw.indexOf("?");
    if (qIdx < 0) return { route: raw, params: new URLSearchParams() };
    return { route: raw.slice(0, qIdx), params: new URLSearchParams(raw.slice(qIdx + 1)) };
  }

  function writeHash(route, params = null) {
    const qs = params instanceof URLSearchParams ? params.toString() : "";
    const target = `#${route}${qs ? `?${qs}` : ""}`;
    if (location.hash !== target) history.replaceState(null, "", target);
  }

  function applyDiscoverHashParams(params) {
    const next = emptyJobFilters();
    ["source", "q", "location", "company", "industry", "year", "salary_band", "experience_band", "education", "representative_only"].forEach((key) => {
      const val = params.get(key);
      if (val) next[key] = val;
    });
    next.source = normalizeSource(next.source);
    if (next.source === "published") {
      next.representative_only = "";
      next.education = "";
    }
    if (next.industry) next.industry = canonicalIndustry(next.industry);
    advancedFilterDefs.forEach(([key]) => {
      if (next[key] && !(state.advancedFilterOptions[key] || []).some((opt) => opt.value === next[key])) {
        next[key] = "";
      }
    });
    state.filters = next;
    resetPagination();
  }

  function discoverHashParams() {
    const params = new URLSearchParams();
    Object.entries(state.filters).forEach(([key, value]) => {
      if (!value) return;
      if (key === "source" && value === "all") return;
      params.set(key, String(value));
    });
    return params;
  }

  async function openDiscoverWithFilters(patch = {}) {
    const prevSource = normalizeSource(state.filters.source);
    const next = { ...emptyJobFilters(), ...patch };
    next.source = normalizeSource(next.source);
    if (next.source === "published") {
      next.representative_only = "";
      next.education = "";
    }
    state.filters = next;
    resetPagination();
    state.jobsRequestId += 1;
    if (next.source !== prevSource) {
      await loadJobFilters(next.source);
    }
    if (state.filters.industry) state.filters.industry = canonicalIndustry(state.filters.industry);
    advancedFilterDefs.forEach(([key]) => {
      if (state.filters[key] && !(state.advancedFilterOptions[key] || []).some((opt) => opt.value === state.filters[key])) {
        state.filters[key] = "";
      }
    });
    setRoute("discover", discoverHashParams());
  }

  async function redirectLegacyPublishedFeed(params = new URLSearchParams()) {
    const patch = { source: "published" };
    const q = params.get("q");
    const loc = params.get("location");
    if (q) patch.q = q;
    if (loc) patch.location = loc;
    await openDiscoverWithFilters(patch);
  }

  function openMineWithStatus(status = "") {
    state.mineStatusFilter = status || "";
    const params = new URLSearchParams();
    if (state.mineStatusFilter) params.set("status", state.mineStatusFilter);
    setRoute("mine", params);
  }

  function routeAllowed(route) {
    if (route === "publishedFeed" || route === "discover" || route === "insights") return true;
    if (route === "mine" || route === "saved" || route === "overview") return Boolean(state.user);
    if (route === "submissionQueue") return isStaff();
    if (route === "review") return ["reviewer", "admin"].includes(state.user?.role);
    if (route === "publish") return !state.demoWorkspace && ["publisher", "admin"].includes(state.user?.role);
    if (route === "admin") return state.user?.role === "admin";
    return false;
  }

  function defaultRoute() {
    if (isAdminPath()) return isStaff() ? "submissionQueue" : "discover";
    if (location.pathname === "/app" && state.user) return "overview";
    return "discover";
  }

  function setRoute(route, params = null) {
    if (route === "publishedFeed") {
      redirectLegacyPublishedFeed(params instanceof URLSearchParams ? params : new URLSearchParams());
      return;
    }
    if (!routeAllowed(route)) {
      if (!state.user) {
        state.returnToRoute = route;
        openLogin();
      } else {
        announce("Tài khoản hiện tại không có quyền truy cập khu vực này.", "error");
        const fallback = defaultRoute();
        if (state.route !== fallback) setRoute(fallback);
      }
      return;
    }
    state.route = route;
    let hashParams = params;
    if (!hashParams) {
      if (route === "insights" && state.insightsYear) {
        hashParams = new URLSearchParams({ year: String(state.insightsYear) });
      } else if (route === "mine" && state.mineStatusFilter) {
        hashParams = new URLSearchParams({ status: String(state.mineStatusFilter) });
      } else if (route === "discover") {
        const dp = discoverHashParams();
        if ([...dp.keys()].length) hashParams = dp;
      }
    }
    writeHash(route, hashParams);
    closeMobileNav();
    renderChrome();
    renderRoute();
  }

  const navItems = [
    { route: "discover", label: "Khám phá việc làm", icon: "search", group: "browse" },
    { route: "insights", label: "Thị trường việc làm", icon: "barChart", group: "browse" },
    { route: "overview", label: "Tổng quan", icon: "home", group: "personal", auth: true },
    { route: "saved", label: "Tin đã lưu", icon: "bookmark", group: "personal", auth: true },
    { route: "mine", label: "Tin của tôi", icon: "edit", group: "personal", auth: true },
    { route: "submissionQueue", label: "Hàng chờ tin mới", icon: "inbox", group: "review", roles: ["reviewer", "publisher", "admin"] },
    { route: "review", label: "Cặp nghi trùng (Tinix)", icon: "copy", group: "review", roles: ["reviewer", "admin"] },
    { route: "publish", label: "Xuất bản dữ liệu", icon: "upload", group: "manage", roles: ["publisher", "admin"] },
    { route: "admin", label: "Quản trị tài khoản", icon: "users", group: "manage", roles: ["admin"] }
  ];

  function renderFooter() {
    const footer = $("#siteFooter");
    if (!footer) return;
    footer.replaceChildren();
    if (isAdminPath()) return;

    const inner = make("div", "site-footer-inner");

    const brandCol = make("div", "footer-col");
    const brandRow = make("div", "footer-brand");
    const mark = make("span", "consumer-brand-mark", "V");
    mark.setAttribute("aria-hidden", "true");
    brandRow.append(mark, make("span", "", "Cổng Việc Làm"));
    brandCol.append(
      brandRow,
      make("p", "", "Tra cứu việc làm tham khảo (nguồn bộ dữ liệu Tinix 2022–2026) và chia sẻ tin tuyển dụng mới.")
    );

    const navCol = make("div", "footer-col");
    navCol.append(make("h3", "", "Khám phá"));
    const navList = make("ul", "footer-links");
    const addNavBtn = (label, route) => {
      const li = make("li", "");
      li.append(button(label, "footer-link", () => setRoute(route)));
      navList.append(li);
    };
    addNavBtn("Khám phá việc làm", "discover");
    addNavBtn("Thị trường việc làm", "insights");
    addNavBtn("Tổng quan của tôi", "overview");
    addNavBtn("Tin đã lưu", "saved");
    addNavBtn("Tin của tôi", "mine");
    navCol.append(navList);

    const guideCol = make("div", "footer-col");
    guideCol.append(make("h3", "", "Nguồn và hướng dẫn"));
    const guideList = make("ul", "footer-links");
    const addInfoBtn = (label, topic) => {
      const li = make("li", "");
      li.append(button(label, "footer-link", () => openInfoModal(topic)));
      guideList.append(li);
    };
    addInfoBtn("Phân biệt hai nguồn dữ liệu", "sources");
    addInfoBtn("Cách tìm kiếm theo từ khóa", "search");
    addInfoBtn("Quy trình gửi và duyệt tin", "workflow");
    if (isStaff()) {
      const adminLi = make("li", "");
      const adminLink = make("a", "footer-link", "Cổng nhân sự");
      adminLink.href = "/admin#submissionQueue";
      adminLink.append(svgIcon("externalLink", 13));
      adminLi.append(adminLink);
      guideList.append(adminLi);

      const resLi = make("li", "");
      const resLink = make("a", "footer-link", "Phân tích kỹ thuật");
      resLink.href = "/research";
      resLink.append(svgIcon("externalLink", 13));
      resLi.append(resLink);
      guideList.append(resLi);
    }
    guideCol.append(guideList);

    inner.append(brandCol, navCol, guideCol);

    const bottom = make("div", "footer-bottom");
    bottom.append(
      make("span", "", "Cổng Việc Làm · Dữ liệu tham khảo từ bộ dữ liệu Tinix (2022–2026), không thuộc tổ chức Tinix."),
      make("span", "", "Thông tin mang tính tham khảo, chưa hỗ trợ nộp hồ sơ trực tuyến.")
    );
    footer.append(inner, bottom);
  }

  function openInfoModal(topic = "sources", extra = null) {
    const body = $("#infoDialogBody");
    if (!body) return;
    body.replaceChildren();

    const insightsBlocks = [
      {
        h: "1. Nguồn và phạm vi dữ liệu",
        p: "Số liệu tổng hợp từ bộ dữ liệu tuyển dụng lịch sử Tinix 2022–2026 (bản ghi nguồn, chưa khử trùng toàn tập). Kho dữ liệu tham khảo này tách biệt hoàn toàn với tin mới do người dùng gửi trong ứng dụng."
      },
      {
        h: "2. Cách nhóm ngành nghề",
        p: "Các nhãn ngành giống nhau về chữ hoa/thường, khoảng trắng và dấu Unicode được gộp lại thành một nhóm. Biểu đồ ưu tiên 8 ngành cụ thể có nhiều tin nhất; “Chưa xác định”, “Nghề nghiệp khác” và các nhóm còn lại được đặt trong mục mở rộng phía dưới."
      },
      {
        h: "3. Mức lương và kinh nghiệm (giao khoảng)",
        p: "Mặt bằng lương chỉ tính trên tin ghi rõ tiền tệ VND và kỳ tháng. Vì một khoảng trong tin (ví dụ 10–20 triệu hoặc 1–3 năm) có thể giao với nhiều nhóm lọc, tổng các cột/ô có thể lớn hơn mẫu số đủ điều kiện. Nhãn kinh nghiệm “Không” vẫn giữ ở nhóm chưa rõ."
      },
      {
        h: "4. Học vấn và số tin theo năm",
        p: "Học vấn giữ nguyên nhãn chuẩn hóa nguồn (không tự gộp Cử nhân, Kỹ sư và Đại học). Biểu đồ theo năm thể hiện số bản ghi thu thập được theo từng năm; năm 2026 mới là dữ liệu một phần năm, không phản ánh mức tăng giảm tuyển dụng thực tế."
      }
    ];
    if (extra && typeof extra === "object") {
      const parts = [];
      if (extra.total_jobs !== undefined) parts.push(`${formatCount(extra.total_jobs)} tin trong phạm vi đang xem`);
      if (extra.industry_groups !== undefined) parts.push(`${formatCount(extra.industry_groups)} nhóm ngành sau gộp hình thức`);
      if (extra.salary_numeric_jobs !== undefined) parts.push(`${formatCount(extra.salary_numeric_jobs)} tin ghi rõ lương VND/tháng`);
      if (extra.created_at) parts.push(`cập nhật ${safeDate(extra.created_at)}`);
      if (parts.length) {
        insightsBlocks.push({ h: "Thông tin bản tổng hợp hiện tại", p: parts.join(" · ") + "." });
      }
    }

    const configs = {
      insights: {
        eyebrow: "CÁCH TÍNH & PHẠM VI",
        title: "Cách tổng hợp trang Thị trường việc làm",
        blocks: insightsBlocks
      },
      sources: {
        eyebrow: "NGUỒN DỮ LIỆU",
        title: "Phân biệt hai nguồn dữ liệu",
        blocks: [
          {
            h: "1. Kho tin tham khảo (nguồn Tinix 2022–2026)",
            p: "Là tập tin tuyển dụng lịch sử trích từ bộ dữ liệu Tinix dùng để tra cứu chức danh, yêu cầu, mức lương và địa điểm. Cổng Việc Làm chỉ sử dụng dữ liệu này cho mục đích tham khảo, không đại diện cho tổ chức Tinix; các tin chưa được xác nhận còn nhận hồ sơ."
          },
          {
            h: "2. Tin đã công bố (người dùng gửi)",
            p: "Là các tin do người dùng gửi qua mục “Tin của tôi”, được nhân sự rà soát và người xuất bản cho phép hiển thị. Tin đã công bố được ưu tiên lên đầu danh sách khám phá chung; không hiển thị bản nháp, lịch sử nội bộ hay tên chủ tin."
          },
          {
            h: "Lưu ý phạm vi",
            p: "Hệ thống hiện chưa có chức năng ứng tuyển, thanh toán, nhắn tin hoặc xác minh tư cách doanh nghiệp."
          }
        ]
      },
      search: {
        eyebrow: "HƯỚNG DẪN TÌM KIẾM",
        title: "Cách tìm kiếm việc làm hợp nhất",
        blocks: [
          {
            h: "Phù hợp nhất trong tiêu đề",
            p: "Với nguồn “Tất cả nguồn”, tin đã công bố được khớp đủ từ khóa trong tiêu đề và ưu tiên trước; phần kho tin tham khảo xếp hạng theo độ phù hợp BM25. Điểm này chỉ dùng trong kho tham khảo và không phải xác suất."
          },
          {
            h: "Đủ từ trong tiêu đề",
            p: "Khớp tất cả từ khóa trong tên vị trí (giữ dấu tiếng Việt, hỗ trợ C++, C#). Nguồn tin đã công bố luôn hỗ trợ đủ từ trong tiêu đề hoặc tìm trong nội dung."
          },
          {
            h: "Tìm trong toàn bộ nội dung",
            p: "Tìm cụm từ trong tên vị trí, tên công ty hoặc mô tả công việc. Kết quả có thể khác so với tìm theo tiêu đề."
          }
        ]
      },
      workflow: {
        eyebrow: "QUY TRÌNH XỬ LÝ TIN",
        title: "Từ bản nháp đến hiển thị công khai",
        blocks: [
          {
            h: "Bước 1 · Soạn và gửi kiểm tra",
            p: "Người dùng đã đăng nhập có thể lưu bản nháp khi chưa điền đủ. Trước khi gửi kiểm tra, cần hoàn thiện công ty, vị trí, địa điểm, kinh nghiệm, mô tả và yêu cầu ứng viên."
          },
          {
            h: "Bước 2 · Rà soát nội dung và đối chiếu",
            p: "Người rà soát đọc thông tin và đối chiếu các tin tương tự cùng công ty–năm để yêu cầu bổ sung, xác định trùng, từ chối hoặc duyệt nội dung."
          },
          {
            h: "Bước 3 · Công bố riêng biệt",
            p: "Người xuất bản quyết định hiển thị hoặc ngừng hiển thị các tin đã duyệt. Nhân sự không được tự duyệt hoặc tự công bố tin do chính mình gửi."
          }
        ]
      }
    };

    const cfg = configs[topic] || configs.sources;
    const head = make("div", "detail-header");
    const wrap = make("div", "");
    const h2 = make("h2", "", cfg.title);
    h2.id = "infoDialogTitle";
    wrap.append(make("p", "eyebrow", cfg.eyebrow), h2);
    const close = button("", "icon-button dialog-close", () => $("#infoDialog").close());
    close.setAttribute("aria-label", "Đóng");
    close.append(svgIcon("x", 18));
    head.append(wrap, close);

    const prose = make("div", "info-prose");
    cfg.blocks.forEach((b) => {
      const card = make("div", "info-block");
      card.append(make("h3", "", b.h), make("p", "", b.p));
      prose.append(card);
    });
    const actions = make("div", "dialog-actions");
    actions.append(button("Đóng", "button button-secondary", () => $("#infoDialog").close()));
    body.append(head, prose, actions);
    openDialog("infoDialog");
  }

  function renderChrome() {
    const adminMode = isAdminPath();
    document.body.classList.toggle("workspace-admin", adminMode);
    document.body.classList.toggle("workspace-user", !adminMode);

    const brandLink = $("#brandLink");
    const brandSub = $("#brandSub");
    const contextKicker = $("#contextKicker");
    const sidebarBottom = $("#sidebarBottom");
    if (brandLink) brandLink.href = adminMode ? "/admin#submissionQueue" : "/#discover";
    if (brandSub) brandSub.textContent = adminMode ? "Cổng nhân sự" : "Tra cứu & gửi tin";
    if (contextKicker) contextKicker.textContent = adminMode ? "CỔNG VIỆC LÀM · NHÂN SỰ" : "CỔNG VIỆC LÀM";

    const consumerNav = $("#consumerNav");
    if (consumerNav) {
      consumerNav.replaceChildren();
      if (!adminMode) {
        const discoverActive = state.route === "discover";
        const navEntries = [
          ["discover", "Khám phá việc làm", discoverActive],
          ["insights", "Thị trường việc làm", state.route === "insights"]
        ];
        if (state.user) navEntries.push(["overview", "Tổng quan", state.route === "overview"]);
        navEntries.push(
          ["saved", "Tin đã lưu", state.route === "saved"],
          ["mine", "Tin của tôi", state.route === "mine"]
        );
        for (const [route, label, isActive] of navEntries) {
          const item = button(label, `consumer-nav-item${isActive ? " is-active" : ""}`, () => {
            if (route === "mine") state.mineStatusFilter = "";
            setRoute(route);
          });
          item.dataset.route = route;
          item.setAttribute("aria-current", isActive ? "page" : "false");
          consumerNav.append(item);
        }
        const sendBtn = button("", "button button-primary consumer-send", () => {
          state.mineStatusFilter = "";
          setRoute("mine");
        });
        sendBtn.append(svgIcon("send", 15), make("span", "", "Gửi tin tuyển dụng"));
        consumerNav.append(sendBtn);
      }
    }

    nav.replaceChildren();
    if (adminMode) {
      nav.append(make("span", "workspace-badge", "Khu vực nhân sự"));
    }

    const groups = adminMode
      ? [["review", "TIẾP NHẬN & RÀ SOÁT"], ["manage", "XUẤT BẢN & QUẢN TRỊ"]]
      : [["browse", "TRA CỨU"], ["personal", "CÁ NHÂN"]];

    groups.forEach(([key, label]) => {
      const items = navItems.filter((item) => {
        if (item.group !== key || (state.demoWorkspace && item.route === "publish")) return false;
        if (item.auth && !state.user) return false;
        if (item.roles && !item.roles.includes(state.user?.role)) return false;
        return true;
      });
      if (!items.length) return;
      const group = make("div", "nav-group");
      group.append(make("p", "nav-label", label));
      items.forEach((item) => {
        const active = state.route === item.route;
        const link = button("", `nav-link${active ? " is-active" : ""}`, () => setRoute(item.route));
        link.setAttribute("aria-current", active ? "page" : "false");
        link.dataset.route = item.route;
        const icon = make("span", "nav-icon");
        icon.setAttribute("aria-hidden", "true");
        icon.append(svgIcon(item.icon, 17));
        link.append(icon, make("span", "nav-text", item.label));
        group.append(link);
      });
      nav.append(group);
    });

    if (state.user) {
      const switchGroup = make("div", "nav-group");
      switchGroup.append(make("p", "nav-label", "CHUYỂN KHU VỰC"));
      if (adminMode) {
        const toUser = make("a", "nav-link");
        toUser.href = "/app#mine";
        const ic = make("span", "nav-icon");
        ic.append(svgIcon("arrowLeft", 17));
        toUser.append(ic, make("span", "nav-text", "Trang người dùng"));
        switchGroup.append(toUser);
      } else if (isStaff()) {
        const toAdmin = make("a", "nav-link");
        toAdmin.href = "/admin#submissionQueue";
        const ic = make("span", "nav-icon");
        ic.append(svgIcon("arrowRight", 17));
        toAdmin.append(ic, make("span", "nav-text", "Cổng nhân sự"));
        switchGroup.append(toAdmin);
      }
      if (isStaff()) {
        const toResearch = make("a", "nav-link");
        toResearch.href = "/research";
        const ic = make("span", "nav-icon");
        ic.append(svgIcon("externalLink", 16));
        toResearch.append(ic, make("span", "nav-text", "Phân tích kỹ thuật"));
        switchGroup.append(toResearch);
      }
      if (switchGroup.children.length > 1) nav.append(switchGroup);
    }

    if (sidebarBottom) {
      sidebarBottom.replaceChildren();
      const note = make("div", "history-note");
      const topLine = make("div", "history-note-top");
      const dot = make("span", "history-dot");
      dot.setAttribute("aria-hidden", "true");
      const copy = make("span", "");
      if (adminMode) {
        copy.append(
          make("strong", "", "Kiểm soát theo vai trò"),
          document.createElement("br"),
          document.createTextNode("Không tự duyệt hoặc tự công bố tin của chính mình.")
        );
      } else {
        copy.append(
          document.createTextNode("Nguồn việc làm"),
          document.createElement("br"),
          make("strong", "", "Đã công bố & tham khảo")
        );
      }
      topLine.append(dot, copy);
      note.append(topLine);
      note.append(make("p", "sidebar-footnote", adminMode
        ? "Mọi quyết định quản trị đều yêu cầu lý do và lưu phiên bản."
        : "Ưu tiên tin đã công bố, sau đó đến tin tham khảo 2022–2026."));
      sidebarBottom.append(note);
    }

    const researchLink = $("#researchLink");
    if (researchLink) researchLink.hidden = !isStaff();

    userArea.replaceChildren();
    if (!state.user) {
      userArea.append(
        button("Đăng ký", "button button-secondary", () => window.TinixWorkflow.registration(api, announce)),
        button("Đăng nhập", "button button-primary", () => openLogin())
      );
      renderFooter();
      return;
    }

    if (adminMode) {
      const link = make("a", "workspace-link", "Trang người dùng");
      link.href = "/app#mine";
      userArea.append(link);
    } else if (isStaff()) {
      const link = make("a", "workspace-link workspace-link-admin", "Quản trị");
      link.href = "/admin#submissionQueue";
      userArea.append(link);
    }

    const wrap = make("div", "user-menu-wrap");
    const trigger = button("", "user-trigger", () => {
      const menu = $("#accountMenu", wrap);
      const expanded = trigger.getAttribute("aria-expanded") === "true";
      trigger.setAttribute("aria-expanded", String(!expanded));
      menu.hidden = expanded;
    });
    trigger.setAttribute("aria-haspopup", "menu");
    trigger.setAttribute("aria-expanded", "false");
    const avatar = make("span", "avatar", initials(state.user.display_name || state.user.username));
    avatar.setAttribute("aria-hidden", "true");
    const identity = make("span", "user-identity");
    identity.append(
      make("strong", "", state.user.display_name || state.user.username),
      make("small", "", roleLabels[state.user.role] || state.user.role)
    );
    trigger.append(avatar, identity, make("span", "chevron", "⌄"));

    const menu = make("div", "account-menu");
    menu.id = "accountMenu";
    menu.setAttribute("role", "menu");
    menu.hidden = true;
    const menuPassword = button("", "account-menu-item", () => {
      menu.hidden = true;
      trigger.setAttribute("aria-expanded", "false");
      openDialog("passwordDialog", "#currentPassword");
    });
    menuPassword.setAttribute("role", "menuitem");
    menuPassword.append(svgIcon("lock", 15), make("span", "", "Đổi mật khẩu"));
    const menuLogout = button("", "account-menu-item account-menu-danger", logout);
    menuLogout.setAttribute("role", "menuitem");
    menuLogout.append(svgIcon("logout", 15), make("span", "", "Đăng xuất"));
    if (state.demoWorkspace) {
      menu.append(button("Đổi vai trò trải nghiệm", "account-menu-item", () => logout(true)));
    } else {
      menu.append(menuPassword);
    }
    menu.append(menuLogout);
    wrap.append(trigger, menu);
    userArea.append(wrap);
    renderFooter();
  }

  function pageFrame(eyebrow, title, description) {
    const header = make("section", "page-heading");
    header.append(make("p", "eyebrow", eyebrow), make("h1", "", title), make("p", "page-description", description));
    const section = make("section", "page-workspace");
    app.replaceChildren(header, section);
    return section;
  }

  function showNotice(parent, kind, title, message, retry, retryLabel = "Thử lại") {
    const box = make("div", `state-card state-${kind}`);
    const marker = make("span", "state-marker");
    marker.setAttribute("aria-hidden", "true");
    marker.append(svgIcon(kind === "error" ? "alert" : kind === "empty" ? "search" : "clock", 16));
    const copy = make("div", "state-copy");
    copy.append(make("h3", "", title), make("p", "", message));
    box.append(marker, copy);
    if (retry) {
      const actions = make("div", "state-actions");
      actions.append(button(retryLabel, "button button-secondary button-sm", retry));
      box.append(actions);
    }
    parent.replaceChildren(box);
  }

  function renderSkeletons(parent, count = 4) {
    parent.replaceChildren();
    for (let i = 0; i < count; i += 1) {
      const card = make("div", "job-card-skeleton");
      card.setAttribute("aria-hidden", "true");
      const top = make("div", "skel-row");
      const lines = make("div", "skel-lines");
      lines.append(make("div", "skel-line skel-line-lg"), make("div", "skel-line skel-line-md"));
      top.append(make("div", "skel-avatar"), lines);
      const meta = make("div", "skel-meta");
      meta.append(make("div", "skel-line skel-line-sm"), make("div", "skel-line skel-line-sm"));
      card.append(top, meta);
      parent.append(card);
    }
  }

  function renderHighlights(items) {
    const grid = make("div", "detail-highlights");
    items.forEach(([iconName, label, value]) => {
      const box = make("div", "highlight-item");
      const lab = make("span", "highlight-label");
      lab.append(svgIcon(iconName, 14), make("span", "", label));
      const isObj = value && typeof value === "object" && !Array.isArray(value) && Object.prototype.hasOwnProperty.call(value, "text");
      const displayVal = isObj ? value.text : value;
      const valEl = make("span", "highlight-value", valueText(displayVal, "Chưa ghi rõ"));
      if (isObj && value.title) valEl.title = `Dữ liệu gốc: ${value.title}`;
      box.append(lab, valEl);
      grid.append(box);
    });
    return grid;
  }

  function renderRoute() {
    if (state.user && state.returnToRoute) {
      const target = state.returnToRoute;
      state.returnToRoute = null;
      setRoute(target);
      return;
    }
    const heading = $("#contextName");
    if (heading) {
      if (isAdminPath()) {
        heading.textContent = state.route === "review"
          ? "Đối chiếu cặp nghi trùng trong bộ dữ liệu Tinix 2022–2026"
          : state.route === "publish"
            ? "Tổng hợp và xuất bản kết quả rà soát"
            : state.route === "admin"
              ? "Quản trị tài khoản và phân quyền hệ thống"
              : "Tiếp nhận, đối chiếu và xử lý tin do người dùng gửi";
      } else if (state.route === "insights") {
        heading.textContent = "Thị trường việc làm từ kho tin tham khảo 2022–2026";
      } else if (state.route === "overview") {
        heading.textContent = "Tổng quan cá nhân và các việc cần xử lý";
      } else if (state.route === "mine") {
        heading.textContent = "Quản lý tin bạn đã gửi và kết quả đối chiếu";
      } else if (state.route === "saved") {
        heading.textContent = "Danh sách việc làm bạn đã lưu";
      } else {
        heading.textContent = "Tin đã công bố và kho tin tham khảo 2022–2026";
      }
    }

    if (!routeAllowed(state.route)) state.route = defaultRoute();
    if (state.route === "publishedFeed") {
      redirectLegacyPublishedFeed(parseHashRoute().params);
      return;
    }
    if (state.route === "insights") {
      return window.TinixDashboard.renderInsights({
        user: state.user,
        root: app,
        api,
        shared: window.TinixShared,
        year: state.insightsYear,
        getAdvancedFiltersAvailable: () => state.advancedFiltersAvailable,
        onYearChange: (yr) => {
          state.insightsYear = yr || "";
          writeHash("insights", state.insightsYear ? new URLSearchParams({ year: state.insightsYear }) : null);
        }
      });
    }
    if (state.route === "overview") {
      return window.TinixDashboard.renderOverview({
        user: state.user,
        root: app,
        api,
        shared: window.TinixShared
      });
    }
    if (["mine", "submissionQueue"].includes(state.route)) {
      return window.TinixWorkflow.render({
        route: state.route,
        user: state.user,
        root: app,
        api,
        announce,
        shared: window.TinixShared,
        initialMineStatus: state.route === "mine" ? state.mineStatusFilter : "",
        onMineStatusChange: (status) => {
          state.mineStatusFilter = status || "";
          writeHash("mine", state.mineStatusFilter ? new URLSearchParams({ status: state.mineStatusFilter }) : null);
        }
      });
    }
    if (state.route === "discover") return renderJobs(false);
    if (state.route === "saved") return renderJobs(true);
    if (state.route === "review") return renderReview();
    if (state.route === "publish") return renderPublisher();
    if (state.route === "admin") return renderAdmin();
    setRoute(defaultRoute());
  }

  function attachLocationCombo(input, wrap) {
    const labels = state.locations;
    if (!labels.length) return; // Free text remains usable if suggestions are unavailable.
    wrap.classList.add("location-combo");
    input.autocomplete = "off";
    input.setAttribute("role", "combobox");
    input.setAttribute("aria-autocomplete", "list");
    input.setAttribute("aria-expanded", "false");
    input.setAttribute("aria-controls", "jobLocationOptions");
    const toggle = button("", "location-combo-toggle", () => menu ? close() : open());
    toggle.setAttribute("aria-label", "Chọn tỉnh hoặc thành phố");
    toggle.setAttribute("aria-expanded", "false");
    toggle.append(svgIcon("chevronDown", 16));
    wrap.append(toggle);
    let menu = null, options = [], active = -1;
    const key = (value) => value.normalize("NFD").replace(/\p{M}/gu, "").replace(/đ/giu, "d").toLowerCase();
    function close() {
      menu?.remove(); menu = null; active = -1;
      input.setAttribute("aria-expanded", "false");
      input.removeAttribute("aria-activedescendant");
      toggle.setAttribute("aria-expanded", "false");
      document.removeEventListener("pointerdown", outside);
      if (activeCustomSelectClose === close) activeCustomSelectClose = null;
    }
    function outside(event) { if (!wrap.contains(event.target)) close(); }
    function choose(value) {
      input.value = value; close(); input.focus();
      input.dispatchEvent(new Event("change", { bubbles: true }));
    }
    function mark(index) {
      active = index;
      options.forEach((element, i) => element.setAttribute("aria-selected", String(i === active)));
      if (options[active]) {
        input.setAttribute("aria-activedescendant", options[active].id);
        options[active].scrollIntoView({ block: "nearest" });
      }
    }
    function open() {
      if (activeCustomSelectClose && activeCustomSelectClose !== close) activeCustomSelectClose();
      close(); activeCustomSelectClose = close;
      menu = make("div", "location-combo-options"); menu.id = "jobLocationOptions";
      menu.setAttribute("role", "listbox"); menu.setAttribute("aria-label", "Tỉnh và thành phố có trong dữ liệu tin tuyển dụng");
      const matches = labels.filter((value) => key(value).includes(key(input.value.trim()))).slice(0, 30);
      options = matches.map((value, index) => {
        const row = make("div", "location-combo-option", value); row.id = `jobLocationOption${index}`;
        row.setAttribute("role", "option"); row.setAttribute("aria-selected", "false");
        row.addEventListener("pointerdown", (event) => { event.preventDefault(); choose(value); });
        menu.append(row); return row;
      });
      if (!matches.length) menu.append(make("p", "location-combo-empty", "Không có tỉnh/thành phù hợp. Bạn vẫn có thể nhập địa điểm để tìm kiếm."));
      wrap.append(menu); input.setAttribute("aria-expanded", "true"); toggle.setAttribute("aria-expanded", "true");
      document.addEventListener("pointerdown", outside);
    }
    input.addEventListener("input", open);
    input.addEventListener("keydown", (event) => {
      if (event.key === "ArrowDown" || event.key === "ArrowUp") {
        event.preventDefault(); if (!menu) open();
        if (options.length) mark((active + (event.key === "ArrowDown" ? 1 : -1) + options.length) % options.length);
      } else if (event.key === "Enter" && menu && active >= 0) {
        event.preventDefault(); choose(options[active].textContent);
      } else if (event.key === "Escape" && menu) { event.preventDefault(); close(); }
      else if (event.key === "Tab") close();
      else if (event.key === "Enter") close();
    });
    wrap.addEventListener("focusout", () => setTimeout(() => { if (!wrap.contains(document.activeElement)) close(); }, 0));
  }

  function canonicalIndustry(value) {
    const key = (text) => String(text || "").normalize("NFC").trim().replace(/\s+/gu, " ").toLowerCase();
    return state.industries.find((label) => key(label) === key(value)) || value;
  }

  async function loadJobFilters(sourceOverride = null) {
    const source = normalizeSource(sourceOverride || state.filters.source);
    const reqId = (state.filterRequestId = (state.filterRequestId || 0) + 1);
    try {
      const data = await api(`/api/jobs-filters?source=${encodeURIComponent(source)}`);
      if (reqId !== state.filterRequestId) return false;
      state.industryCounts = data.industry_counts || {};
      state.advancedFiltersAvailable = data.advanced_filters_available === true;
      const optionSources = {
        salary_band: data.salary_options,
        experience_band: data.experience_options,
        education: source === "published" ? [] : data.education_options
      };
      advancedFilterDefs.forEach(([key]) => {
        const options = state.advancedFiltersAvailable && Array.isArray(optionSources[key])
          ? optionSources[key].filter((option) => option && typeof option.value === "string" && option.value && typeof option.label === "string")
          : [];
        state.advancedFilterOptions[key] = options;
        if (!options.some((option) => option.value === state.filters[key])) state.filters[key] = "";
      });
      state.titleIndexAvailable = Boolean(data.title_index_available);
      state.bm25Available = Boolean(data.bm25_available);
      if (source !== "published" && state.titleIndexAvailable && !state.searchModeSelected) {
        state.searchMode = state.bm25Available ? "bm25" : "title_terms";
      }
      state.industries = Array.isArray(data?.industries) ? data.industries : [];
      state.filters.industry = canonicalIndustry(state.filters.industry);
      state.years = Array.isArray(data?.years) ? data.years : [];
      state.locations = Array.isArray(data?.locations) ? data.locations : [];
      return true;
    } catch (_error) {
      if (reqId !== state.filterRequestId) return false;
      state.advancedFiltersAvailable = false;
      state.advancedFilterOptions = {};
      advancedFilterDefs.forEach(([key]) => { state.filters[key] = ""; });
      state.industries = [];
      state.years = [2026, 2025, 2024, 2023, 2022];
      return false;
    }
  }

  let activeCustomSelectClose = null;

  function splitOptionLabel(text) {
    const raw = String(text ?? "");
    const m = raw.match(/^(.*)\s+\(([\d.,]+)\)$/);
    if (!m) return { label: raw, count: "" };
    return { label: m[1], count: m[2] };
  }

  function enhanceSelect(select, opts = {}) {
    if (!select) return null;
    if (select._cselectWrap) {
      if (typeof select._syncCustom === "function") select._syncCustom();
      return select._cselectWrap;
    }

    const { searchable = "auto", searchPlaceholder = "Lọc nhanh…", minMenuWidth = 0 } = opts;
    const wrap = make("div", "cselect");
    if (select.parentNode) select.parentNode.insertBefore(wrap, select);
    wrap.append(select);
    select.classList.add("sr-select-native");
    select.tabIndex = -1;
    select.setAttribute("aria-hidden", "true");

    const trigger = make("button", "cselect-trigger");
    trigger.type = "button";
    trigger.setAttribute("role", "combobox");
    trigger.setAttribute("aria-haspopup", "listbox");
    trigger.setAttribute("aria-expanded", "false");
    const ariaLabel = select.getAttribute("aria-label");
    if (ariaLabel) trigger.setAttribute("aria-label", ariaLabel);

    const valueSpan = make("span", "cselect-value");
    const chevron = make("span", "cselect-chevron");
    chevron.append(svgIcon("chevronDown", 16));
    trigger.append(valueSpan, chevron);
    wrap.append(trigger);

    if (select.id) {
      const extLabel = document.querySelector(`label[for="${CSS.escape(select.id)}"]`);
      if (extLabel) {
        extLabel.addEventListener("click", (e) => {
          e.preventDefault();
          if (!trigger.disabled) trigger.focus();
        });
      }
    }

    let menu = null;
    let cleanupFns = [];
    let focusedIdx = -1;

    function sync() {
      const opt = select.options[select.selectedIndex] || select.options[0];
      const text = opt ? opt.textContent : "";
      valueSpan.textContent = text;
      valueSpan.classList.toggle("is-placeholder", Boolean(opt && opt.value === ""));
      trigger.disabled = Boolean(select.disabled);
      const nextAria = select.getAttribute("aria-label");
      if (nextAria) trigger.setAttribute("aria-label", nextAria);
    }

    function close(restoreFocus = false) {
      if (!menu) return;
      cleanupFns.forEach((fn) => fn());
      cleanupFns = [];
      menu.remove();
      menu = null;
      focusedIdx = -1;
      wrap.classList.remove("is-open");
      trigger.setAttribute("aria-expanded", "false");
      if (activeCustomSelectClose === close) activeCustomSelectClose = null;
      if (restoreFocus && trigger.isConnected) trigger.focus();
    }

    function open() {
      if (trigger.disabled) return;
      if (activeCustomSelectClose && activeCustomSelectClose !== close) {
        activeCustomSelectClose(false);
      }
      if (menu) {
        close(false);
        return;
      }

      const inDialog = Boolean(wrap.closest("dialog"));
      const allOpts = [...select.options].map((o) => ({
        value: o.value,
        text: o.textContent || "",
        disabled: o.disabled
      }));
      const useSearch = searchable === true || (searchable === "auto" && allOpts.length >= 10);

      menu = make("div", `cselect-menu${inDialog ? " cselect-menu-inline" : ""}`);
      menu.setAttribute("role", "listbox");

      let searchInput = null;
      if (useSearch) {
        const sWrap = make("div", "cselect-search-wrap");
        sWrap.append(svgIcon("search", 14));
        searchInput = document.createElement("input");
        searchInput.type = "search";
        searchInput.className = "cselect-search";
        searchInput.placeholder = searchPlaceholder;
        searchInput.setAttribute("aria-label", "Lọc danh sách lựa chọn");
        sWrap.append(searchInput);
        menu.append(sWrap);
      }

      const listEl = make("div", "cselect-list");
      menu.append(listEl);

      let visibleButtons = [];

      function updateFocus(nextIdx) {
        visibleButtons.forEach((b, i) => b.classList.toggle("is-focused", i === nextIdx));
        focusedIdx = nextIdx;
        if (visibleButtons[nextIdx]) {
          visibleButtons[nextIdx].scrollIntoView({ block: "nearest" });
        }
      }

      function renderOptions(filter = "") {
        const q = filter.trim().toLocaleLowerCase("vi-VN");
        listEl.replaceChildren();
        visibleButtons = [];
        const matched = q
          ? allOpts.filter((o) => o.text.toLocaleLowerCase("vi-VN").includes(q))
          : allOpts;
        if (!matched.length) {
          listEl.append(make("div", "cselect-empty", "Không có lựa chọn phù hợp."));
          focusedIdx = -1;
          return;
        }
        let selectedPos = -1;
        matched.forEach((o) => {
          const parsed = splitOptionLabel(o.text);
          const selected = o.value === select.value;
          if (selected) selectedPos = visibleButtons.length;
          const optBtn = make("button", `cselect-option${selected ? " is-selected" : ""}`);
          optBtn.type = "button";
          optBtn.setAttribute("role", "option");
          optBtn.setAttribute("aria-selected", String(selected));
          optBtn.disabled = Boolean(o.disabled);

          const labelEl = make("span", "cselect-option-label", parsed.label);
          optBtn.append(labelEl);
          if (parsed.count || selected) {
            const aside = make("span", "cselect-option-aside");
            if (parsed.count) aside.append(make("span", "cselect-option-count", parsed.count));
            if (selected) {
              const chk = make("span", "cselect-option-check");
              chk.append(svgIcon("check", 14));
              aside.append(chk);
            }
            optBtn.append(aside);
          }

          optBtn.addEventListener("click", () => {
            const changed = select.value !== o.value;
            if (changed) select.value = o.value;
            sync();
            close(true);
            if (changed) select.dispatchEvent(new Event("change", { bubbles: true }));
          });
          listEl.append(optBtn);
          visibleButtons.push(optBtn);
        });
        if (!q && selectedPos >= 0) {
          requestAnimationFrame(() => visibleButtons[selectedPos]?.scrollIntoView({ block: "nearest" }));
          focusedIdx = selectedPos;
        } else {
          focusedIdx = 0;
          if (q && visibleButtons[0]) visibleButtons[0].classList.add("is-focused");
        }
      }

      renderOptions("");

      if (inDialog) {
        wrap.append(menu);
        const rect = trigger.getBoundingClientRect();
        const dialogRect = wrap.closest("dialog").getBoundingClientRect();
        const spaceBelow = dialogRect.bottom - rect.bottom;
        if (spaceBelow < 240 && rect.top - dialogRect.top > spaceBelow) {
          menu.classList.add("is-up");
        }
      } else {
        menu.style.position = "fixed";
        const rect = trigger.getBoundingClientRect();
        const width = Math.min(Math.max(rect.width, minMenuWidth || 0), window.innerWidth - 20);
        const left = Math.max(10, Math.min(rect.left, window.innerWidth - width - 10));
        menu.style.width = `${Math.round(width)}px`;
        menu.style.left = `${Math.floor(left)}px`;
        const spaceBelow = window.innerHeight - rect.bottom - 16;
        const spaceAbove = rect.top - 16;
        const openUp = spaceBelow < 260 && spaceAbove > spaceBelow;
        const avail = Math.max(160, openUp ? spaceAbove : spaceBelow);
        listEl.style.maxHeight = `${Math.min(340, Math.max(120, Math.floor(avail - (useSearch ? 60 : 16))))}px`;
        if (openUp) {
          menu.style.bottom = `${Math.round(window.innerHeight - rect.top + 6)}px`;
          menu.style.top = "auto";
        } else {
          menu.style.top = `${Math.round(rect.bottom + 6)}px`;
          menu.style.bottom = "auto";
        }
        document.body.append(menu);
      }

      wrap.classList.add("is-open");
      trigger.setAttribute("aria-expanded", "true");
      activeCustomSelectClose = close;

      const onKey = (e) => {
        if (e.key === "Escape") {
          e.preventDefault();
          e.stopPropagation();
          close(true);
        } else if (e.key === "ArrowDown") {
          e.preventDefault();
          if (visibleButtons.length) updateFocus((focusedIdx + 1) % visibleButtons.length);
        } else if (e.key === "ArrowUp") {
          e.preventDefault();
          if (visibleButtons.length) updateFocus((focusedIdx - 1 + visibleButtons.length) % visibleButtons.length);
        } else if (e.key === "Enter" && visibleButtons[focusedIdx] && document.activeElement === searchInput) {
          e.preventDefault();
          visibleButtons[focusedIdx].click();
        }
      };

      const onOutside = (e) => {
        if (!wrap.contains(e.target) && (!menu || !menu.contains(e.target))) {
          close(false);
        }
      };

      const onScroll = (e) => {
        if (menu && menu.contains(e.target)) return;
        close(false);
      };

      const onResize = () => close(false);

      if (searchInput) {
        searchInput.addEventListener("input", () => renderOptions(searchInput.value));
        searchInput.addEventListener("keydown", onKey);
        requestAnimationFrame(() => searchInput.focus());
      } else {
        menu.addEventListener("keydown", onKey);
        requestAnimationFrame(() => {
          const target = visibleButtons[focusedIdx] || visibleButtons[0];
          if (target) target.focus();
        });
      }

      document.addEventListener("pointerdown", onOutside, true);
      window.addEventListener("scroll", onScroll, true);
      window.addEventListener("resize", onResize);
      cleanupFns.push(
        () => document.removeEventListener("pointerdown", onOutside, true),
        () => window.removeEventListener("scroll", onScroll, true),
        () => window.removeEventListener("resize", onResize)
      );
    }

    trigger.addEventListener("click", () => {
      if (menu) close(false);
      else open();
    });
    trigger.addEventListener("keydown", (e) => {
      if (e.key === "ArrowDown" || e.key === "ArrowUp" || e.key === "Enter" || e.key === " ") {
        if (!menu) {
          e.preventDefault();
          open();
        }
      }
    });

    select.addEventListener("change", sync);
    select._cselectWrap = wrap;
    select._syncCustom = sync;
    sync();
    return wrap;
  }

  function selectField(labelText, id, options, currentValue, allLabel, optionLabels = {}) {
    const wrapper = make("div", "filter-field");
    const labelEl = make("span", "filter-label", labelText);
    wrapper.append(labelEl);
    const select = document.createElement("select");
    select.id = id;
    select.setAttribute("aria-label", labelText);
    if (allLabel !== null) {
      const all = document.createElement("option");
      all.value = "";
      all.textContent = allLabel;
      select.append(all);
    }
    options.forEach((value) => {
      const option = document.createElement("option");
      option.value = String(value);
      option.textContent = optionLabels[String(value)] || String(value);
      select.append(option);
    });
    const selectedValue = currentValue === undefined || currentValue === null ? "" : String(currentValue);
    select.value = [allLabel !== null ? "" : null, ...options.map(String)].includes(selectedValue) ? selectedValue : (allLabel !== null ? "" : String(options[0] || ""));
    wrapper.append(select);
    const customWrap = enhanceSelect(select, { minMenuWidth: id === "jobIndustry" ? 340 : id === "jobSearchMode" ? 280 : 0 });
    labelEl.addEventListener("click", () => {
      const trg = customWrap?.querySelector(".cselect-trigger");
      if (trg && !trg.disabled) trg.click();
    });
    return wrapper;
  }

  function resetPagination() {
    state.page = 1;
    state.pageCursors = { 1: null };
    state.knownMaxPage = 1;
    state.hasMoreAfterKnown = false;
    state.exactTotal = null;
    state.nextCursor = null;
  }

  function scrollToJobResults() {
    const target = $("#resultsHeading");
    if (target) {
      const top = target.getBoundingClientRect().top + window.scrollY - 84;
      window.scrollTo({ top: Math.max(0, top), behavior: "smooth" });
    } else {
      window.scrollTo({ top: 0, behavior: "smooth" });
    }
  }

  function goToJobPage(targetPage) {
    if (
      targetPage < 1 ||
      targetPage === state.page ||
      state.jobsLoading ||
      !Object.prototype.hasOwnProperty.call(state.pageCursors, targetPage)
    ) {
      return;
    }
    state.page = targetPage;
    loadJobs();
    scrollToJobResults();
  }

  function buildPageTokens(current, maxKnown, hasMore, compact) {
    let start;
    let end;
    if (compact) {
      if (current <= 2) {
        start = 1;
        end = Math.min(maxKnown, 4);
      } else {
        start = Math.max(2, current - 1);
        end = Math.min(maxKnown, current + 1);
      }
    } else if (current <= 3) {
      start = 1;
      end = Math.min(maxKnown, 5);
    } else {
      start = Math.max(2, current - 1);
      end = Math.min(maxKnown, current + 2);
    }
    if (start === 3) start = 2;
    if (!hasMore && end === maxKnown - 1) end = maxKnown;

    const tokens = [];
    if (start > 1) {
      tokens.push(1);
      if (start > 2) tokens.push("ellipsis");
    }
    for (let p = start; p <= end; p += 1) tokens.push(p);
    if (hasMore) {
      tokens.push("ellipsis");
    } else if (end < maxKnown) {
      tokens.push("ellipsis", maxKnown);
    }
    return tokens;
  }

  async function clearAllDiscoverFilters() {
    const prevSource = normalizeSource(state.filters.source);
    state.filters = emptyJobFilters();
    resetPagination();
    writeHash("discover");
    if (prevSource !== "all") {
      state.jobsRequestId += 1;
      await loadJobFilters("all");
    }
    if (state.route === "discover") renderJobs(false);
  }

  function advancedFilterLabel(key, value) {
    return (state.advancedFilterOptions[key] || []).find((option) => option.value === value)?.label || value;
  }

  function activeFilterSummaryText() {
    const parts = [];
    const src = normalizeSource(state.filters.source);
    if (src !== "all") parts.push(`nguồn “${sourceLabels[src]}”`);
    if (state.filters.q) parts.push(`từ khóa “${state.filters.q}”`);
    if (state.filters.location) parts.push(`địa điểm “${state.filters.location}”`);
    if (state.filters.company) parts.push(`công ty “${state.filters.company}”`);
    if (state.filters.industry) parts.push(`ngành “${state.filters.industry}”`);
    if (state.filters.year) parts.push(`năm ${state.filters.year}`);
    advancedFilterDefs.forEach(([key, label]) => {
      if (state.filters[key]) parts.push(`${label.toLocaleLowerCase("vi-VN")} “${advancedFilterLabel(key, state.filters[key])}”`);
    });
    return parts.join(", ");
  }

  function renderActiveFilterChips() {
    const bar = $("#activeFiltersBar");
    if (!bar) return;
    bar.replaceChildren();
    const src = normalizeSource(state.filters.source);
    const defs = [
      ["source", "Nguồn tin", src !== "all" ? sourceLabels[src] : ""],
      ["q", "Từ khóa", state.filters.q],
      ["location", "Địa điểm", state.filters.location],
      ["company", "Công ty", state.filters.company],
      ["industry", "Ngành", state.filters.industry],
      ["year", "Năm", state.filters.year],
      ["representative_only", "Tin đại diện", state.filters.representative_only ? "Có" : ""],
      ...advancedFilterDefs.map(([key, label]) => [key, label, advancedFilterLabel(key, state.filters[key])])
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
      const rm = button("×", "filter-chip-remove", async () => {
        if (key === "source") {
          state.filters.source = "all";
          resetPagination();
          state.jobsRequestId += 1;
          writeHash("discover", discoverHashParams());
          await loadJobFilters("all");
          if (state.route === "discover") renderJobs(false);
          return;
        }
        state.filters[key] = "";
        resetPagination();
        writeHash("discover", discoverHashParams());
        renderJobs(false);
      });
      rm.setAttribute("aria-label", `Bỏ lọc ${label}: ${value}`);
      chip.append(rm);
      bar.append(chip);
    });
    bar.append(button("Xóa tất cả", "button button-quiet button-sm", clearAllDiscoverFilters));
  }

  function renderJobs(savedOnly) {
    if (savedOnly) {
      const section = pageFrame(
        "DÀNH CHO BẠN",
        "Tin đã lưu",
        "Các việc làm bạn đã lưu để xem lại hoặc so sánh. Tách biệt với các tin bạn tạo trong “Tin của tôi”."
      );
      const results = make("section", "results-section");
      results.setAttribute("aria-labelledby", "resultsHeading");
      const head = make("div", "results-heading");
      const title = make("h2", "section-title", "Danh sách tin đã lưu");
      title.id = "resultsHeading";
      const metaNote = make("span", "results-note");
      metaNote.id = "resultsMetaNote";
      head.append(title, metaNote);
      const list = make("div", "job-list");
      list.id = "jobList";
      list.setAttribute("aria-live", "polite");
      const pager = make("div", "pagination-row");
      pager.id = "jobPager";
      results.append(head, list, pager);
      section.append(results);
      loadSavedJobs();
      return;
    }

    const wrap = make("div", "page-workspace");

    // 1. Compact Discovery Hero Banner with embedded search bar
    const currentSource = normalizeSource(state.filters.source);
    const currentMode = effectiveSearchMode(currentSource);
    const hero = make("section", "hero-banner");
    const heroCopy = make("div", "hero-copy");
    heroCopy.append(
      make("h1", "", "Khám phá công việc, hiểu rõ yêu cầu"),
      make("p", "hero-subtitle", "Tìm kiếm đồng thời tin đã công bố và kho tin tham khảo theo vị trí, kỹ năng, địa điểm.")
    );

    const form = make("form", "consumer-search");
    form.id = "consumerSearchForm";
    form.setAttribute("role", "search");
    const primary = make("div", "consumer-search-primary");

    const queryGroup = make("div", "search-input-group");
    const queryLabel = make("label", "search-input-label", ["title_terms", "bm25"].includes(currentMode) ? "Từ khóa vị trí" : "Từ khóa tìm kiếm");
    queryLabel.htmlFor = "jobQuery";
    const queryWrap = make("div", "input-with-icon");
    queryWrap.append(svgIcon("search", 17));
    const query = document.createElement("input");
    query.type = "search";
    query.id = "jobQuery";
    query.name = "q";
    query.placeholder = "Vị trí, kỹ năng (vd: Java, kế toán)";
    query.maxLength = 80;
    query.value = state.filters.q || "";
    queryWrap.append(query);
    queryGroup.append(queryLabel, queryWrap);

    const locGroup = make("div", "search-input-group");
    const locLabel = make("label", "search-input-label", "Tỉnh / thành phố");
    locLabel.htmlFor = "jobLocation";
    const locWrap = make("div", "input-with-icon");
    locWrap.append(svgIcon("mapPin", 17));
    const locInput = document.createElement("input");
    locInput.type = "search";
    locInput.id = "jobLocation";
    locInput.name = "location";
    locInput.placeholder = "Ví dụ: Hà Nội, Hồ Chí Minh";
    locInput.maxLength = 80;
    locInput.value = state.filters.location || "";
    locWrap.append(locInput);
    locInput.placeholder = "Chọn hoặc nhập tỉnh/thành";
    attachLocationCombo(locInput, locWrap);
    locGroup.append(locLabel, locWrap);

    const searchBtn = make("button", "button button-primary", "Tìm công việc");
    searchBtn.type = "submit";
    primary.append(queryGroup, locGroup, searchBtn);
    form.append(primary);
    heroCopy.append(form);

    if (state.industries.length) {
      const categories = make("div", "consumer-categories");
      categories.append(make("span", "consumer-categories-label", "Ngành phổ biến:"));
      const preferred = ["IT phần mềm", "Kế toán / Kiểm toán", "Kinh doanh / Bán hàng", "Hành chính / Văn phòng"];
      const shortOthers = state.industries.filter((x) => !preferred.includes(x) && x.length <= 24);
      const choices = [...preferred.filter((x) => state.industries.includes(x)), ...shortOthers, ...state.industries.filter((x) => !preferred.includes(x) && x.length > 24)].slice(0, 4);
      for (const value of choices) {
        const isSelected = state.filters.industry === value;
        const chipLabel = state.industryCounts?.[value] ? `${value} · ${formatCount(state.industryCounts[value])}` : value;
        const chip = button(chipLabel, `consumer-category${isSelected ? " is-active" : ""}`, () => {
          state.filters.industry = isSelected ? "" : value;
          resetPagination();
          renderJobs(false);
        });
        chip.setAttribute("aria-pressed", String(isSelected));
        categories.append(chip);
      }
      heroCopy.append(categories);
    }

    const artWrap = make("div", "hero-art-wrap");
    const art = document.createElement("img");
    art.src = "/static/tinix-hero.svg";
    art.alt = "";
    art.className = "hero-art";
    art.setAttribute("aria-hidden", "true");
    artWrap.append(art);

    hero.append(heroCopy, artWrap);
    wrap.append(hero);

    // 2. Two-column Discovery Workspace (Filters left, Results right)
    const layout = make("div", "discover-layout");

    const sidebar = make("aside", "filter-sidebar");
    sidebar.setAttribute("aria-label", "Bộ lọc tìm kiếm");
    const advanced = make("details", "consumer-advanced");
    const hasExtra = Object.entries(state.filters).some(([k, v]) => k === "source" ? v !== "all" : Boolean(v));
    advanced.open = window.innerWidth >= 1024 || hasExtra;

    const summary = make("summary", "");
    const sumTitle = make("span", "filter-summary-title");
    sumTitle.append(svgIcon("sliders", 16), make("span", "", "Bộ lọc"));
    summary.append(sumTitle, make("span", "filter-summary-chevron", "▾"));
    advanced.append(summary);

    const fields = make("div", "consumer-extra-fields");

    const sourceWrap = selectField("Nguồn tin", "jobSource", ["all", "published", "historical"], currentSource, null, sourceLabels);
    const sourceSelect = sourceWrap.querySelector("select");
    sourceSelect.name = "source";
    sourceSelect.setAttribute("form", "consumerSearchForm");
    sourceSelect.addEventListener("change", async () => {
      const nextSource = normalizeSource(sourceSelect.value);
      state.filters.source = nextSource;
      if (nextSource === "published") {
        state.filters.representative_only = "";
        state.filters.education = "";
      }
      resetPagination();
      state.jobsRequestId += 1;
      const listEl = $("#jobList");
      if (listEl) renderSkeletons(listEl, 4);
      writeHash("discover", discoverHashParams());
      const ok = await loadJobFilters(nextSource);
      if (ok && state.route === "discover" && normalizeSource(state.filters.source) === nextSource) {
        renderJobs(false);
      }
    });

    const modeOptions = currentSource === "published"
      ? ["title_terms", "contains"]
      : (state.bm25Available
          ? ["bm25", "title_terms", "contains"]
          : (state.titleIndexAvailable ? ["title_terms", "contains"] : ["contains"]));
    const modeWrap = selectField("Cách tìm từ khóa", "jobSearchMode", modeOptions, currentMode, null, searchModeLabels);
    const modeSelect = modeWrap.querySelector("select");
    modeSelect.setAttribute("form", "consumerSearchForm");
    modeSelect.addEventListener("change", () => {
      queryLabel.textContent = ["title_terms", "bm25"].includes(modeSelect.value)
        ? "Từ khóa vị trí"
        : "Từ khóa tìm kiếm";
      state.searchMode = modeSelect.value;
      state.searchModeSelected = true;
      resetPagination();
      loadJobs();
    });

    const industryOptionsLabels = Object.fromEntries(
      state.industries.map((x) => [x, state.industryCounts?.[x] ? `${x} (${formatCount(state.industryCounts[x])})` : x])
    );
    const industryWrap = selectField("Ngành nghề", "jobIndustry", state.industries, state.filters.industry, "Tất cả ngành nghề", industryOptionsLabels);
    const industrySelect = industryWrap.querySelector("select");
    industrySelect.setAttribute("form", "consumerSearchForm");
    industrySelect.addEventListener("change", () => {
      state.filters.industry = industrySelect.value;
      resetPagination();
      writeHash("discover", discoverHashParams());
      loadJobs();
    });

    const yearWrap = selectField("Năm đăng", "jobYear", state.years, state.filters.year, "Tất cả các năm");
    const yearSelect = yearWrap.querySelector("select");
    yearSelect.setAttribute("form", "consumerSearchForm");
    yearSelect.addEventListener("change", () => {
      state.filters.year = yearSelect.value;
      resetPagination();
      writeHash("discover", discoverHashParams());
      loadJobs();
    });

    const companyWrap = make("label", "filter-field");
    companyWrap.append(make("span", "filter-label", "Tên công ty"));
    const companyInput = document.createElement("input");
    companyInput.type = "search";
    companyInput.id = "jobCompany";
    companyInput.name = "company";
    companyInput.maxLength = 80;
    companyInput.value = state.filters.company || "";
    companyInput.placeholder = "Lọc theo tên công ty";
    companyInput.setAttribute("form", "consumerSearchForm");
    companyWrap.append(companyInput);

    const canonicalWrap = make("div", "canonical-filter-wrap");
    const canonicalLabel = make("label", "filter-field canonical-filter");
    const canonicalInput = document.createElement("input");
    canonicalInput.type = "checkbox";
    canonicalInput.id = "jobRepresentativeOnly";
    canonicalInput.disabled = currentSource === "published";
    canonicalInput.checked = currentSource !== "published" && state.filters.representative_only === "true";
    canonicalInput.setAttribute("form", "consumerSearchForm");
    canonicalInput.addEventListener("change", () => {
      state.filters.representative_only = canonicalInput.checked ? "true" : "";
      resetPagination();
      writeHash("discover", discoverHashParams());
      loadJobs();
    });
    canonicalLabel.append(canonicalInput, make("span", "", "Chỉ tin đại diện (478.693)"));
    const canonicalNote = make("p", "filter-field-note canonical-filter-note", "Áp dụng cho kho tin tham khảo");
    canonicalWrap.append(canonicalLabel, canonicalNote);
    if (currentSource === "published") canonicalWrap.hidden = true;

    fields.append(sourceWrap, canonicalWrap, industryWrap);
    const otherFilters = make("details", "filter-search-options filter-other-options");
    otherFilters.open = Boolean(state.filters.company || state.filters.year || (currentSource !== "published" && state.filters.education));
    const otherSummary = make("summary", "");
    otherSummary.append(make("span", "", "Bộ lọc khác"), make("span", "filter-summary-chevron", "▾"));
    const otherFields = make("div", "filter-search-options-body");
    if (state.advancedFiltersAvailable) {
      advancedFilterDefs.forEach(([key, label, id, allLabel]) => {
        if (key === "education" && currentSource === "published") return;
        const options = state.advancedFilterOptions[key] || [];
        if (!options.length) return;
        const field = selectField(label, id, options.map((option) => option.value), state.filters[key], allLabel,
          Object.fromEntries(options.map((option) => [option.value, option.label])));
        if (key === "salary_band") {
          const note = make("p", "filter-field-note", "Khoảng số áp dụng cho lương VNĐ/tháng có đơn vị rõ ràng.");
          note.id = "jobSalaryNote";
          field.append(note);
          field.querySelector("select").setAttribute("aria-describedby", note.id);
        } else if (key === "education" && currentSource === "all") {
          const note = make("p", "filter-field-note", "Tin đã công bố chưa có mục học vấn nên sẽ không khớp khi chọn lọc này.");
          field.append(note);
        }
        const select = field.querySelector("select");
        select.name = key;
        select.setAttribute("form", "consumerSearchForm");
        select.addEventListener("change", () => {
          state.filters[key] = select.value;
          resetPagination();
          writeHash("discover", discoverHashParams());
          loadJobs();
        });
        (key === "education" ? otherFields : fields).append(field);
      });
    }
    otherFields.append(companyWrap, yearWrap);
    otherFilters.append(otherSummary, otherFields);
    advanced.append(fields, otherFilters);

    const filterActions = make("div", "filter-sidebar-actions");
    const applyBtn = make("button", "button button-primary button-sm button-wide", "Áp dụng bộ lọc");
    applyBtn.type = "submit";
    applyBtn.setAttribute("form", "consumerSearchForm");
    const clearBtn = button("Xóa bộ lọc", "button button-quiet button-sm button-wide", clearAllDiscoverFilters);
    filterActions.append(applyBtn, clearBtn);
    advanced.append(filterActions);

    const searchOptions = make("details", "filter-search-options");
    const optSummary = make("summary", "");
    optSummary.append(make("span", "", "Tùy chọn tìm kiếm"), make("span", "filter-summary-chevron", "▾"));
    const optBody = make("div", "filter-search-options-body");
    optBody.append(modeWrap, make("p", "filter-sidebar-note", "Số lượng ngành tính trên toàn nguồn đang chọn. Xếp hạng độ phù hợp và lọc tin đại diện áp dụng cho kho tin tham khảo trước phân trang."));
    searchOptions.append(optSummary, optBody);
    advanced.append(searchOptions);

    sidebar.append(advanced);

    const resultsCol = make("div", "results-column");

    const activeBar = make("div", "active-filters-bar");
    activeBar.id = "activeFiltersBar";
    activeBar.hidden = true;

    const resultsSection = make("section", "results-section");
    resultsSection.setAttribute("aria-labelledby", "resultsHeading");
    const head = make("div", "results-heading");
    const title = make("h2", "section-title", "Danh sách việc làm");
    title.id = "resultsHeading";
    const metaNote = make("span", "results-note");
    metaNote.id = "resultsMetaNote";
    head.append(title, metaNote);

    const list = make("div", "job-list");
    list.id = "jobList";
    list.setAttribute("aria-live", "polite");
    const pager = make("div", "pager-bar");
    pager.id = "jobPager";
    pager.hidden = true;
    resultsSection.append(head, list, pager);

    resultsCol.append(activeBar, resultsSection);
    layout.append(sidebar, resultsCol);
    wrap.append(layout);
    app.replaceChildren(wrap);

    form.addEventListener("submit", (event) => {
      event.preventDefault();
      const submittedSource = normalizeSource($("#jobSource")?.value || state.filters.source || "all");
      state.filters = {
        source: submittedSource,
        representative_only: submittedSource !== "published" && $("#jobRepresentativeOnly")?.checked ? "true" : "",
        q: query.value.trim(),
        location: locInput.value.trim(),
        company: ($("#jobCompany")?.value || "").trim(),
        industry: $("#jobIndustry")?.value || "",
        year: $("#jobYear")?.value || "",
        ...Object.fromEntries(advancedFilterDefs.map(([key, , id]) => [key,
          submittedSource === "published" && key === "education"
            ? ""
            : (state.advancedFiltersAvailable ? ($(`#${id}`)?.value || "") : "")
        ]))
      };
      const selectedMode = $("#jobSearchMode")?.value || state.searchMode;
      state.searchMode = selectedMode;
      state.searchModeSelected = true;
      resetPagination();
      writeHash("discover", discoverHashParams());
      loadJobs();
    });

    renderActiveFilterChips();
    loadJobs();
  }

  async function loadJobs(retriedCursor = false) {
    const list = $("#jobList");
    const pager = $("#jobPager");
    if (!list) return;
    renderActiveFilterChips();
    const requestId = (state.jobsRequestId = (state.jobsRequestId || 0) + 1);
    state.jobsLoading = true;
    renderSkeletons(list, 5);
    pager.replaceChildren();
    pager.hidden = true;
    const metaNote = $("#resultsMetaNote");
    if (metaNote) metaNote.textContent = "Đang tìm kiếm…";

    const source = normalizeSource(state.filters.source);
    const mode = effectiveSearchMode(source);
    const peekPages = state.pageSize <= 20 ? 4 : 3;
    const params = new URLSearchParams({
      source,
      limit: String(state.pageSize),
      peek_pages: String(peekPages)
    });
    Object.entries(state.filters).forEach(([key, value]) => {
      if (!value || key === "source") return;
      if (source === "published" && (key === "representative_only" || key === "education")) return;
      params.set(key, value);
    });
    if (["title_terms", "bm25"].includes(mode)) {
      params.set("search_mode", mode);
    }
    const after = state.pageCursors[state.page];
    if (after) params.set("after", after);

    try {
      const result = await api(`/api/jobs?${params}`);
      if (requestId !== state.jobsRequestId || !list.isConnected) return;
      state.jobs = Array.isArray(result?.items) ? result.items : [];
      state.nextCursor = result?.next_cursor || null;

      const lookahead = Array.isArray(result?.page_cursors)
        ? result.page_cursors
        : (state.nextCursor ? [state.nextCursor] : []);
      lookahead.forEach((cursor, idx) => {
        state.pageCursors[state.page + idx + 1] = cursor;
      });
      const windowMaxPage = state.page + lookahead.length;
      const moreAfterPeek = typeof result?.has_more_after_peek === "boolean"
        ? result.has_more_after_peek
        : Boolean(state.nextCursor && !Array.isArray(result?.page_cursors));
      if (!moreAfterPeek) {
        state.knownMaxPage = windowMaxPage;
        state.hasMoreAfterKnown = false;
        if (typeof result?.window_count === "number") {
          state.exactTotal = (state.page - 1) * state.pageSize + result.window_count;
        } else if (!state.nextCursor) {
          state.exactTotal = (state.page - 1) * state.pageSize + state.jobs.length;
        }
      } else {
        if (windowMaxPage > state.knownMaxPage) state.knownMaxPage = windowMaxPage;
        state.hasMoreAfterKnown = true;
        state.exactTotal = null;
      }

      if (metaNote) {
        const orderNote = source === "all"
          ? (mode === "bm25" && state.filters.q
              ? " · Ưu tiên tin đã công bố, sau đó tin tham khảo theo độ phù hợp"
              : " · Ưu tiên tin đã công bố, sau đó đến tin tham khảo")
          : source === "published"
            ? " · Tin đã công bố"
            : (mode === "bm25" && state.filters.q ? " · Tin tham khảo theo độ phù hợp" : " · Tin tham khảo");
        if (!state.jobs.length) {
          metaNote.textContent = "0 việc làm phù hợp";
        } else {
          const startIdx = (state.page - 1) * state.pageSize + 1;
          const endIdx = startIdx + state.jobs.length - 1;
          if (state.exactTotal !== null && state.knownMaxPage === 1) {
            metaNote.textContent = `Hiển thị ${formatCount(state.jobs.length)} việc làm${orderNote}`;
          } else if (state.exactTotal !== null) {
            metaNote.textContent = `Hiển thị ${formatCount(startIdx)}–${formatCount(endIdx)} / ${formatCount(state.exactTotal)} việc làm · Trang ${state.page}/${state.knownMaxPage}${orderNote}`;
          } else {
            metaNote.textContent = `Hiển thị ${formatCount(startIdx)}–${formatCount(endIdx)} việc làm · Trang ${state.page}${orderNote}`;
          }
        }
      }
      renderJobList(list, state.jobs);
      renderJobPager(pager);
    } catch (error) {
      if (requestId === state.jobsRequestId && error.status === 400 && after && !retriedCursor && list.isConnected) {
        resetPagination();
        return loadJobs(true);
      }
      if (requestId === state.jobsRequestId && list.isConnected) {
        if (metaNote) metaNote.textContent = "";
        showNotice(list, "error", "Chưa tải được kết quả", error.message, loadJobs);
      }
    } finally {
      if (requestId === state.jobsRequestId) state.jobsLoading = false;
    }
  }

  async function loadSavedJobs() {
    const list = $("#jobList");
    const pager = $("#jobPager");
    const metaNote = $("#resultsMetaNote");
    if (!list) return;
    renderSkeletons(list, 3);
    pager.replaceChildren();
    try {
      const result = await api("/api/saved-jobs");
      const items = Array.isArray(result?.items) ? result.items : [];
      state.savedIds = new Set(items.map((item) => jobIdentity(item).saveKey).filter(Boolean));
      const total = Number(result?.total ?? items.length);
      if (metaNote) metaNote.textContent = `${formatCount(total)} tin đã lưu`;
      if (!items.length) {
        showNotice(
          list,
          "empty",
          "Chưa có tin đã lưu",
          "Tìm việc làm bạn quan tâm và nhấn “Lưu tin” để xem lại bất cứ lúc nào.",
          () => setRoute("discover"),
          "Khám phá việc làm"
        );
        return;
      }
      renderJobList(list, items);
    } catch (error) {
      showNotice(list, "error", "Chưa tải được danh sách", error.message, loadSavedJobs);
    }
  }

  function renderJobList(list, jobs) {
    list.replaceChildren();
    if (!jobs.length) {
      const summary = activeFilterSummaryText();
      const msg = summary
        ? `Không có tin khớp với ${summary}. Thử đổi từ khóa hoặc xóa bớt bộ lọc để xem thêm việc làm.`
        : "Thử đổi từ khóa hoặc xóa bớt bộ lọc để xem thêm việc làm.";
      showNotice(list, "empty", "Không tìm thấy tin phù hợp", msg, clearAllDiscoverFilters, "Xóa bộ lọc");
      return;
    }
    jobs.forEach((job) => list.append(jobCard(job)));
  }

  function jobCard(job) {
    const ident = jobIdentity(job);
    const saveKey = ident.saveKey;
    const card = make("article", `job-card${ident.available ? "" : " is-unavailable"}`);
    card.dataset.jobId = ident.id;
    card.dataset.jobSource = ident.source;
    card.dataset.saveKey = saveKey;

    if (!ident.available) {
      const top = make("div", "job-card-main");
      const avatar = make("span", "company-avatar is-muted", "—");
      avatar.setAttribute("aria-hidden", "true");
      const info = make("div", "job-card-info");
      info.append(
        make("h3", "job-title-muted", "Tin không còn hiển thị"),
        make("p", "job-company", "Tin này đã ngừng hiển thị hoặc không còn trong danh sách công khai.")
      );
      const unsaveBtn = button("Bỏ lưu", "button button-secondary save-button");
      unsaveBtn.dataset.saveBtn = saveKey;
      unsaveBtn.setAttribute("aria-label", "Bỏ lưu tin không còn hiển thị");
      unsaveBtn.addEventListener("click", () => toggleSaved(job, unsaveBtn));
      top.append(avatar, info, unsaveBtn);

      const foot = make("div", "job-card-foot");
      const tags = make("div", "job-tags");
      tags.append(make("span", "tag tag-muted", ident.source === "published" ? "Tin đã công bố" : "Tin tham khảo"));
      foot.append(tags);
      card.append(top, foot);
      return card;
    }

    const saved = state.savedIds.has(saveKey);
    const top = make("div", "job-card-main");
    const avatar = make("span", "company-avatar", companyInitials(job.company_name));
    avatar.setAttribute("aria-hidden", "true");
    const info = make("div", "job-card-info");
    const title = button(valueText(job.job_title, "Chưa có tên vị trí"), "job-title-button", () => openJob(job));
    const company = make("p", "job-company", valueText(job.company_name, "Chưa rõ doanh nghiệp"));
    info.append(title, company);

    const save = button("", `button ${saved ? "button-saved" : "button-secondary"} save-button`);
    save.dataset.saveBtn = saveKey;
    save.setAttribute("aria-pressed", String(saved));
    save.setAttribute("aria-label", `${saved ? "Bỏ lưu" : "Lưu"}: ${valueText(job.job_title, "tin tuyển dụng")}`);
    save.append(svgIcon(saved ? "bookmarkFill" : "bookmark", 14), make("span", "", saved ? "Đã lưu" : "Lưu tin"));
    save.addEventListener("click", () => toggleSaved(job, save));
    top.append(avatar, info, save);

    const metaRow = make("div", "job-meta-row");
    const locChip = make("span", `job-meta-chip${job.location ? "" : " is-muted"}`);
    locChip.append(svgIcon("mapPin", 15), make("span", "", valueText(job.location, "Chưa ghi địa điểm")));
    const salaryFormatted = formatSalaryDisplay(job.salary);
    const salaryChip = make("span", `job-meta-chip${salaryFormatted.text && !salaryFormatted.isPlaceholder ? " is-salary" : " is-muted"}`);
    salaryChip.append(svgIcon("wallet", 15), make("span", "", valueText(salaryFormatted.text, "Chưa công bố lương")));
    if (salaryFormatted.title) salaryChip.title = `Dữ liệu gốc: ${salaryFormatted.title}`;
    const expChip = make("span", `job-meta-chip${job.experience_level ? "" : " is-muted"}`);
    expChip.append(svgIcon("briefcase", 15), make("span", "", valueText(job.experience_level, "Chưa ghi kinh nghiệm")));
    metaRow.append(locChip, salaryChip, expChip);

    const tags = make("div", "job-tags");
    if (ident.source === "published") {
      const pubTag = make("span", "tag tag-source-pub");
      const pubDate = job.published_at ? safeDate(job.published_at) : "";
      pubTag.append(svgIcon("check", 12), make("span", "", pubDate && pubDate !== "—" ? `Đã công bố · ${pubDate}` : "Đã công bố"));
      tags.append(pubTag);
      if (job.job_industry) tags.append(make("span", "tag", job.job_industry));
    } else {
      tags.append(make("span", "tag tag-source", "Tham khảo · Tinix"));
      if (job.job_industry) tags.append(make("span", "tag", job.job_industry));
      if (job.year) tags.append(make("span", "tag tag-muted", `Năm ${job.year}`));
    }

    card.append(top, metaRow);
    if (tags.children.length) {
      const foot = make("div", "job-card-foot");
      foot.append(tags);
      card.append(foot);
    }
    return card;
  }

  function renderJobPager(pager) {
    pager.className = "pager-bar";
    pager.replaceChildren();
    if (!state.jobs.length) {
      pager.hidden = true;
      return;
    }
    pager.hidden = false;
    const startIdx = (state.page - 1) * state.pageSize + 1;
    const endIdx = startIdx + state.jobs.length - 1;
    const isSinglePage = state.page === 1 && state.knownMaxPage === 1 && !state.hasMoreAfterKnown;
    if (isSinglePage && state.pageSize === 20) {
      pager.classList.add("is-single");
      pager.append(make("span", "pager-summary", `Hiển thị tất cả ${formatCount(state.jobs.length)} việc làm`));
      return;
    }

    const summaryText = state.exactTotal !== null
      ? `Hiển thị ${formatCount(startIdx)}–${formatCount(endIdx)} trong ${formatCount(state.exactTotal)} việc làm`
      : `Hiển thị ${formatCount(startIdx)}–${formatCount(endIdx)} việc làm`;
    const summaryEl = make("span", "pager-summary", summaryText);

    const navEl = make("nav", "pager-nav");
    navEl.setAttribute("aria-label", "Phân trang danh sách việc làm");

    const prevBtn = make("button", "pager-btn pager-step");
    prevBtn.type = "button";
    prevBtn.setAttribute("aria-label", "Trang trước");
    prevBtn.disabled = state.page <= 1;
    prevBtn.append(svgIcon("chevronLeft", 15), make("span", "pager-step-label", "Trước"));
    prevBtn.addEventListener("click", () => goToJobPage(state.page - 1));
    navEl.append(prevBtn);

    const compact = typeof window.matchMedia === "function" && window.matchMedia("(max-width: 520px)").matches;
    const tokens = buildPageTokens(state.page, state.knownMaxPage, state.hasMoreAfterKnown, compact);
    tokens.forEach((token) => {
      if (token === "ellipsis") {
        const el = make("span", "pager-ellipsis", "…");
        el.setAttribute("aria-hidden", "true");
        navEl.append(el);
        return;
      }
      const isActive = token === state.page;
      const numBtn = make("button", `pager-btn pager-num${isActive ? " is-active" : ""}`, String(token));
      numBtn.type = "button";
      if (isActive) {
        numBtn.setAttribute("aria-current", "page");
        numBtn.setAttribute("aria-label", `Trang ${token}, trang hiện tại`);
      } else {
        numBtn.setAttribute("aria-label", `Đến trang ${token}`);
        numBtn.disabled = !Object.prototype.hasOwnProperty.call(state.pageCursors, token);
        numBtn.addEventListener("click", () => goToJobPage(token));
      }
      navEl.append(numBtn);
    });

    const nextBtn = make("button", "pager-btn pager-step");
    nextBtn.type = "button";
    nextBtn.setAttribute("aria-label", "Trang sau");
    nextBtn.disabled = !Object.prototype.hasOwnProperty.call(state.pageCursors, state.page + 1);
    nextBtn.append(make("span", "pager-step-label", "Sau"), svgIcon("chevronRight", 15));
    nextBtn.addEventListener("click", () => goToJobPage(state.page + 1));
    navEl.append(nextBtn);

    const sizeEl = make("div", "pager-size");
    sizeEl.append(make("span", "pager-size-label", "Mỗi trang"));
    const sizeGroup = make("div", "pager-size-group");
    sizeGroup.setAttribute("role", "group");
    sizeGroup.setAttribute("aria-label", "Số tin mỗi trang");
    [20, 30, 50].forEach((size) => {
      const isActive = size === state.pageSize;
      const sizeBtn = make("button", `pager-size-btn${isActive ? " is-active" : ""}`, String(size));
      sizeBtn.type = "button";
      sizeBtn.setAttribute("aria-pressed", String(isActive));
      sizeBtn.addEventListener("click", () => {
        if (size === state.pageSize || state.jobsLoading) return;
        state.pageSize = size;
        resetPagination();
        loadJobs();
        scrollToJobResults();
      });
      sizeGroup.append(sizeBtn);
    });
    sizeEl.append(sizeGroup);

    pager.append(summaryEl, navEl, sizeEl);
  }

  function syncSaveButtons(idKey, saved, jobTitle) {
    document.querySelectorAll(`[data-save-btn="${CSS.escape(idKey)}"]`).forEach((btn) => {
      const inDialog = Boolean(btn.closest("#jobDialog"));
      btn.replaceChildren(
        svgIcon(saved ? "bookmarkFill" : "bookmark", 14),
        make("span", "", saved ? (inDialog ? "Đã lưu tin" : "Đã lưu") : "Lưu tin")
      );
      btn.classList.toggle("button-saved", saved);
      btn.classList.toggle("button-secondary", !saved);
      btn.setAttribute("aria-pressed", String(saved));
      btn.setAttribute("aria-label", `${saved ? "Bỏ lưu" : "Lưu"}: ${valueText(jobTitle, "tin tuyển dụng")}`);
    });
  }

  async function toggleSaved(job, triggerBtn) {
    if (!state.user) {
      openLogin();
      return;
    }
    const ident = jobIdentity(job);
    const saveKey = ident.saveKey;
    if (!saveKey || savingIds.has(saveKey)) return;
    savingIds.add(saveKey);
    if (triggerBtn) triggerBtn.disabled = true;
    const wasSaved = state.savedIds.has(saveKey);
    try {
      await api(`/api/saved-jobs/${encodeURIComponent(saveKey)}`, {
        method: wasSaved ? "DELETE" : "PUT",
        write: true
      });
      const nowSaved = !wasSaved;
      if (nowSaved) state.savedIds.add(saveKey);
      else state.savedIds.delete(saveKey);
      syncSaveButtons(saveKey, nowSaved, job?.job_title);

      if (state.route === "saved" && !nowSaved) {
        const card = document.querySelector(`.job-card[data-save-key="${CSS.escape(saveKey)}"]`);
        if (card) card.remove();
        const remaining = document.querySelectorAll("#jobList .job-card").length;
        const metaNote = $("#resultsMetaNote");
        if (metaNote) metaNote.textContent = `${formatCount(remaining)} tin đã lưu`;
        if (!remaining) {
          const list = $("#jobList");
          if (list) {
            showNotice(
              list,
              "empty",
              "Chưa có tin đã lưu",
              "Tìm việc làm bạn quan tâm và nhấn “Lưu tin” để xem lại bất cứ lúc nào.",
              () => setRoute("discover"),
              "Khám phá việc làm"
            );
          }
        }
      }
      announce(nowSaved ? "Đã lưu tin vào danh sách cá nhân." : "Đã bỏ lưu tin.", "success");
    } catch (error) {
      if (error.status === 404 && !wasSaved) {
        announce("Tin không còn hiển thị.", "info");
        if (state.route === "discover") loadJobs();
      } else {
        announce(error.message, "error");
      }
    } finally {
      savingIds.delete(saveKey);
      if (triggerBtn && triggerBtn.isConnected) triggerBtn.disabled = false;
    }
  }

  async function unsaveSavedItem(item, onRemoved = null) {
    if (!state.user) {
      openLogin();
      return;
    }
    const ident = jobIdentity(item);
    const saveKey = ident.saveKey;
    if (!saveKey || savingIds.has(saveKey)) return;
    savingIds.add(saveKey);
    try {
      await api(`/api/saved-jobs/${encodeURIComponent(saveKey)}`, {
        method: "DELETE",
        write: true
      });
      state.savedIds.delete(saveKey);
      syncSaveButtons(saveKey, false, item?.job_title);
      announce("Đã bỏ lưu tin.", "success");
      if (typeof onRemoved === "function") onRemoved();
    } catch (error) {
      announce(error.message, "error");
    } finally {
      savingIds.delete(saveKey);
    }
  }

  async function openJob(jobOrId, sourceHint = null) {
    const ident = jobIdentity(jobOrId, sourceHint);
    if (!ident.id) return;
    if (!ident.available) {
      announce("Tin không còn hiển thị.", "info");
      return;
    }
    const reqId = (state.openJobRequestId = (state.openJobRequestId || 0) + 1);
    state.openJobId = ident.id;
    state.openJobKey = ident.saveKey;
    const body = $("#jobDialogBody");
    body.replaceChildren();
    const loading = make("div", "dialog-form");
    const heading = make("h2", "", "Đang tải chi tiết tin…");
    heading.id = "jobDialogTitle";
    loading.append(make("p", "eyebrow", ident.source === "published" ? "TIN ĐÃ CÔNG BỐ" : "TIN THAM KHẢO · 2022–2026"), heading);
    body.append(loading);
    openDialog("jobDialog");
    try {
      if (ident.source === "published") {
        const row = await api(`/api/published-jobs/${encodeURIComponent(ident.id)}`);
        if (reqId !== state.openJobRequestId) return;
        renderPublishedJobDetail(body, row || {}, ident);
      } else {
        const result = await api(`/api/jobs/${encodeURIComponent(ident.id)}`);
        if (reqId !== state.openJobRequestId) return;
        renderJobDetail(body, result?.job || {}, result || {}, ident);
      }
    } catch (error) {
      if (reqId !== state.openJobRequestId) return;
      if (error.status === 404) {
        const dlg = $("#jobDialog");
        if (dlg?.open) dlg.close();
        body.replaceChildren();
        announce("Tin không còn hiển thị.", "info");
        if (state.route === "discover") loadJobs();
        else if (state.route === "saved") loadSavedJobs();
        else if (state.route === "overview") renderRoute();
        return;
      }
      showNotice(body, "error", "Chưa mở được tin", error.message, () => openJob(ident));
    }
  }

  function renderPublishedJobDetail(body, row, ident) {
    const content = row.content || {};
    const saveKey = ident.saveKey;
    const saved = state.savedIds.has(saveKey);
    const jobObj = { ...content, id: ident.id, job_id: saveKey, source: "published", published_at: row.published_at };
    body.replaceChildren();

    const head = make("div", "detail-header");
    const titleWrap = make("div", "");
    const title = make("h2", "", valueText(content.job_title, "Chi tiết tin tuyển dụng"));
    title.id = "jobDialogTitle";
    titleWrap.append(
      make("p", "eyebrow", "TIN ĐÃ CÔNG BỐ"),
      title,
      make("p", "detail-company", valueText(content.company_name, "Chưa rõ doanh nghiệp"))
    );
    const close = button("", "icon-button dialog-close", () => $("#jobDialog").close());
    close.setAttribute("aria-label", "Đóng chi tiết tin");
    close.append(svgIcon("x", 20));
    head.append(titleWrap, close);

    const actions = make("div", "detail-actions");
    const saveBtn = button("", `button ${saved ? "button-saved" : "button-secondary"}`);
    saveBtn.dataset.saveBtn = saveKey;
    saveBtn.setAttribute("aria-pressed", String(saved));
    saveBtn.append(svgIcon(saved ? "bookmarkFill" : "bookmark", 15), make("span", "", saved ? "Đã lưu tin" : "Lưu tin"));
    saveBtn.addEventListener("click", () => toggleSaved(jobObj, saveBtn));
    actions.append(saveBtn);

    const pubDate = row.published_at ? safeDate(row.published_at) : "—";
    const scopeNote = make(
      "p",
      "detail-scope-note",
      `Tin do người dùng gửi và đã được duyệt hiển thị. Công bố: ${pubDate}. Hệ thống chưa xác minh doanh nghiệp hoặc tình trạng còn tuyển.`
    );

    const highlights = renderHighlights([
      ["mapPin", "Địa điểm", content.location],
      ["wallet", "Mức lương", formatSalaryDisplay(content.salary)],
      ["briefcase", "Kinh nghiệm", content.experience_level],
      ["building", "Ngành nghề", content.job_industry],
      ["calendar", "Năm đăng", content.year],
      ["check", "Ngày công bố", pubDate]
    ]);

    const proseGroup = make("div", "detail-prose-group");
    const sections = [
      ["job_description", "Mô tả công việc"],
      ["requirements", "Yêu cầu ứng viên"]
    ];
    if (content.benefits) sections.push(["benefits", "Quyền lợi"]);
    sections.forEach(([key, label]) => {
      const sec = make("section", "detail-prose-section");
      sec.append(
        make("h3", "", label),
        make("p", "detail-prose-text", readableText(content[key]) || "Chưa có thông tin")
      );
      proseGroup.append(sec);
    });

    body.append(head, actions, scopeNote, highlights, proseGroup);

    if (content.job_industry) {
      const relatedSection = make("section", "detail-prose-section detail-related-section");
      relatedSection.append(make("h3", "", "Khám phá thêm"));
      const shortcuts = make("div", "related-shortcuts");
      const industryBtn = button("", "button button-secondary button-sm", () => {
        $("#jobDialog")?.close();
        openDiscoverWithFilters({ source: "all", industry: content.job_industry });
      });
      industryBtn.append(svgIcon("search", 14), make("span", "", `Xem thêm ngành ${content.job_industry}`));
      shortcuts.append(industryBtn);
      relatedSection.append(shortcuts);
      body.append(relatedSection);
    }
  }

  function renderJobDetail(body, job, result, ident = null) {
    const resolved = ident || jobIdentity({ ...job, source: "historical" });
    const idKey = resolved.saveKey;
    const jobObj = { ...job, id: resolved.id, job_id: idKey, source: "historical" };
    const saved = state.savedIds.has(idKey);
    body.replaceChildren();

    const head = make("div", "detail-header");
    const titleWrap = make("div", "");
    const title = make("h2", "", valueText(job.job_title, "Chi tiết tin tuyển dụng"));
    title.id = "jobDialogTitle";
    titleWrap.append(
      make("p", "eyebrow", "TIN THAM KHẢO · 2022–2026"),
      title,
      make("p", "detail-company", valueText(job.company_name, "Chưa rõ doanh nghiệp"))
    );
    const close = button("", "icon-button dialog-close", () => $("#jobDialog").close());
    close.setAttribute("aria-label", "Đóng chi tiết tin");
    close.append(svgIcon("x", 20));
    head.append(titleWrap, close);

    const actions = make("div", "detail-actions");
    const saveBtn = button("", `button ${saved ? "button-saved" : "button-secondary"}`);
    saveBtn.dataset.saveBtn = idKey;
    saveBtn.setAttribute("aria-pressed", String(saved));
    saveBtn.append(svgIcon(saved ? "bookmarkFill" : "bookmark", 15), make("span", "", saved ? "Đã lưu tin" : "Lưu tin"));
    saveBtn.addEventListener("click", () => toggleSaved(jobObj, saveBtn));
    actions.append(saveBtn);

    const scopeNote = make("p", "detail-scope-note", "Tin lưu trữ để tham khảo yêu cầu và mức lương, chưa xác nhận còn nhận hồ sơ.");

    const highlights = renderHighlights([
      ["mapPin", "Địa điểm", job.location],
      ["wallet", "Mức lương", formatSalaryDisplay(job.salary)],
      ["briefcase", "Kinh nghiệm", job.experience_level],
      ["building", "Ngành nghề", job.job_industry],
      ["calendar", "Năm đăng", job.year],
      ["graduation", "Học vấn", job.education_level]
    ]);

    const proseGroup = make("div", "detail-prose-group");
    [
      ["job_description", "Mô tả công việc"],
      ["requirements", "Yêu cầu ứng viên"],
      ["benefits", "Quyền lợi"]
    ].forEach(([key, label]) => {
      const sec = make("section", "detail-prose-section");
      sec.append(
        make("h3", "", label),
        make("p", "detail-prose-text", readableText(job[key]) || "Chưa có thông tin")
      );
      proseGroup.append(sec);
    });

    const clusters = Array.isArray(result.clusters) ? result.clusters : [];
    const applyQuickDiscoverFilter = (patch) => {
      $("#jobDialog")?.close();
      state.filters = { ...emptyJobFilters(), ...patch };
      state.filters.industry = canonicalIndustry(state.filters.industry);
      resetPagination();
      if (state.route === "discover") renderJobs(false);
      else setRoute("discover");
    };

    body.append(head, actions, scopeNote, highlights, proseGroup);

    if (clusters.length > 0 || job.job_industry || job.year) {
      const relatedSection = make("section", "detail-prose-section detail-related-section");
      relatedSection.append(make("h3", "", clusters.length ? "Tin cùng công ty" : "Khám phá thêm"));

      if (clusters.length) {
        clusters.forEach((cluster) => {
          const row = make("div", "related-cluster-row");
          const copy = make("div", "related-cluster-copy");
          copy.append(svgIcon("layers", 17));
          const textWrap = make("div", "");
          textWrap.append(
            make("strong", "", `Có ${formatCount(cluster.cluster_size)} tin đăng tương tự cùng công ty`),
            make("small", "", job.year ? `Nhóm tin gần nội dung trong năm ${job.year}` : "Nhóm tin gần nội dung để bạn tiện so sánh")
          );
          copy.append(textWrap);
          const viewBtn = button("Xem các tin này", "button button-secondary button-sm", () => openPublishedCluster(cluster.cluster_id, job.id));
          row.append(copy, viewBtn);
          relatedSection.append(row);
        });
      }

      if (job.job_industry || (clusters.length === 0 && job.year)) {
        const shortcuts = make("div", "related-shortcuts");
        if (job.job_industry) {
          const industryBtn = button("", "button button-secondary button-sm", () => applyQuickDiscoverFilter({ industry: job.job_industry }));
          industryBtn.append(svgIcon("search", 14), make("span", "", `Xem thêm ngành ${job.job_industry}`));
          shortcuts.append(industryBtn);
        }
        if (clusters.length === 0 && job.year) {
          const yearPatch = job.job_industry
            ? { industry: job.job_industry, year: String(job.year) }
            : { year: String(job.year) };
          const yearLabel = job.job_industry
            ? `Ngành ${job.job_industry} · Năm ${job.year}`
            : `Xem việc làm năm ${job.year}`;
          const yearBtn = button("", "button button-secondary button-sm", () => applyQuickDiscoverFilter(yearPatch));
          yearBtn.append(svgIcon("calendar", 14), make("span", "", yearLabel));
          shortcuts.append(yearBtn);
        }
        relatedSection.append(shortcuts);
      }

      body.append(relatedSection);
    }

    if (isStaff()) {
      const tech = make("details", "details-tech");
      tech.append(make("summary", "", "Thông tin kỹ thuật (nhân sự)"));
      const techBody = make("div", "details-tech-body");
      techBody.append(
        make("span", "", `Mã tin nguồn: ${valueText(job.id)}`),
        make("span", "", `Mã đại diện chính xác: ${valueText(result.exact_canonical_id, "Chưa có")}`)
      );
      if (clusters.length) {
        clusters.forEach((cluster) => {
          techBody.append(make("span", "", `cluster_id: ${valueText(cluster.cluster_id)} · canonical_id: ${valueText(cluster.canonical_id)}`));
        });
      }
      tech.append(techBody);
      body.append(tech);
    }
  }

  async function openPublishedCluster(clusterId, returnJobId = null) {
    const body = $("#jobDialogBody");
    body.replaceChildren(make("p", "muted-text", "Đang tải các tin cùng công ty…"));
    try {
      const cluster = await api(`/api/auto-clusters/${encodeURIComponent(clusterId)}`);
      const head = make("div", "detail-header");
      const wrap = make("div", "");
      if (returnJobId !== null && returnJobId !== undefined) {
        const backBtn = button("", "button button-quiet button-sm related-back-btn", () => openJob(returnJobId));
        backBtn.append(svgIcon("arrowLeft", 15), make("span", "", "Quay lại tin vừa xem"));
        wrap.append(backBtn);
      }
      const title = make("h2", "", `Các tin tương tự (${formatCount(cluster.cluster_size)} tin)`);
      title.id = "jobDialogTitle";
      wrap.append(
        make("p", "eyebrow", "TIN CÙNG CÔNG TY"),
        title,
        make("p", "detail-company", `${valueText(cluster.company_key)}${cluster.year ? ` · Năm ${cluster.year}` : ""}`)
      );
      const close = button("", "icon-button dialog-close", () => $("#jobDialog").close());
      close.setAttribute("aria-label", "Đóng");
      close.append(svgIcon("x", 20));
      head.append(wrap, close);
      body.replaceChildren(head);
      body.append(make("p", "detail-scope-note", "Các tin có nội dung gần nhau được gom tự động để bạn tiện so sánh."));

      const members = Array.isArray(cluster.members) ? cluster.members : [];
      const canonical = members.find((m) => m.is_canonical) || members[0];
      const list = make("div", "job-list");
      list.style.marginTop = "12px";
      for (const job of members) {
        const card = make("article", "job-card");
        const tags = make("div", "job-tags");
        if (isStaff()) {
          tags.append(make("span", `tag ${job.is_canonical ? "tag-source-pub" : "tag-muted"}`, job.is_canonical ? "Tin đại diện" : "Tin thành viên"));
        }
        if (canonical && !job.is_canonical) {
          if (String(job.location || "") !== String(canonical.location || "")) tags.append(make("span", "tag tag-warm", "Khác địa điểm"));
          if (String(job.experience_level || "") !== String(canonical.experience_level || "")) tags.append(make("span", "tag tag-warm", "Khác kinh nghiệm"));
        }
        if (tags.children.length) card.append(tags);
        const salaryText = job.salary ? formatSalaryDisplay(job.salary).text : "";
        const metaParts = [valueText(job.location, "Chưa ghi địa điểm"), valueText(job.experience_level, "Chưa ghi kinh nghiệm")];
        if (salaryText) metaParts.push(salaryText);
        card.append(
          make("div", "", button(valueText(job.job_title), "job-title-button", () => openJob(job.id))),
          make("p", "muted-text", metaParts.join(" · "))
        );
        list.append(card);
      }
      body.append(list);
      if (cluster.truncated_count) {
        body.append(make("p", "field-hint", `Đang hiển thị ${formatCount(members.length)} trong tổng số ${formatCount(cluster.cluster_size)} tin.`));
      }
      if (isStaff()) {
        const tech = make("details", "details-tech");
        tech.append(
          make("summary", "", "Thông tin kỹ thuật (nhân sự)"),
          make("div", "details-tech-body", `cluster_id: ${valueText(cluster.cluster_id)} · canonical_id: ${valueText(cluster.canonical_id)}`)
        );
        body.append(tech);
      }
    } catch (error) {
      showNotice(body, "error", "Chưa tải được các tin cùng công ty", error.message, () => openPublishedCluster(clusterId, returnJobId));
    }
  }

  function syncDialogScrollLock() {
    const anyOpen = Boolean(document.querySelector("dialog[open]"));
    document.body.classList.toggle("dialog-open", anyOpen);
  }

  function openDialog(id, focusSelector) {
    const dialog = $(`#${id}`);
    if (!dialog) return;
    if (!dialog.open) {
      const opener = document.activeElement;
      if (opener && opener instanceof HTMLElement) dialogFocusReturn.set(id, opener);
      dialog.showModal();
      syncDialogScrollLock();
    }
    if (focusSelector) requestAnimationFrame(() => $(focusSelector, dialog)?.focus());
  }

  function confirmAction({
    eyebrow = "XÁC NHẬN THAO TÁC",
    title = "Xác nhận thay đổi",
    message = "",
    confirmLabel = "Xác nhận",
    cancelLabel = "Hủy",
    danger = false
  }) {
    const dialog = $("#confirmDialog");
    if (!dialog) return Promise.resolve(false);
    $("#confirmEyebrow").textContent = eyebrow;
    $("#confirmTitle").textContent = title;
    $("#confirmMessage").textContent = message;
    const acceptBtn = $("#confirmAcceptBtn");
    const cancelBtn = $("#confirmCancelBtn");
    const closeBtn = $("#confirmCloseBtn");
    acceptBtn.textContent = confirmLabel;
    cancelBtn.textContent = cancelLabel;
    acceptBtn.className = `button ${danger ? "button-danger-solid" : "button-primary"}`;

    return new Promise((resolve) => {
      let settled = false;
      const done = (result) => {
        if (settled) return;
        settled = true;
        acceptBtn.removeEventListener("click", onAccept);
        cancelBtn.removeEventListener("click", onCancel);
        closeBtn.removeEventListener("click", onCancel);
        dialog.removeEventListener("cancel", onCancelEvent);
        dialog.removeEventListener("close", onClose);
        if (dialog.open) dialog.close();
        resolve(result);
      };
      const onAccept = () => done(true);
      const onCancel = () => done(false);
      const onCancelEvent = () => done(false);
      const onClose = () => done(false);
      acceptBtn.addEventListener("click", onAccept);
      cancelBtn.addEventListener("click", onCancel);
      closeBtn.addEventListener("click", onCancel);
      dialog.addEventListener("cancel", onCancelEvent);
      dialog.addEventListener("close", onClose);
      openDialog("confirmDialog", "#confirmAcceptBtn");
    });
  }

  function openLogin(prefillUsername = "") {
    $("#loginError").hidden = true;
    $("#loginForm").reset();
    if (prefillUsername) $("#loginUsername").value = prefillUsername;
    openDialog("loginDialog", prefillUsername ? "#loginPassword" : "#loginUsername");
  }

  function announce(message, kind = "info") {
    toastRegion.replaceChildren();
    const toast = make("div", `toast toast-${kind}`, message);
    toast.setAttribute("role", kind === "error" ? "alert" : "status");
    toastRegion.append(toast);
    window.setTimeout(() => { if (toast.parentNode) toast.remove(); }, 5000);
  }

  async function logout(switchRole = false) {
    try {
      await api("/api/auth/logout", { method: "POST", write: true });
    } catch (error) {
      announce(error.message, "error");
      return;
    }
    ["workflowDialog", "jobDialog", "infoDialog"].forEach((id) => {
      const dialog = document.getElementById(id);
      if (dialog) {
        if (dialog.open) dialog.close();
        const body = dialog.querySelector(".detail-dialog-body");
        if (body) body.replaceChildren();
      }
    });
    if (state.demoWorkspace) {
      location.replace(switchRole === true ? "/?login=1" : "/");
      return;
    }
    state.user = null;
    state.csrfToken = null;
    state.savedIds.clear();
    resetPagination();
    if (location.pathname !== "/") {
      location.replace("/#discover");
      return;
    }
    state.route = "discover";
    history.replaceState(null, "", "#discover");
    renderChrome();
    renderRoute();
    announce("Đã đăng xuất.", "success");
  }

  function closeMobileNav() {
    $("#sidebar").classList.remove("sidebar-open");
    const backdrop = $("#mobileBackdrop");
    if (backdrop) backdrop.hidden = true;
    $("#mobileNavToggle").setAttribute("aria-expanded", "false");
  }

  function bindDialogs() {
    document.querySelectorAll("[data-close-dialog]").forEach((control) => {
      control.addEventListener("click", () => control.closest("dialog")?.close());
    });
    document.querySelectorAll("[data-toggle-password]").forEach((control) => {
      control.addEventListener("click", () => {
        const input = $(`#${control.dataset.togglePassword}`);
        if (!input) return;
        const showing = input.type === "text";
        input.type = showing ? "password" : "text";
        control.textContent = showing ? "Hiện" : "Ẩn";
        control.setAttribute("aria-label", showing ? "Hiện mật khẩu" : "Ẩn mật khẩu");
      });
    });
    const switchBtn = $("#switchToRegister");
    if (switchBtn) {
      switchBtn.addEventListener("click", () => {
        $("#loginDialog").close();
        window.TinixWorkflow.registration(api, announce);
      });
    }
    $("#loginForm").addEventListener("submit", login);
    $("#passwordForm").addEventListener("submit", changePassword);
    $("#createUserForm").addEventListener("submit", createUser);
    $("#confirmPublish").addEventListener("click", publish);
    enhanceSelect($("#newUserRole"));
    document.querySelectorAll("dialog").forEach((dialog) => {
      dialog.addEventListener("click", (event) => {
        if (event.target === dialog && dialog.id !== "confirmDialog") dialog.close();
      });
      dialog.addEventListener("close", () => {
        syncDialogScrollLock();
        const opener = dialogFocusReturn.get(dialog.id);
        dialogFocusReturn.delete(dialog.id);
        if (opener && opener.isConnected) requestAnimationFrame(() => opener.focus());
      });
    });
  }

  function renderDemoLogin(roles) {
    const panel = $("#demoLoginPanel");
    const container = $("#demoLoginButtons");
    container.replaceChildren();
    for (const role of (roles || [])) {
      if (!Object.hasOwn(roleLabels, role)) continue;
      const b = button("", "button button-secondary", async () => {
        const controls = container.querySelectorAll("button");
        controls.forEach((btn) => { btn.disabled = true; });
        const errorBox = $("#loginError");
        errorBox.hidden = true;
        try {
          await api("/api/auth/login", { method: "POST", body: JSON.stringify({ demo_role: role }) });
          location.assign(role === "viewer" ? "/app" : "/admin");
        } catch (error) {
          errorBox.textContent = error.message;
          errorBox.hidden = false;
          controls.forEach((btn) => { btn.disabled = false; });
        }
      });
      b.append(svgIcon(roleIcons[role] || "user", 15), make("span", "", roleLabels[role]));
      container.append(b);
    }
    if (location.protocol === "https:" && container.childElementCount) {
      panel.querySelector("p").textContent = "Dùng thử trong 60 phút. Để tiếp tục với tin vừa gửi, mở menu tài khoản và chọn “Đổi vai trò trải nghiệm”. Chỉ nhập dữ liệu mẫu.";
    }
    panel.hidden = !container.childElementCount;
  }

  async function login(event) {
    event.preventDefault();
    const form = event.currentTarget;
    const errorBox = $("#loginError");
    errorBox.hidden = true;
    const username = $("#loginUsername").value.trim();
    const password = $("#loginPassword").value;
    if (!username || !password) {
      errorBox.textContent = "Vui lòng nhập đầy đủ tên đăng nhập và mật khẩu.";
      errorBox.hidden = false;
      return;
    }
    const submit = $("button[type=submit]", form);
    submit.disabled = true;
    submit.textContent = "Đang đăng nhập…";
    try {
      const data = await api("/api/auth/login", {
        method: "POST",
        body: JSON.stringify({ username, password })
      });
      state.user = data.user;
      state.csrfToken = data.csrf_token;
      form.reset();
      $("#loginDialog").close();
      const next = new URLSearchParams(location.search).get("next");
      if (["/app", "/admin"].includes(next)) {
        location.href = next;
        return;
      }
      renderChrome();
      try {
        const saved = await api("/api/saved-jobs");
        state.savedIds = new Set((saved.items || []).map((item) => jobIdentity(item).saveKey).filter(Boolean));
      } catch (_error) {
        state.savedIds.clear();
      }
      renderRoute();
      announce(`Đã đăng nhập với vai trò ${roleLabels[state.user.role] || state.user.role}.`, "success");
    } catch (error) {
      errorBox.textContent = error.status === 401 ? "Tên đăng nhập hoặc mật khẩu chưa đúng." : error.message;
      errorBox.hidden = false;
      $("#loginPassword").select();
    } finally {
      submit.disabled = false;
      submit.textContent = "Đăng nhập";
    }
  }

  async function changePassword(event) {
    event.preventDefault();
    const form = event.currentTarget;
    const errorBox = $("#passwordError");
    const submit = $("button[type=submit]", form);
    errorBox.hidden = true;
    const current_password = $("#currentPassword").value;
    const new_password = $("#newPassword").value;
    if (new_password.length < 10) {
      errorBox.textContent = "Mật khẩu mới cần ít nhất 10 ký tự.";
      errorBox.hidden = false;
      return;
    }
    submit.disabled = true;
    submit.textContent = "Đang cập nhật…";
    try {
      await api("/api/auth/password", {
        method: "POST",
        body: JSON.stringify({ current_password, new_password }),
        write: true
      });
      $("#passwordDialog").close();
      form.reset();
      announce("Đã cập nhật mật khẩu.", "success");
    } catch (error) {
      errorBox.textContent = error.message;
      errorBox.hidden = false;
    } finally {
      submit.disabled = false;
      submit.textContent = "Cập nhật mật khẩu";
    }
  }

  /* Legacy Tinix pair review (separate from new user submissions queue) */
  async function renderReview() {
    const section = pageFrame(
      "DỮ LIỆU NGUỒN TINIX",
      "Rà soát cặp nghi trùng (dữ liệu Tinix 2022–2026)",
      "Khu vực này tách biệt khỏi hàng chờ tin mới. Đối chiếu hai hồ sơ lịch sử được hệ thống đưa vào danh sách và ghi rõ lý do trước khi lưu."
    );
    const filterCard = make("section", "filter-card review-filters");
    const grid = make("div", "filter-grid");
    const runField = selectField("Lần chạy", "pairRun", state.runs, state.pairFilters.run_id, "Chọn lần chạy");
    const algorithmField = selectField(
      "Mức ưu tiên",
      "pairAlgorithm",
      ["high", "review_needed"],
      state.pairFilters.algorithm,
      "Tất cả mức ưu tiên",
      { high: "Độ tương đồng cao", review_needed: "Cần rà soát" }
    );
    const reviewField = selectField(
      "Trạng thái rà soát",
      "pairReview",
      ["pending", "merged", "kept_separate", "uncertain"],
      state.pairFilters.review,
      "Tất cả trạng thái",
      reviewLabels
    );
    const companyWrap = make("label", "filter-field");
    companyWrap.append(make("span", "filter-label", "Tên doanh nghiệp"));
    const company = document.createElement("input");
    company.id = "pairCompany";
    company.value = state.pairFilters.company;
    company.placeholder = "Lọc theo tên";
    companyWrap.append(company);
    const crossWrap = make("label", "checkbox-field");
    const cross = document.createElement("input");
    cross.type = "checkbox";
    cross.id = "pairCross";
    cross.checked = state.pairFilters.cross;
    crossWrap.append(cross, make("span", "", "Khác ngành"));
    grid.append(runField, algorithmField, reviewField, companyWrap, crossWrap);
    filterCard.append(make("div", "filter-heading", "Bộ lọc cặp nghi trùng (nguồn Tinix)"), grid);

    const results = make("div", "review-layout");
    results.id = "reviewLayout";
    const queuePane = make("section", "review-queue");
    queuePane.setAttribute("aria-label", "Hàng chờ rà soát");
    queuePane.id = "reviewQueue";
    const detailPane = make("section", "review-detail");
    detailPane.id = "reviewDetail";
    results.append(queuePane, detailPane);
    section.append(filterCard, results);

    ["pairRun", "pairAlgorithm", "pairReview", "pairCompany", "pairCross"].forEach((id) => {
      const node = $(`#${id}`);
      node.addEventListener("change", () => {
        state.pairFilters = {
          run_id: $("#pairRun").value,
          algorithm: $("#pairAlgorithm").value || "all",
          review: $("#pairReview").value || "all",
          company: $("#pairCompany").value.trim(),
          cross: $("#pairCross").checked
        };
        state.selectedPairId = null;
        state.selectedPair = null;
        loadPairs();
      });
    });

    showNotice(queuePane, "loading", "Đang tải hàng chờ", "Đang lấy danh sách lần chạy và cặp tin.");
    detailPane.append(make("div", "review-placeholder", "Chọn một cặp tin ở cột trái để đối chiếu hai hồ sơ."));
    try {
      const runs = await api("/api/runs");
      state.runs = Array.isArray(runs) ? runs : [];
      if (state.runs.length && !state.runs.includes(state.pairFilters.run_id)) state.pairFilters.run_id = state.runs[0];
      const runSelect = $("#pairRun");
      if (runSelect) rebuildSelect(runSelect, state.runs, state.pairFilters.run_id, "Chọn lần chạy");
    } catch (error) {
      showNotice(queuePane, "error", "Chưa tải được danh sách lần chạy", error.message, renderReview);
      return;
    }
    loadPairs();
  }

  function rebuildSelect(select, values, selected, allLabel) {
    const all = document.createElement("option");
    all.value = "";
    all.textContent = allLabel;
    select.replaceChildren(all);
    values.forEach((value) => {
      const option = document.createElement("option");
      option.value = String(value);
      option.textContent = String(value);
      select.append(option);
    });
    select.value = selected || "";
    if (typeof select._syncCustom === "function") select._syncCustom();
  }

  async function loadPairs() {
    const queue = $("#reviewQueue");
    const detail = $("#reviewDetail");
    if (!queue) return;
    showNotice(queue, "loading", "Đang tải hàng chờ", "Đang áp dụng bộ lọc.");
    const params = new URLSearchParams({
      run_id: state.pairFilters.run_id,
      algorithm: state.pairFilters.algorithm,
      review: state.pairFilters.review,
      company: state.pairFilters.company,
      cross: String(state.pairFilters.cross)
    });
    try {
      const result = await api(`/api/pairs?${params}`);
      state.pairs = Array.isArray(result) ? result : Array.isArray(result?.items) ? result.items : [];
      renderPairQueue(queue, state.pairs);
      if (state.selectedPairId) await loadPairDetail(state.selectedPairId);
      else if (!state.pairs.length) showNotice(detail, "empty", "Không có cặp tin phù hợp", "Thử chọn trạng thái khác hoặc xóa bớt bộ lọc.");
    } catch (error) {
      showNotice(queue, "error", "Chưa tải được hàng chờ", error.message, loadPairs);
      showNotice(detail, "empty", "Chưa có dữ liệu để hiển thị", "Hãy thử tải lại hàng chờ.");
    }
  }

  function formatSimilarity(score) {
    const pct = Number(score || 0) * 100;
    return `Độ tương đồng ${pct.toFixed(1).replace(".", ",")}%`;
  }

  function statusChip(status) {
    const key = status || "pending";
    const chip = make("span", `status-chip status-${key}`);
    chip.append(svgIcon(reviewIcons[key] || "clock", 13), make("span", "", reviewLabels[key] || key));
    return chip;
  }

  function renderPairQueue(queue, pairs) {
    queue.replaceChildren(make("h2", "section-title", `${formatCount(pairs.length)} cặp tin`));
    if (!pairs.length) {
      showNotice(queue, "empty", "Hàng chờ trống", "Không có cặp nào phù hợp với bộ lọc hiện tại.");
      return;
    }
    const list = make("div", "pair-list");
    pairs.forEach((pair) => {
      const row = button(
        "",
        `pair-row${String(pair.pair_id) === String(state.selectedPairId) ? " is-selected" : ""}`,
        () => {
          state.selectedPairId = pair.pair_id;
          loadPairDetail(pair.pair_id);
          renderPairQueue(queue, state.pairs);
        }
      );
      row.append(make("strong", "pair-company", valueText(pair.company, "Chưa rõ doanh nghiệp")));
      row.append(make("span", "pair-titles", (pair.titles || []).map((title) => valueText(title, "Chưa rõ vị trí")).join(" ↔ ")));
      const meta = make("span", "pair-meta");
      meta.append(statusChip(pair.review || "pending"), make("span", "", formatSimilarity(pair.jaccard)));
      if (pair.cross) meta.append(make("span", "tag tag-warm", "Khác ngành"));
      row.append(meta);
      list.append(row);
    });
    queue.append(list);
  }

  async function loadPairDetail(pairId) {
    const pane = $("#reviewDetail");
    if (!pane) return;
    showNotice(pane, "loading", "Đang mở cặp tin", "Đang lấy hai hồ sơ nguồn và thông tin đối chiếu.");
    try {
      state.selectedPair = await api(`/api/pairs/${encodeURIComponent(String(pairId))}`);
      renderPairDetail(pane, state.selectedPair);
    } catch (error) {
      showNotice(
        pane,
        "error",
        error.status === 409 ? "Dữ liệu đối chiếu chưa đầy đủ" : "Chưa mở được cặp tin",
        error.message,
        () => loadPairDetail(pairId)
      );
    }
  }

  function renderPairDetail(pane, pair) {
    pane.replaceChildren();
    const head = make("div", "review-detail-heading");
    const headingCopy = make("div", "");
    const companies = [];
    (pair.jobs || []).forEach((job) => {
      const name = valueText(job.company_name, "").trim();
      if (name && !companies.some((known) => known.toLocaleLowerCase("vi-VN") === name.toLocaleLowerCase("vi-VN"))) {
        companies.push(name);
      }
    });
    headingCopy.append(make("p", "eyebrow", "CẶP TIN ĐƯỢC ĐỀ XUẤT"), make("h2", "", companies.join(" · ") || "Đối chiếu hồ sơ"));
    head.append(headingCopy, make("span", "score-pill", formatSimilarity(pair.jaccard)));
    pane.append(head);

    const flags = make("div", "review-flags");
    if (Array.isArray(pair.flags) && pair.flags.length) {
      pair.flags.forEach((flag) => flags.append(make("span", "tag tag-warm", flagLabel(flag))));
    }
    if (Array.isArray(pair.conflicts) && pair.conflicts.length) {
      flags.append(make("span", "tag tag-danger", `${pair.conflicts.length} quyết định liên quan`));
    }
    if (flags.childNodes.length) pane.append(flags);

    const form = make("form", "decision-form");
    form.append(make("h3", "", "Kết luận rà soát"));
    const radioGroup = make("fieldset", "decision-choices");
    radioGroup.append(make("legend", "field-label", "Cách xử lý"));
    [["merged", "Gộp trùng lặp"], ["kept_separate", "Giữ thành hai tin riêng"], ["uncertain", "Chưa đủ căn cứ"]].forEach(([value, label]) => {
      const choice = make("label", "radio-choice");
      const radio = document.createElement("input");
      radio.type = "radio";
      radio.name = "decisionStatus";
      radio.value = value;
      radio.checked = pair.decision?.status === value;
      choice.append(radio, make("span", "", label));
      radioGroup.append(choice);
    });
    form.append(radioGroup);

    const canonical = make("fieldset", "canonical-choice");
    canonical.append(make("legend", "field-label", "Tin giữ làm đại diện nếu gộp"));
    (pair.jobs || []).forEach((job) => {
      const choice = make("label", "radio-choice");
      const radio = document.createElement("input");
      radio.type = "radio";
      radio.name = "canonicalId";
      radio.value = String(job.id);
      radio.checked = String(pair.decision?.canonical_id ?? pair.jobs?.[0]?.id) === String(job.id);
      choice.append(radio, make("span", "", valueText(job.job_title, "Tin")));
      canonical.append(choice);
    });
    form.append(canonical);

    const reasonLabel = make("label", "field-label", "Lý do xử lý (bắt buộc)");
    reasonLabel.htmlFor = "decisionReason";
    const reason = document.createElement("textarea");
    reason.id = "decisionReason";
    reason.name = "reason";
    reason.required = true;
    reason.maxLength = 500;
    reason.rows = 3;
    reason.placeholder = "Nêu điểm giống hoặc khác ảnh hưởng đến quyết định.";
    reason.value = pair.decision?.reason || "";
    form.append(reasonLabel, reason);

    const error = make("p", "form-error");
    error.id = "decisionError";
    error.setAttribute("role", "alert");
    error.hidden = true;
    form.append(error);

    const actions = make("div", "decision-actions");
    const save = make("button", "button button-primary", "Lưu kết luận");
    save.type = "submit";
    actions.append(save);
    form.append(actions);
    form.addEventListener("submit", (event) => submitDecision(event, pair, error, save));
    pane.append(form);

    const compare = make("div", "compare-grid");
    compare.style.marginTop = "14px";
    (pair.jobs || []).forEach((job, index) => compare.append(compareJobCard(job, index, pair.jobs[1 - index])));
    pane.append(compare);

    const tech = make("details", "details-tech");
    tech.append(
      make("summary", "", "Thông số kỹ thuật cặp đối chiếu"),
      make("div", "details-tech-body", `Jaccard thô: ${Number(pair.jaccard || 0).toFixed(4)} · pair_id: ${valueText(pair.pair_id)} · run_id: ${valueText(state.pairFilters.run_id)}`)
    );
    pane.append(tech);
  }

  function compareJobCard(job, index, other = {}) {
    const card = make("article", "compare-card");
    const title = make("h3", "");
    appendTextDifference(title, readableText(job.job_title) || "Chưa có tên vị trí", readableText(other.job_title) || "Chưa có tên vị trí", 240);
    card.append(
      make("p", "compare-label", index === 0 ? "TIN A" : "TIN B"),
      title,
      make("p", "job-company", valueText(job.company_name, "Chưa rõ doanh nghiệp"))
    );
    const list = make("dl", "compare-fields");
    [
      ["job_industry", "Ngành nghề"],
      ["year", "Năm đăng"],
      ["location", "Địa điểm"],
      ["experience_level", "Kinh nghiệm"],
      ["salary", "Mức lương"],
      ["education_level", "Học vấn"],
      ["requirements", "Yêu cầu"],
      ["job_description", "Mô tả"]
    ].forEach(([key, label]) => {
      const row = make("div", "compare-row");
      const current = ["requirements", "job_description"].includes(key) ? readableText(job[key]) || "Chưa có thông tin" : valueText(job[key]);
      const otherValue = ["requirements", "job_description"].includes(key) ? readableText(other[key]) || "Chưa có thông tin" : valueText(other[key]);
      row.append(make("dt", "", label));
      const value = make("dd", "");
      if (key === "salary") {
        const salFmt = formatSalaryDisplay(job.salary);
        const othFmt = formatSalaryDisplay(other.salary);
        const salCmp = compareSalaryMeaning(job.salary, other.salary);
        const disp = valueText(salFmt.text);
        const othDisp = valueText(othFmt.text);
        if (salCmp === "different") {
          appendTextDifference(value, disp, othDisp, 220);
        } else {
          value.textContent = disp;
        }
        if (salFmt.title) value.title = `Dữ liệu gốc: ${salFmt.title}`;
      } else if (["location", "experience_level", "requirements"].includes(key)) {
        appendTextDifference(value, current, otherValue, key === "requirements" ? 1200 : 220);
      } else {
        value.textContent = current;
      }
      if (key === "experience_level" && (current === "Không" || current === "unresolved")) {
        value.append(document.createTextNode(" "), make("span", "tag tag-warm", "Chưa phân giải"));
      }
      if (key === "requirements" && current.length > 1200) {
        const full = make("details", "full-requirements");
        full.append(make("summary", "", "Đọc toàn bộ yêu cầu"), make("p", "", current));
        value.append(full);
      }
      row.append(value);
      list.append(row);
    });
    card.append(list);
    return card;
  }

  async function submitDecision(event, pair, errorBox, submitButton) {
    event.preventDefault();
    if (submitButton.disabled) return;
    errorBox.hidden = true;
    const status = $("input[name=decisionStatus]:checked", event.currentTarget)?.value;
    const canonical = $("input[name=canonicalId]:checked", event.currentTarget)?.value;
    const reason = $("#decisionReason", event.currentTarget).value.trim();
    if (!status || !reason) {
      errorBox.textContent = "Vui lòng chọn cách xử lý và ghi rõ lý do.";
      errorBox.hidden = false;
      return;
    }
    submitButton.disabled = true;
    submitButton.textContent = "Đang lưu…";
    try {
      await api(`/api/pairs/${encodeURIComponent(String(pair.pair_id))}/decision`, {
        method: "PUT",
        write: true,
        body: JSON.stringify({ status, canonical_id: status === "merged" ? Number(canonical) : null, reason })
      });
      announce("Đã lưu kết luận rà soát.", "success");
      state.selectedPair = null;
      state.selectedPairId = null;
      await loadPairs();
    } catch (error) {
      errorBox.textContent = error.status === 409
        ? `Xung đột phiên bản: ${error.message} Hãy tải lại cặp tin và rà soát trạng thái mới nhất.`
        : error.message;
      errorBox.hidden = false;
    } finally {
      if (submitButton.isConnected) {
        submitButton.disabled = false;
        submitButton.textContent = "Lưu kết luận";
      }
    }
  }

  async function renderPublisher() {
    const section = pageFrame(
      "QUẢN LÝ KẾT QUẢ",
      "Xuất bản dữ liệu rà soát",
      "Tạo bản tổng hợp CSV và biểu đồ từ các quyết định rà soát cặp nghi trùng đã lưu."
    );
    const summary = make("section", "publication-card");
    summary.id = "publicationSummary";
    section.append(summary);

    const action = make("section", "publish-action-card");
    const copy = make("div", "");
    copy.append(
      make("h2", "", "Tạo bản xuất bản mới"),
      make("p", "muted-text", "Kết quả hiện hành được giữ nguyên cho đến khi lần xuất bản mới hoàn tất.")
    );
    action.append(copy, button("Xuất bản dữ liệu", "button button-primary", () => {
      $("#publishError").hidden = true;
      openDialog("publishDialog");
    }));
    section.append(action);

    showNotice(summary, "loading", "Đang tải kết quả hiện hành", "Đang kiểm tra bản xuất bản gần nhất.");
    try {
      state.stats = await api("/api/stats");
      renderPublicationSummary(summary, state.stats);
    } catch (error) {
      showNotice(summary, "error", "Chưa tải được kết quả", error.message, renderPublisher);
    }
  }

  function renderPublicationSummary(container, stats) {
    container.replaceChildren();
    const version = stats?.version;
    const header = make("div", "publication-header");
    const heading = make("div", "");
    heading.append(make("p", "eyebrow", "BẢN HIỆN HÀNH"), make("h2", "", version ? `Phiên bản ${String(version).slice(0, 12)}` : "Chưa có bản xuất bản"));
    const statusPill = make("span", `publication-status${version ? " is-ready" : ""}`);
    if (version) statusPill.append(svgIcon("check", 13));
    statusPill.append(make("span", "", version ? "Đã tạo" : "Chưa xuất bản"));
    header.append(heading, statusPill);
    container.append(header);
    if (!version) {
      container.append(make("p", "muted-text", "Chưa có kết quả xuất bản để tải hoặc xem biểu đồ."));
      return;
    }
    const meta = make("div", "publication-metrics");
    [["Trước rà soát", stats.before], ["Sau Exact Hash", stats.exact], ["Sau rà soát", stats.after], ["Cặp đã gộp", stats.merged]].forEach(([label, value]) => {
      const metric = make("div", "publication-metric");
      metric.append(make("span", "", label), make("strong", "", formatCount(value)));
      meta.append(metric);
    });
    const info = make("p", "publication-time", `Thời điểm xuất bản: ${safeDate(stats.published_at)}`);
    const links = make("div", "publication-links");
    const imageUrl = `/api/exports/${encodeURIComponent(version)}/demo_before_after.png`;
    const csvUrl = `/api/exports/${encodeURIComponent(version)}/before_after.csv`;
    const chart = document.createElement("img");
    chart.className = "publication-chart";
    chart.src = imageUrl;
    chart.alt = "Biểu đồ so sánh số lượng tin trước và sau các bước xử lý";
    chart.addEventListener("error", () => {
      chart.hidden = true;
      container.append(make("p", "chart-error", "Không tải được tệp biểu đồ của phiên bản này."));
    }, { once: true });
    links.append(buttonLink("Tải biểu đồ PNG", imageUrl), buttonLink("Tải bảng CSV", csvUrl));
    container.append(meta, info, links, chart);
  }

  function buttonLink(label, href) {
    const link = make("a", "button button-secondary", label);
    link.href = href;
    link.download = "";
    return link;
  }

  async function publish() {
    const errorBox = $("#publishError");
    const confirm = $("#confirmPublish");
    if (confirm.disabled) return;
    errorBox.hidden = true;
    confirm.disabled = true;
    confirm.textContent = "Đang xuất bản…";
    try {
      const result = await api("/api/publish", { method: "POST", write: true });
      state.stats = result;
      $("#publishDialog").close();
      renderPublicationSummary($("#publicationSummary"), result);
      announce("Đã tạo bản xuất bản mới.", "success");
    } catch (error) {
      errorBox.textContent = error.message;
      errorBox.hidden = false;
    } finally {
      confirm.disabled = false;
      confirm.textContent = "Bắt đầu xuất bản";
    }
  }

  async function renderAdmin() {
    const section = pageFrame(
      "QUẢN TRỊ HỆ THỐNG",
      "Quản trị tài khoản người dùng",
      state.demoWorkspace ? "Bạn chỉ xem được các vai trò đã thử trên trình duyệt này. Chức năng chỉnh sửa tài khoản đã khóa." : "Tạo tài khoản nội bộ và cập nhật vai trò hoặc trạng thái hoạt động. Mọi thay đổi đều yêu cầu xác nhận trước khi gửi."
    );
    const actions = make("div", "admin-toolbar");
    actions.append(
      make("p", "muted-text", "Quyền hạn thực tế luôn được kiểm tra ở máy chủ trên từng yêu cầu."),
      button("Tạo tài khoản", "button button-primary", () => {
        $("#createUserError").hidden = true;
        $("#createUserForm").reset();
        $("#newUserRole")?._syncCustom?.();
        openDialog("createUserDialog", "#newDisplayName");
      })
    );
    const tableWrap = make("div", "table-card");
    tableWrap.id = "userTableWrap";
    if (!state.demoWorkspace) section.append(actions);
    section.append(tableWrap);
    showNotice(tableWrap, "loading", "Đang tải tài khoản", "Đang lấy danh sách người dùng.");
    await loadUsers();
  }

  async function loadUsers() {
    const wrap = $("#userTableWrap");
    if (!wrap) return;
    try {
      const data = await api("/api/admin/users");
      renderUsers(wrap, Array.isArray(data?.items) ? data.items : []);
    } catch (error) {
      showNotice(wrap, "error", "Chưa tải được tài khoản", error.message, loadUsers);
    }
  }

  function renderUsers(wrap, users) {
    wrap.replaceChildren();
    if (!users.length) {
      showNotice(wrap, "empty", "Chưa có tài khoản", "Tạo tài khoản để cấp quyền truy cập.");
      return;
    }
    const table = document.createElement("table");
    table.className = "user-table";
    const thead = document.createElement("thead");
    const headRow = document.createElement("tr");
    ["Tài khoản", "Vai trò", "Trạng thái", "Ghi chú"].forEach((label) => headRow.append(make("th", "", label)));
    thead.append(headRow);
    table.append(thead);
    const tbody = document.createElement("tbody");

    users.forEach((user) => {
      const row = document.createElement("tr");
      const identity = document.createElement("td");
      identity.append(
        make("strong", "table-user-name", valueText(user.display_name || user.username)),
        make("small", "table-username", `@${valueText(user.username)}`)
      );

      const roleCell = document.createElement("td");
      roleCell.dataset.label = "Vai trò";
      if (state.demoWorkspace) {
        roleCell.textContent = roleLabels[user.role] || user.role;
        row.append(identity, roleCell, make("td", "", "Đang hoạt động"), make("td", "", "Dùng thử"));
        tbody.append(row);
        return;
      }
      const roleSelect = document.createElement("select");
      roleSelect.setAttribute("aria-label", `Vai trò của ${valueText(user.username)}`);
      Object.entries(roleLabels).forEach(([value, label]) => {
        const option = document.createElement("option");
        option.value = value;
        option.textContent = label;
        roleSelect.append(option);
      });
      roleSelect.value = user.role;
      roleSelect.addEventListener("change", async () => {
        const nextRole = roleSelect.value;
        const ok = await confirmAction({
          eyebrow: "ĐỔI VAI TRÒ TÀI KHOẢN",
          title: `Đổi vai trò của @${valueText(user.username)}?`,
          message: `Vai trò sẽ chuyển từ “${roleLabels[user.role] || user.role}” sang “${roleLabels[nextRole] || nextRole}”.`,
          confirmLabel: "Cập nhật vai trò"
        });
        if (!ok) {
          roleSelect.value = user.role;
          roleSelect._syncCustom?.();
          return;
        }
        await updateUser(user, { role: nextRole }, roleSelect, () => {
          roleSelect.value = user.role;
          roleSelect._syncCustom?.();
        });
      });
      roleCell.append(roleSelect);
      enhanceSelect(roleSelect, { minMenuWidth: 180 });

      const activeCell = document.createElement("td");
      activeCell.dataset.label = "Trạng thái";
      const activeLabel = make("label", "switch-label");
      const active = document.createElement("input");
      active.type = "checkbox";
      active.checked = Boolean(user.active);
      active.setAttribute("aria-label", `${active.checked ? "Khóa" : "Mở lại"} tài khoản ${valueText(user.username)}`);
      active.addEventListener("change", async () => {
        const nextActive = active.checked;
        const ok = await confirmAction({
          eyebrow: nextActive ? "KÍCH HOẠT TÀI KHOẢN" : "KHÓA TÀI KHOẢN",
          title: `${nextActive ? "Mở lại" : "Khóa"} tài khoản @${valueText(user.username)}?`,
          message: nextActive
            ? "Tài khoản này sẽ đăng nhập và sử dụng quyền được cấp trở lại."
            : "Tài khoản bị khóa sẽ không thể đăng nhập hoặc thực hiện thao tác mới.",
          confirmLabel: nextActive ? "Mở lại tài khoản" : "Khóa tài khoản",
          danger: !nextActive
        });
        if (!ok) {
          active.checked = Boolean(user.active);
          return;
        }
        await updateUser(user, { active: nextActive }, active, () => { active.checked = Boolean(user.active); });
      });
      activeLabel.append(active, make("span", "", user.active ? "Đang hoạt động" : "Đã khóa"));
      activeCell.append(activeLabel);

      const actionCell = document.createElement("td");
      actionCell.dataset.label = "Ghi chú";
      actionCell.append(make("span", "table-hint", String(user.id) === String(state.user?.id) ? "Tài khoản hiện tại" : "Xác nhận khi đổi"));
      row.append(identity, roleCell, activeCell, actionCell);
      tbody.append(row);
    });
    table.append(tbody);
    wrap.append(table);
  }

  async function updateUser(user, changes, control, onRevert) {
    control.disabled = true;
    control._syncCustom?.();
    try {
      await api(`/api/admin/users/${encodeURIComponent(String(user.id))}`, {
        method: "PATCH",
        write: true,
        body: JSON.stringify(changes)
      });
      if (String(user.id) === String(state.user?.id)) {
        const me = await api("/api/auth/me");
        state.user = me?.user || null;
        state.csrfToken = me?.csrf_token || null;
        if (!routeAllowed(state.route)) state.route = defaultRoute();
        renderChrome();
      }
      announce("Đã cập nhật tài khoản.", "success");
      await loadUsers();
    } catch (error) {
      if (onRevert) onRevert();
      announce(error.status === 409 ? `Không thể cập nhật: ${error.message}` : error.message, "error");
      await loadUsers();
    } finally {
      if (control.isConnected) {
        control.disabled = false;
        control._syncCustom?.();
      }
    }
  }

  async function createUser(event) {
    event.preventDefault();
    const form = event.currentTarget;
    const errorBox = $("#createUserError");
    const submit = $("button[type=submit]", form);
    errorBox.hidden = true;
    const data = Object.fromEntries(new FormData(form).entries());
    data.username = String(data.username || "").trim();
    data.display_name = String(data.display_name || "").trim();
    if (!data.display_name || !data.username || String(data.password || "").length < 10) {
      errorBox.textContent = "Vui lòng nhập tên hiển thị, tên đăng nhập và mật khẩu tối thiểu 10 ký tự.";
      errorBox.hidden = false;
      return;
    }
    submit.disabled = true;
    submit.textContent = "Đang tạo…";
    try {
      await api("/api/admin/users", { method: "POST", write: true, body: JSON.stringify(data) });
      $("#createUserDialog").close();
      form.reset();
      $("#newUserRole")?._syncCustom?.();
      announce("Đã tạo tài khoản nội bộ.", "success");
      await loadUsers();
    } catch (error) {
      errorBox.textContent = error.message;
      errorBox.hidden = false;
    } finally {
      submit.disabled = false;
      submit.textContent = "Tạo tài khoản";
    }
  }

  window.TinixShared = {
    make,
    button,
    svgIcon,
    valueText,
    readableText,
    appendTextDifference,
    formatCount,
    formatSalaryDisplay,
    compareSalaryMeaning,
    safeDate,
    initials,
    companyInitials,
    flagLabel,
    showNotice,
    renderSkeletons,
    renderHighlights,
    openDialog,
    openInfoModal,
    confirmAction,
    openLogin,
    setRoute,
    openDiscoverWithFilters,
    openMineWithStatus,
    jobIdentity,
    unsaveSavedItem,
    openJob,
    getAdvancedFiltersAvailable: () => state.advancedFiltersAvailable,
    enhanceSelect
  };

  async function start() {
    bindDialogs();
    window.addEventListener("hashchange", () => {
      const parsed = parseHashRoute();
      if (parsed.route === "publishedFeed") {
        redirectLegacyPublishedFeed(parsed.params);
      } else if (parsed.route === "discover") {
        const prevSource = normalizeSource(state.filters.source);
        applyDiscoverHashParams(parsed.params);
        if (state.filters.source !== prevSource) {
          loadJobFilters(state.filters.source).then(() => { if (state.route === "discover") renderRoute(); });
        } else {
          state.route = "discover";
          renderChrome();
          renderRoute();
        }
      }
    });
    $("#mobileNavToggle").addEventListener("click", () => {
      const open = $("#sidebar").classList.toggle("sidebar-open");
      const backdrop = $("#mobileBackdrop");
      if (backdrop) backdrop.hidden = !open;
      $("#mobileNavToggle").setAttribute("aria-expanded", String(open));
    });
    const backdrop = $("#mobileBackdrop");
    if (backdrop) backdrop.addEventListener("click", closeMobileNav);

    document.addEventListener("click", (event) => {
      const menu = $("#accountMenu");
      const trigger = $(".user-trigger");
      if (menu && !menu.hidden && !event.target.closest(".user-menu-wrap")) {
        menu.hidden = true;
        trigger?.setAttribute("aria-expanded", "false");
      }
    });
    document.addEventListener("keydown", (event) => {
      if (event.key === "Escape" && $("#sidebar").classList.contains("sidebar-open")) {
        closeMobileNav();
        $("#mobileNavToggle").focus();
      }
    });

    const validRoutes = ["discover", "insights", "overview", "saved", "review", "publish", "admin", "mine", "submissionQueue", "publishedFeed"];
    const parsedHash = parseHashRoute();
    const isLegacyPublished = parsedHash.route === "publishedFeed";
    state.route = isLegacyPublished ? "discover" : (validRoutes.includes(parsedHash.route) ? parsedHash.route : "");
    if (state.route === "insights") {
      const y = parsedHash.params.get("year") || "";
      state.insightsYear = /^\d{4}$/.test(y) ? y : "";
    }
    if (state.route === "mine") {
      state.mineStatusFilter = parsedHash.params.get("status") || "";
    }

    try {
      const me = await api("/api/auth/me");
      state.demoWorkspace = Boolean(me?.demo_workspace);
      renderDemoLogin(me?.demo_roles);
      state.user = me?.user || null;
      state.csrfToken = me?.csrf_token || null;
    } catch (error) {
      app.replaceChildren();
      showNotice(app, "error", "Không thể kiểm tra phiên đăng nhập", error.message, start);
      return;
    }

    if (!state.route || !routeAllowed(state.route)) state.route = defaultRoute();
    if (isAdminPath() && !["submissionQueue", "review", "publish", "admin"].includes(state.route)) {
      state.route = "submissionQueue";
    }
    if (location.pathname === "/app" && state.route === "overview" && !location.hash) {
      writeHash("overview");
    }
    if (state.user) {
      try {
        const saved = await api("/api/saved-jobs");
        state.savedIds = new Set((saved.items || []).map((item) => jobIdentity(item).saveKey).filter(Boolean));
      } catch (_error) {
        state.savedIds.clear();
      }
    }
    if (isLegacyPublished) {
      state.filters = emptyJobFilters();
      state.filters.source = "published";
      const lq = parsedHash.params.get("q");
      const ll = parsedHash.params.get("location");
      if (lq) state.filters.q = lq;
      if (ll) state.filters.location = ll;
      writeHash("discover", discoverHashParams());
    } else if (state.route === "discover" && parsedHash.params.get("source")) {
      state.filters.source = normalizeSource(parsedHash.params.get("source"));
    }
    renderChrome();
    await loadJobFilters(state.filters.source);
    if (!isLegacyPublished && state.route === "discover" && [...parsedHash.params.keys()].length) {
      applyDiscoverHashParams(parsedHash.params);
    }
    renderRoute();

    if (new URLSearchParams(location.search).get("login") === "1" && !state.user) openLogin();
    const sharedJob = new URLSearchParams(location.search).get("job");
    if (sharedJob && /^\d+$/.test(sharedJob)) openJob(sharedJob, "historical");
  }

  start();
})();
