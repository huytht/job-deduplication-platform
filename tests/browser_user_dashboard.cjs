/* Browser acceptance for /#insights & /app#overview using live server + headless Chromium.
 * Saves evidence to outputs/user_dashboard_review/. Cleans up temporary test users/fixtures.
 */
const fs = require("node:fs");
const os = require("node:os");
const path = require("node:path");
const crypto = require("node:crypto");
const { spawn, execFileSync } = require("node:child_process");

const root = path.resolve(__dirname, "..");
const outDir = path.join(process.env.TINIX_BROWSER_OUTPUT_DIR || path.join(root, "outputs"), "user_dashboard_review");
const shotDir = path.join(outDir, "screenshots");
fs.mkdirSync(shotDir, { recursive: true });

const base = "http://127.0.0.1:8088";
const prefix = "qa_dash_" + Date.now();
const userA = prefix + "_a";
const userB = prefix + "_b";
const password = crypto.randomBytes(24).toString("base64url");
const profile = fs.mkdtempSync(path.join(os.tmpdir(), "tinix-dash-"));
const port = 43000 + Math.floor(Math.random() * 5000);
const chromePath = require('./chromium_path.cjs').chromiumPath();

const chrome = spawn(
  chromePath,
  [
    "--headless=new",
    "--no-sandbox",
    "--disable-gpu",
    "--remote-debugging-address=127.0.0.1",
    "--remote-debugging-port=" + port,
    "--user-data-dir=" + profile,
    "about:blank"
  ],
  { stdio: "ignore" }
);

let ws;
let seq = 0;
const pending = new Map();
const errors = [];
const consoleErrors = [];
const checks = [];
const sleep = (ms) => new Promise((r) => setTimeout(r, ms));

function send(method, params = {}) {
  return new Promise((resolve, reject) => {
    const id = ++seq;
    const timer = setTimeout(() => {
      pending.delete(id);
      reject(new Error("CDP timeout " + method));
    }, 20000);
    pending.set(id, { resolve, reject, timer });
    ws.send(JSON.stringify({ id, method, params }));
  });
}

async function ev(expression) {
  const r = await send("Runtime.evaluate", { expression, awaitPromise: true, returnByValue: true });
  if (r.exceptionDetails) throw new Error(r.exceptionDetails.exception?.description || r.exceptionDetails.text);
  return r.result.value;
}

async function waitFor(expression, label) {
  for (let n = 0; n < 100; n++) {
    try {
      if (await ev(expression)) return;
    } catch {}
    await sleep(100);
  }
  throw new Error("UI wait timeout: " + (label || expression));
}

async function go(url) {
  await send("Page.navigate", { url: "about:blank" });
  await sleep(60);
  await send("Page.navigate", { url });
  await waitFor("document.readyState === 'complete' && !!window.TinixDashboard && !!window.TinixWorkflow", url);
}

async function screenshot(name) {
  const r = await send("Page.captureScreenshot", { format: "png", captureBeyondViewport: false });
  fs.writeFileSync(path.join(shotDir, name + ".png"), Buffer.from(r.data, "base64"));
}

async function api(url, method = "GET", body) {
  return ev(`(async()=>{
    const me = await (await fetch('/api/auth/me')).json();
    const r = await fetch(${JSON.stringify(url)}, {
      method: ${JSON.stringify(method)},
      headers: {
        'Content-Type': 'application/json',
        ...(me.csrf_token ? { 'X-CSRF-Token': me.csrf_token } : {})
      },
      ${body === undefined ? "" : `body: ${JSON.stringify(JSON.stringify(body))},`}
    });
    return { status: r.status, data: await r.json(), cache: r.headers.get('cache-control') };
  })()`);
}

function assert(cond, msg) {
  if (!cond) throw new Error("ASSERT FAIL: " + msg);
  checks.push(msg);
}

function cleanupMongo() {
  const js = `
    const t = db.getSiblingDB("tinix");
    const users = t.app_users.find({ username: { $in: [${JSON.stringify(userA)}, ${JSON.stringify(userB)}] } }, { _id: 1 }).toArray().map(x => x._id);
    t.job_submissions.deleteMany({ owner_id: { $in: users } });
    t.app_saved_jobs.deleteMany({ user_id: { $in: users } });
    t.app_sessions.deleteMany({ user_id: { $in: users } });
    t.app_users.deleteMany({ _id: { $in: users } });
  `;
  execFileSync("python3", ["docker/mongo_admin.py", "--eval", js], { cwd: root, stdio: ["ignore", "pipe", "pipe"] });
}

(async () => {
  try {
    let pages;
    for (let n = 0; n < 60; n++) {
      try {
        pages = await (await fetch(`http://127.0.0.1:${port}/json/list`)).json();
        if (pages.some((p) => p.type === "page")) break;
      } catch {}
      await sleep(100);
    }
    if (!pages || !pages.some((p) => p.type === "page")) throw new Error("Chromium CDP not ready");

    ws = new WebSocket(pages.find((p) => p.type === "page").webSocketDebuggerUrl);
    await new Promise((r, j) => {
      ws.onopen = r;
      ws.onerror = j;
    });
    ws.onmessage = (e) => {
      const m = JSON.parse(e.data);
      if (m.method === "Runtime.exceptionThrown") errors.push(m.params.exceptionDetails.text);
      if (m.method === "Runtime.consoleAPICalled" && m.params.type === "error") {
        consoleErrors.push(m.params.args.map((a) => a.value ?? a.description ?? "").join(" "));
      }
      if (m.id && pending.has(m.id)) {
        const p = pending.get(m.id);
        clearTimeout(p.timer);
        pending.delete(m.id);
        m.error ? p.reject(new Error(m.error.message)) : p.resolve(m.result);
      }
    };

    await send("Runtime.enable");
    await send("Page.enable");
    await send("Emulation.setDeviceMetricsOverride", { width: 1440, height: 1000, deviceScaleFactor: 1, mobile: false });

    // 1. Public /#insights at 1440x1000
    await go(base + "/#insights");
    await waitFor("!!document.querySelector('#insightsIndustryCard') && !!document.querySelector('#insightsSalaryCard')", "insights loaded");
    await sleep(250);

    const ins1440 = await ev(`(() => ({
      overflow: document.documentElement.scrollWidth > window.innerWidth + 1,
      scrollWidth: document.documentElement.scrollWidth,
      innerWidth: window.innerWidth,
      navWrapped: [...document.querySelectorAll('#consumerNav button')].some(b => b.getClientRects().length > 1),
      navLabel: document.querySelector('#consumerNav button[data-route="insights"]')?.textContent?.trim(),
      kpiCount: document.querySelectorAll('.dash-kpi-card').length,
      indRows: document.querySelectorAll('#insightsIndustryCard .ind-rank-row').length,
      indNames: [...document.querySelectorAll('#insightsIndustryCard .ind-rank-name')].map(el => el.textContent.trim()),
      yearCols: document.querySelectorAll('#insightsYearCard .vbar-col').length,
      salCols: document.querySelectorAll('#insightsSalaryCard .sal-dist-col').length,
      salHasPeak: document.querySelector('#insightsSalaryCard')?.textContent.includes('Phổ biến nhất'),
      expTiles: document.querySelectorAll('#insightsExperienceCard .exp-tier-card').length,
      hasSparkJargon: /Spark|Gini|SHAP|MinHash|benchmark|RAM/i.test(document.querySelector('#insightsPage').textContent)
    }))()`);
    assert(!ins1440.overflow, `insights 1440 no overflow (${ins1440.scrollWidth}/${ins1440.innerWidth})`);
    assert(!ins1440.navWrapped, "desktop consumer nav single row");
    assert(ins1440.navLabel === "Thị trường việc làm", `nav label is "${ins1440.navLabel}"`);
    assert(ins1440.kpiCount === 3 && ins1440.indRows === 8 && ins1440.yearCols === 5 && ins1440.salCols === 4 && ins1440.expTiles === 4, "insights P1 panel counts exact");
    assert(!ins1440.indNames.includes("Chưa xác định") && !ins1440.indNames.includes("Nghề nghiệp khác"), "generic labels excluded from Top 8");
    assert(ins1440.salHasPeak, "salary distribution highlights peak column");
    assert(!ins1440.hasSparkJargon, "no Spark/Gini/benchmark jargon on user dashboard");
    await screenshot("insights_desktop_1440");

    // Scroll lower half of insights to capture experience + year/education card
    await ev("document.querySelector('#insightsExperienceCard').scrollIntoView({block:'start',behavior:'instant'})");
    await sleep(200);
    await screenshot("insights_salary_exp_1440");
    await ev("window.scrollTo(0, 0)");

    // Open "Cách tính & phạm vi" info modal and close
    await ev("document.querySelector('.insights-info-btn').click()");
    await waitFor("document.querySelector('#infoDialog')?.open && document.querySelector('#infoDialogTitle')?.textContent.includes('Thị trường việc làm')", "insights info modal");
    await ev("document.querySelector('#infoDialog .dialog-close').click()");
    checks.push("methodology modal opens and closes cleanly");

    // Open "Các nhóm khác & chưa phân loại" preview & verify generic tags
    await ev("document.querySelector('#insightsIndustryCard .other-ind-trigger').click()");
    await waitFor("document.querySelectorAll('.other-ind-item').length > 0 && document.querySelectorAll('.other-ind-tag').length >= 1", "other industries preview");
    checks.push("other industries preview opens with generic labels tagged");

    // Check 6-slice salary coverage bar inside collapsed toggle
    const segSlices = await ev("(() => { const d = document.querySelector('#insightsSalaryCard details.chart-table-toggle'); d.open = true; return d.querySelectorAll('.seg-slice').length; })()");
    assert(segSlices === 6, `salary coverage segmented bar has 6 slices (got ${segSlices})`);

    // Test year switch on insights (click 2026)
    await ev("[...document.querySelectorAll('#insightsYearBar .dash-year-pill')].find(b=>b.textContent.trim()==='2026').click()");
    await waitFor("location.hash === '#insights?year=2026' && !!document.querySelector('#insightsSalaryCard .sal-dist-col')", "insights year=2026");
    checks.push("insights year switch updates hash & scope to 2026");

    // Test chart-to-search transfer: salary column 10–20 triệu + year 2026
    await ev("[...document.querySelectorAll('#insightsSalaryCard button.sal-dist-col')].find(b=>b.textContent.includes('10–20 triệu')).click()");
    await waitFor("location.hash.startsWith('#discover') && document.querySelector('#jobSalary')?.value==='10_20' && document.querySelector('#jobYear')?.value==='2026' && document.querySelectorAll('#jobList .job-card').length>0", "salary+year link to discover");
    checks.push("insights salary+year column navigates to discover with exact filters applied");

    // Test chart-to-search transfer: education via right-card tab
    await ev("document.querySelector('#consumerNav button[data-route=\"insights\"]').click()");
    await waitFor("!!document.querySelector('#insightsYearEduCard')", "insights reloaded");
    await ev("[...document.querySelectorAll('#insightsYearEduCard .card-tab-btn')].find(b=>b.textContent.trim()==='Học vấn').click()");
    await waitFor("!!document.querySelector('#insightsEducationCard button.hbar-row')", "education tab loaded");
    await ev("[...document.querySelectorAll('#insightsEducationCard button.hbar-row')].find(b=>b.textContent.includes('Đại học')).click()");
    await waitFor("location.hash.startsWith('#discover') && document.querySelector('#jobEducation')?.value==='đại học' && document.querySelectorAll('#jobList .job-card').length>0", "education link to discover");
    checks.push("insights education tab navigates to discover with education=đại học");

    // 2. Responsive checks for /#insights: 2560x1440 and 390x844
    await send("Emulation.setDeviceMetricsOverride", { width: 2560, height: 1440, deviceScaleFactor: 1, mobile: false });
    await go(base + "/#insights");
    await waitFor("!!document.querySelector('#insightsIndustryCard')", "insights 2560");
    await sleep(200);
    const ins2560 = await ev("({scroll:document.documentElement.scrollWidth, inner:innerWidth, maxW:getComputedStyle(document.querySelector('.page-content')).maxWidth})");
    assert(ins2560.scroll <= ins2560.inner + 1, `insights 2560 no overflow (${ins2560.scroll}/${ins2560.inner})`);
    await screenshot("insights_wide_2560");

    await send("Emulation.setDeviceMetricsOverride", { width: 390, height: 844, deviceScaleFactor: 1, mobile: true });
    await go(base + "/#insights");
    await waitFor("!!document.querySelector('#insightsIndustryCard')", "insights 390");
    await sleep(200);
    const ins390 = await ev("({scroll:document.documentElement.scrollWidth, inner:innerWidth})");
    assert(ins390.scroll <= ins390.inner + 1, `insights 390 no overflow (${ins390.scroll}/${ins390.inner})`);
    await screenshot("insights_mobile_390");

    // 3. Anonymous /api/me/overview check
    const anonOv = await api("/api/me/overview");
    assert(anonOv.status === 401, "anonymous /api/me/overview denied 401");

    // 4. Temporary viewer A (empty onboarding state -> populated -> status jump) + isolation vs B
    await send("Emulation.setDeviceMetricsOverride", { width: 1440, height: 1000, deviceScaleFactor: 1, mobile: false });
    await go(base);
    assert((await api("/api/auth/register", "POST", { username: userA, display_name: "Người dùng thử A", password })).status === 201, "register user A");
    assert((await api("/api/auth/register", "POST", { username: userB, display_name: "Người dùng thử B", password })).status === 201, "register user B");
    assert((await api("/api/auth/login", "POST", { username: userA, password })).status === 200, "login user A");

    // Empty onboarding overview
    await go(base + "/app");
    await waitFor("location.hash === '#overview' && !!document.querySelector('.onboarding-grid')", "empty onboarding overview");
    await sleep(200);
    await screenshot("overview_empty_1440");
    checks.push("/app defaults to #overview and renders 2-step onboarding for new account");

    // Check Cache-Control: no-store
    const ovMeta = await api("/api/me/overview");
    assert(ovMeta.status === 200 && ovMeta.cache === "no-store", "/api/me/overview returns Cache-Control: no-store");

    // Populate user A with 1 saved job + 1 draft + 1 submitted
    const sampleJob = (await api("/api/jobs/1")).data.job;
    const content = {};
    for (const k of ["company_name", "job_title", "year", "job_industry", "location", "experience_level", "salary", "job_description", "requirements"]) {
      content[k] = sampleJob[k] || "";
    }
    assert((await api("/api/saved-jobs/1", "PUT")).status === 200, "user A saves job #1");
    const d1 = await api("/api/submissions", "POST", { content: { ...content, job_title: "[QA Nháp A] " + content.job_title } });
    assert(d1.status === 201, "user A creates draft");
    const d2 = await api("/api/submissions", "POST", { content: { ...content, job_title: "[QA Gửi A] " + content.job_title } });
    assert(d2.status === 201, "user A creates second draft");
    const sub2 = await api("/api/submissions/" + d2.data.id + "/actions", "POST", { action: "submit", expected_version: d2.data.version });
    assert(sub2.status === 200 && sub2.data.status === "submitted", "user A submits second draft");

    // Populated overview for A
    await go(base + "/app#overview");
    await waitFor("!!document.querySelector('#overviewStatusCard') && !!document.querySelector('#overviewSavedCard') && !!document.querySelector('#overviewActionCard')", "populated overview A");
    await sleep(250);
    const ovA = await ev(`(() => ({
      overflow: document.documentElement.scrollWidth > window.innerWidth + 1,
      kpis: [...document.querySelectorAll('.dash-kpi-value')].map(el => el.textContent.trim()),
      statusRows: document.querySelectorAll('#overviewStatusCard .hbar-row').length,
      actionCount: document.querySelectorAll('#overviewActionCard .ov-action-item').length,
      savedCount: document.querySelectorAll('#overviewSavedCard .ov-saved-item').length,
      activityCount: document.querySelectorAll('#overviewActivityCard .ov-activity-item').length
    }))()`);
    assert(!ovA.overflow, "overview 1440 no overflow");
    assert(ovA.statusRows === 2 && ovA.actionCount === 1 && ovA.savedCount === 1 && ovA.activityCount >= 3, "overview A populated panels match real data: " + JSON.stringify(ovA));
    await screenshot("overview_populated_1440");

    // Click status bar "Bản nháp" -> jumps to Tin của tôi filtered server-side
    await ev("[...document.querySelectorAll('#overviewStatusCard button.hbar-row')].find(b=>b.textContent.includes('Bản nháp')).click()");
    await waitFor("location.hash === '#mine?status=draft' && document.querySelectorAll('#workflowList .wf-card').length === 1", "status bar jumps to filtered Tin của tôi");
    checks.push("overview status bar filters Tin của tôi server-side to draft");

    // Mobile overview 390x844
    await send("Emulation.setDeviceMetricsOverride", { width: 390, height: 844, deviceScaleFactor: 1, mobile: true });
    await go(base + "/app#overview");
    await waitFor("!!document.querySelector('#overviewStatusCard')", "overview mobile");
    await sleep(200);
    const ov390 = await ev("({scroll:document.documentElement.scrollWidth, inner:innerWidth})");
    assert(ov390.scroll <= ov390.inner + 1, `overview 390 no overflow (${ov390.scroll}/${ov390.inner})`);
    await screenshot("overview_mobile_390");

    // Switch to User B -> verify strict isolation
    await api("/api/auth/logout", "POST", {});
    assert((await api("/api/auth/login", "POST", { username: userB, password })).status === 200, "login user B");
    const ovB = await api("/api/me/overview");
    assert(ovB.status === 200 && ovB.data.kpis.saved_total === 0 && ovB.data.kpis.submissions_total === 0 && ovB.data.recent_activity.length === 0, "user B sees zero data from user A");
    await api("/api/auth/logout", "POST", {});

    // Demo controls are intentionally unavailable outside the opt-in IP allowlist.
    const demoAvailability = await (await fetch(base + '/api/auth/me')).json();
    const skipped = [];
    if ((demoAvailability.demo_roles || []).length === 4) {
      await send("Emulation.setDeviceMetricsOverride", { width:1440,height:1000,deviceScaleFactor:1,mobile:false });
      await go(base + "/?login=1");
      await waitFor("document.querySelector('#loginDialog').open && document.querySelectorAll('#demoLoginButtons button').length === 4", "demo login 4 buttons");
      checks.push("demo login panel intact with 4 role buttons");
    } else { skipped.push("demo login: current client IP is not enabled"); }

    assert(errors.length === 0, `0 JS exceptions (got ${errors.length})`);
    assert(consoleErrors.length === 0, `0 console errors (got ${consoleErrors.length})`);

    const summary = {
      status: "PASS",
      base,
      checks_count: checks.length,
      skipped,
      checks,
      insights_1440: ins1440,
      insights_2560: ins2560,
      insights_390: ins390,
      overview_a: ovA,
      overview_390: ov390,
      js_errors: errors,
      console_errors: consoleErrors,
      timestamp: new Date().toISOString()
    };
    fs.writeFileSync(path.join(outDir, "browser_checks.json"), JSON.stringify(summary, null, 2) + "\n");
    console.log(JSON.stringify(summary, null, 2));
  } catch (err) {
    console.error("FAIL:", err.message);
    if (errors.length) console.error("JS Errors:", errors);
    if (consoleErrors.length) console.error("Console Errors:", consoleErrors);
    process.exitCode = 1;
  } finally {
    try { cleanupMongo(); } catch (error) {
      console.error("Fixture cleanup failed:", error.message);
      process.exitCode = 1;
    }
    try { ws?.close(); } catch {}
    try { chrome.kill(); } catch {}
    try { fs.rmSync(profile, { recursive: true, force: true }); } catch {}
  }
})();
