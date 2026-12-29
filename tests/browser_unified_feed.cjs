/* Live end-to-end acceptance for unified job discovery feed, saved published items,
 * unpublish handling, user isolation, BM25 historical ordering, 4-viewport responsiveness,
 * before/after & report replacement screenshots. Uses isolated temporary users only.
 */
const assert = require('node:assert/strict');
const crypto = require('node:crypto');
const fs = require('node:fs');
const os = require('node:os');
const path = require('node:path');
const { spawn, execFileSync } = require('node:child_process');

const root = path.resolve(__dirname, '..');
const base = 'http://127.0.0.1:8088';
const outDir = path.join(process.env.TINIX_BROWSER_OUTPUT_DIR || path.join(root, 'outputs'), 'unified_feed');
const baDir = path.join(outDir, 'screenshots');
const repDir = path.join(outDir, 'desktop');
for (const d of [outDir, baDir, repDir]) fs.mkdirSync(d, { recursive: true });

const prefix = 'qa_unified_' + Date.now();
const userA = prefix + '_a';
const userB = prefix + '_b';
const password = crypto.randomBytes(24).toString('base64url');
const profile = fs.mkdtempSync(path.join(os.tmpdir(), 'tinix-unified-'));
const port = 44000 + Math.floor(Math.random() * 6000);
const chrome = spawn(
  require('./chromium_path.cjs').chromiumPath(),
  [
    '--headless=new',
    '--no-sandbox',
    '--disable-dev-shm-usage',
    '--remote-debugging-address=127.0.0.1',
    '--remote-debugging-port=' + port,
    '--user-data-dir=' + profile,
    'about:blank'
  ],
  { stdio: 'ignore' }
);

let ws;
let seq = 0;
const pending = new Map();
const errors = [];
const consoleErrors = [];
const checks = [];
const createdSubmissionIds = [];
const sleep = (ms) => new Promise((r) => setTimeout(r, ms));

function send(method, params = {}, timeoutMs = 25000) {
  return new Promise((resolve, reject) => {
    const id = ++seq;
    const timer = setTimeout(() => {
      pending.delete(id);
      reject(new Error('CDP timeout ' + method));
    }, timeoutMs);
    pending.set(id, { resolve, reject, timer });
    ws.send(JSON.stringify({ id, method, params }));
  });
}

async function ev(expression) {
  const r = await send('Runtime.evaluate', { expression, awaitPromise: true, returnByValue: true });
  if (r.exceptionDetails) throw new Error(r.exceptionDetails.exception?.description || r.exceptionDetails.text);
  return r.result.value;
}

async function waitFor(expression, label, timeoutMs = 15000) {
  const deadline = Date.now() + timeoutMs;
  while (Date.now() < deadline) {
    try {
      if (await ev(expression)) return;
    } catch {}
    await sleep(100);
  }
  throw new Error('Wait timeout: ' + (label || expression));
}

async function go(url) {
  await send('Page.navigate', { url: 'about:blank' });
  await sleep(60);
  await send('Page.navigate', { url });
  await waitFor("document.readyState === 'complete' && !!window.TinixShared && !!window.TinixWorkflow", url);
}

async function api(url, method = 'GET', body) {
  return ev(`(async () => {
    const me = await (await fetch('/api/auth/me', { credentials: 'same-origin' })).json();
    const r = await fetch(${JSON.stringify(url)}, {
      method: ${JSON.stringify(method)},
      headers: {
        'Content-Type': 'application/json',
        ...(me.csrf_token ? { 'X-CSRF-Token': me.csrf_token } : {})
      },
      credentials: 'same-origin',
      ${body === undefined ? '' : `body: ${JSON.stringify(JSON.stringify(body))},`}
    });
    return { status: r.status, data: await r.json().catch(() => ({})) };
  })()`);
}

async function shot(targetPath) {
  const r = await send('Page.captureScreenshot', { format: 'png', captureBeyondViewport: false });
  fs.writeFileSync(targetPath, Buffer.from(r.data, 'base64'));
}

function recordCheck(cond, msg) {
  if (!cond) throw new Error('ASSERT FAIL: ' + msg);
  checks.push(msg);
}

function cleanupMongo() {
  const js = `
    const t = db.getSiblingDB("tinix");
    const users = t.app_users.find({ username: { $in: [${JSON.stringify(userA)}, ${JSON.stringify(userB)}] } }, { _id: 1 }).toArray().map(x => x._id);
    t.job_submissions.deleteMany({ $or: [{ owner_id: { $in: users } }, { _id: { $in: ${JSON.stringify(createdSubmissionIds)} } }] });
    t.app_saved_jobs.deleteMany({ user_id: { $in: users } });
    t.app_sessions.deleteMany({ user_id: { $in: users } });
    t.app_users.deleteMany({ _id: { $in: users } });
  `;
  execFileSync('python3', ['docker/mongo_admin.py', '--eval', js], { cwd: root, stdio: ['ignore', 'pipe', 'pipe'] });
}

(async () => {
  try {
    let pages;
    for (let n = 0; n < 80; n++) {
      try {
        pages = await (await fetch(`http://127.0.0.1:${port}/json/list`)).json();
        if (pages.some((p) => p.type === 'page')) break;
      } catch {}
      await sleep(100);
    }
    ws = new WebSocket(pages.find((p) => p.type === 'page').webSocketDebuggerUrl);
    await new Promise((r, j) => {
      ws.onopen = r;
      ws.onerror = j;
    });
    ws.onmessage = (e) => {
      const m = JSON.parse(e.data);
      if (m.method === 'Runtime.exceptionThrown') errors.push(m.params.exceptionDetails.text);
      if (m.method === 'Runtime.consoleAPICalled' && m.params.type === 'error') {
        const txt = m.params.args.map((a) => a.value ?? a.description ?? '').join(' ');
        // Ignore expected intentional 404 probe logged by Chromium
        if (!txt.includes('404 (Not Found)')) consoleErrors.push(txt);
      }
      if (m.id && pending.has(m.id)) {
        const p = pending.get(m.id);
        clearTimeout(p.timer);
        pending.delete(m.id);
        m.error ? p.reject(new Error(m.error.message)) : p.resolve(m.result);
      }
    };

    await send('Runtime.enable');
    await send('Page.enable');
    await send('Page.addScriptToEvaluateOnNewDocument', {
      source: `window.__unifiedReqs = []; const __origF = window.fetch; window.fetch = async (...a) => { const u = typeof a[0] === 'string' ? a[0] : (a[0]?.url || ''); const r = await __origF(...a); if (u.includes('/api/jobs?') || u.includes('/api/jobs-filters')) { window.__unifiedReqs.push(u); } return r; };`
    });

    // 1. Empty published state across 4 viewports + source menu + pagination + filters + legacy #publishedFeed
    const viewports = [
      [1920, 1080],
      [1440, 900],
      [1366, 768],
      [390, 844]
    ];
    const vpResults = {};
    for (const [w, h] of viewports) {
      await send('Emulation.setDeviceMetricsOverride', { width: w, height: h, deviceScaleFactor: 1, mobile: w < 500 });
      await go(base + '/#discover');
      await waitFor("!!document.querySelector('#jobSource') && document.querySelectorAll('#jobList .job-card').length > 0 && !document.querySelector('#jobList .skeleton')", 'discover ' + w);
      await sleep(220);
      const metrics = await ev(`(() => ({
        innerWidth: innerWidth,
        scrollWidth: document.documentElement.scrollWidth,
        overflow_x: document.documentElement.scrollWidth > innerWidth + 1,
        hasOldTabs: !!document.querySelector('.source-switcher, .source-tab'),
        sourceValue: document.querySelector('#jobSource')?.value,
        hasRepNote: document.querySelector('.canonical-filter-note')?.textContent?.includes('Áp dụng cho kho tin tham khảo'),
        metaNote: document.querySelector('#resultsMetaNote')?.textContent?.trim(),
        cardsCount: document.querySelectorAll('#jobList .job-card').length,
        hasAllSourceReq: (window.__unifiedReqs || []).some(u => u.includes('/api/jobs?') && u.includes('source=all'))
      }))()`);
      vpResults[`${w}x${h}`] = metrics;
      recordCheck(!metrics.overflow_x, `no horizontal overflow at ${w}x${h}`);
      recordCheck(!metrics.hasOldTabs, `no legacy 2-tab switcher at ${w}x${h}`);
      recordCheck(metrics.sourceValue === 'all' && metrics.hasRepNote && metrics.hasAllSourceReq, `unified default source=all and rep note at ${w}x${h}`);
      await shot(path.join(baDir, `after_discover_${w}x${h}.png`));
      if (w === 1440) {
        await shot(path.join(repDir, 'discover_unified_desktop.png'));
        // Capture open source menu
        await ev("document.querySelector('#jobSource').closest('.cselect').querySelector('.cselect-trigger').click()");
        await waitFor("document.querySelectorAll('.cselect-menu .cselect-option').length === 3", 'source menu open');
        await sleep(160);
        await shot(path.join(baDir, 'after_source_menu_1440x900.png'));
        await send('Input.dispatchKeyEvent', { type: 'keyDown', key: 'Escape', code: 'Escape' });
        await sleep(120);
      }
    }

    // Back to 1440x900 for functional tests
    await send('Emulation.setDeviceMetricsOverride', { width: 1440, height: 900, deviceScaleFactor: 1, mobile: false });
    await go(base + '/#discover');
    await waitFor("document.querySelectorAll('#jobList .job-card').length > 0 && !document.querySelector('#jobList .skeleton')", 'discover 1440');

    // Empty published filter state -> hides rep & education
    await ev("(() => { const s=document.querySelector('#jobSource'); s.value='published'; s.dispatchEvent(new Event('change',{bubbles:true})); })()");
    await waitFor("document.querySelector('#jobSource')?.value==='published' && !!document.querySelector('.state-empty') && document.querySelector('#jobRepresentativeOnly')?.disabled===true && !document.querySelector('#jobEducation')", 'empty published');
    recordCheck(true, 'empty published state hides/disables rep and education filters');

    // Rapid source switch: published -> historical -> all
    await ev("(() => { const s=document.querySelector('#jobSource'); s.value='historical'; s.dispatchEvent(new Event('change',{bubbles:true})); setTimeout(()=>{const s2=document.querySelector('#jobSource'); if(s2){s2.value='all'; s2.dispatchEvent(new Event('change',{bubbles:true}));}}, 30); })()");
    await waitFor("document.querySelector('#jobSource')?.value==='all' && document.querySelectorAll('#jobList .job-card').length > 0 && !document.querySelector('#jobList .skeleton')", 'rapid source switch settled');
    recordCheck(true, 'rapid source switching settles cleanly on source=all');

    // Page 1 -> Page 2 -> Page 1 disjointness & filter checks
    const p1Ids = await ev("[...document.querySelectorAll('#jobList .job-card')].map(c => c.dataset.saveKey)");
    await ev("document.querySelector('#jobPager button[aria-label=\"Trang sau\"]').click()");
    await waitFor("document.querySelector('#jobPager [aria-current=\"page\"]')?.textContent==='2' && document.querySelectorAll('#jobList .job-card').length > 0", 'page 2');
    const p2Ids = await ev("[...document.querySelectorAll('#jobList .job-card')].map(c => c.dataset.saveKey)");
    recordCheck(p1Ids.every((k) => !p2Ids.includes(k)), 'page 1 and page 2 IDs are disjoint');
    await ev("document.querySelector('#jobPager button[aria-label=\"Trang trước\"]').click()");
    await waitFor("document.querySelector('#jobPager [aria-current=\"page\"]')?.textContent==='1' && document.querySelectorAll('#jobList .job-card').length > 0", 'back to page 1');
    recordCheck(true, 'pagination returns cleanly to page 1');

    // No-results + clear filters
    await ev("document.querySelector('#jobQuery').value='zzzz_khong_co_tin_nao_99999'; document.querySelector('#consumerSearchForm').requestSubmit();");
    await waitFor("!!document.querySelector('.state-empty')", 'empty search state');
    await ev("document.querySelector('.state-empty button')?.click()");
    await waitFor("document.querySelector('#jobQuery')?.value==='' && document.querySelectorAll('#jobList .job-card').length > 0", 'cleared filters');
    recordCheck(true, 'no-results state and clear filters work');

    // Legacy #publishedFeed redirect
    await go(base + '/#publishedFeed');
    await waitFor("location.hash.startsWith('#discover') && location.hash.includes('source=published') && document.querySelector('#jobSource')?.value==='published'", 'legacy publishedFeed redirect');
    recordCheck(true, 'legacy #publishedFeed redirects to #discover?source=published');

    // 2. Full isolated lifecycle of ONE submission B (draft -> submitted -> approved -> published -> discover -> save -> saved -> overview -> archive -> 404 -> unavailable -> unsave)
    const accounts = JSON.parse(fs.readFileSync(path.join(root, '.secrets/ui_accounts.json'), 'utf8'));
    const revAcc = accounts.find((a) => a.role === 'reviewer');
    const pubAcc = accounts.find((a) => a.role === 'publisher');
    assert.ok(revAcc && pubAcc, 'Missing staff accounts');

    await go(base + '/#discover');
    recordCheck((await api('/api/auth/register', 'POST', { username: userA, display_name: 'Người thử Hợp Nhất A', password })).status === 201, 'register user A');
    recordCheck((await api('/api/auth/register', 'POST', { username: userB, display_name: 'Người thử Hợp Nhất B', password })).status === 201, 'register user B');
    recordCheck((await api('/api/auth/login', 'POST', { username: userA, password })).status === 200, 'login user A');

    const titleB = `Java Unified QA ${prefix}`;
    const contentB = {
      company_name: 'Công ty Cổ phần Kiểm thử Hợp Nhất',
      job_title: titleB,
      year: 2026,
      job_industry: 'IT phần mềm',
      location: 'Hồ Chí Minh',
      experience_level: '2 năm',
      salary: '25 - 35 triệu VND/tháng',
      job_description: 'Phát triển dịch vụ backend Java, API RESTful và tối ưu truy vấn dữ liệu lớn trong môi trường thực tế cùng đội ngũ kỹ sư.',
      requirements: 'Tối thiểu 2 năm kinh nghiệm lập trình Java, hiểu rõ SQL, thiết kế API và quy trình kiểm thử tự động.'
    };
    const draft = await api('/api/submissions', 'POST', { content: contentB });
    recordCheck(draft.status === 201 && draft.data?.id, 'user A creates draft B');
    const idB = draft.data.id;
    createdSubmissionIds.push(idB);

    // Confirm draft does NOT appear in source=all
    let feedCheck = await api('/api/jobs?source=all&q=Java&limit=20');
    recordCheck(!feedCheck.data.items.some((x) => String(x.id) === String(idB)), 'draft B hidden from public feed');

    // Submit B
    const sub = await api(`/api/submissions/${idB}/actions`, 'POST', { action: 'submit', expected_version: draft.data.version });
    recordCheck(sub.status === 200 && sub.data.status === 'submitted', 'user A submits B');
    feedCheck = await api('/api/jobs?source=all&q=Java&limit=20');
    recordCheck(!feedCheck.data.items.some((x) => String(x.id) === String(idB)), 'submitted B hidden from public feed');

    // Reviewer approves B
    await api('/api/auth/logout', 'POST', {});
    recordCheck((await api('/api/auth/login', 'POST', { username: revAcc.username, password: revAcc.password })).status === 200, 'login reviewer');
    const appRes = await api(`/api/submissions/${idB}/actions`, 'POST', { action: 'approve', expected_version: sub.data.version, reason: 'Kiểm thử luồng hợp nhất.' });
    recordCheck(appRes.status === 200 && appRes.data.status === 'approved', 'reviewer approves B');
    feedCheck = await api('/api/jobs?source=all&q=Java&limit=20');
    recordCheck(!feedCheck.data.items.some((x) => String(x.id) === String(idB)), 'approved (unpublished) B hidden from public feed');

    // Publisher publishes B
    await api('/api/auth/logout', 'POST', {});
    recordCheck((await api('/api/auth/login', 'POST', { username: pubAcc.username, password: pubAcc.password })).status === 200, 'login publisher');
    const pubRes = await api(`/api/submissions/${idB}/actions`, 'POST', { action: 'publish', expected_version: appRes.data.version, reason: 'Công bố để kiểm thử trang khám phá hợp nhất.' });
    recordCheck(pubRes.status === 200 && pubRes.data.status === 'published', 'publisher publishes B');

    // User A sees mixed feed on default #discover (published B first, then historical) + BM25 historical order matches!
    await api('/api/auth/logout', 'POST', {});
    recordCheck((await api('/api/auth/login', 'POST', { username: userA, password })).status === 200, 're-login user A');
    await send('Emulation.setDeviceMetricsOverride', { width: 1920, height: 1080, deviceScaleFactor: 1, mobile: false });
    await go(base + '/#discover');
    await waitFor(`document.querySelectorAll('#jobList .job-card').length > 1 && document.querySelector('#jobList .job-card')?.dataset.jobSource === 'published'`, 'mixed feed 1920');
    await sleep(220);
    await shot(path.join(baDir, 'after_mixed_feed_1920x1080.png'));
    await shot(path.join(repDir, 'discover_mixed_feed_desktop.png'));

    await send('Emulation.setDeviceMetricsOverride', { width: 1440, height: 900, deviceScaleFactor: 1, mobile: false });
    await go(base + '/#discover');
    await waitFor(`document.querySelector('#jobList .job-card')?.dataset.jobId === ${JSON.stringify(String(idB))}`, 'mixed feed 1440');
    await sleep(180);
    await shot(path.join(baDir, 'after_mixed_feed_1440x900.png'));

    // Verify card order & IDs match /api/jobs?source=all
    const allApi = await api('/api/jobs?source=all&limit=20&peek_pages=4');
    const domKeys = await ev("[...document.querySelectorAll('#jobList .job-card')].map(c => c.dataset.jobSource + ':' + c.dataset.jobId)");
    const apiKeys = allApi.data.items.map((x) => x.source + ':' + String(x.id));
    recordCheck(JSON.stringify(domKeys) === JSON.stringify(apiKeys), 'DOM card IDs/sources/order match /api/jobs?source=all');

    // Verify BM25 ranking separately for historical subset when published job B matches "Java"
    await ev("document.querySelector('#jobQuery').value='Java'; document.querySelector('#consumerSearchForm').requestSubmit();");
    await waitFor(`document.querySelector('#jobList .job-card')?.dataset.jobId === ${JSON.stringify(String(idB))} && document.querySelectorAll('#jobList .job-card[data-job-source=\"historical\"]').length > 0`, 'mixed Java BM25');
    const histBm25 = await api('/api/jobs?source=historical&search_mode=bm25&q=Java&limit=20');
    const domHistIds = await ev("[...document.querySelectorAll('#jobList .job-card[data-job-source=\"historical\"]')].map(c => c.dataset.jobId)");
    const apiHistIds = histBm25.data.items.slice(0, domHistIds.length).map((x) => String(x.id));
    recordCheck(JSON.stringify(domHistIds) === JSON.stringify(apiHistIds), 'historical BM25 order preserved when published job B is present');

    // Save published B + open detail modal (no cluster/canonical info)
    await ev(`document.querySelector('.job-card[data-job-id="${idB}"] .job-title-button').click()`);
    await waitFor(`document.querySelector('#jobDialog')?.open && document.querySelector('#jobDialogTitle')?.textContent.includes(${JSON.stringify(titleB)})`, 'published detail dialog');
    await sleep(180);
    const pubDetailText = await ev("document.querySelector('#jobDialogBody').textContent");
    recordCheck(!pubDetailText.includes('cluster_id') && !pubDetailText.includes('Mã đại diện'), 'published detail has no cluster or canonical info');
    await shot(path.join(baDir, 'after_published_detail_1440x900.png'));
    await shot(path.join(repDir, 'published_detail_desktop.png'));

    await ev("document.querySelector('#jobDialog [data-save-btn]').click()");
    await waitFor("document.querySelector('#jobDialog [data-save-btn]')?.getAttribute('aria-pressed') === 'true'", 'saved published B');
    await ev("document.querySelector('#jobDialog .dialog-close').click()");

    // Also save historical #1 so Tin đã lưu and Overview show BOTH sources together
    recordCheck((await api('/api/saved-jobs/1', 'PUT')).status === 200, 'user A also saves historical #1');

    await go(base + '/app#saved');
    await waitFor("document.querySelectorAll('#jobList .job-card').length === 2", 'saved mixed 2 cards');
    await sleep(220);
    await shot(path.join(baDir, 'after_saved_mixed_1440x900.png'));
    await shot(path.join(repDir, 'saved_unified_desktop.png'));
    const savedKeys = await ev("[...document.querySelectorAll('#jobList .job-card')].map(c => c.dataset.saveKey)");
    recordCheck(savedKeys.includes(`published:${idB}`) && savedKeys.includes('1'), 'Tin đã lưu holds both published:<id> and historical 1');

    // Reopen B from Tin đã lưu
    await ev(`document.querySelector('.job-card[data-save-key="published:${idB}"] .job-title-button').click()`);
    await waitFor(`document.querySelector('#jobDialog')?.open && document.querySelector('#jobDialogTitle')?.textContent.includes(${JSON.stringify(titleB)})`, 'reopened B from saved');
    await ev("document.querySelector('#jobDialog .dialog-close').click()");
    recordCheck(true, 'reopened published B cleanly from Tin đã lưu');

    // Check /app#overview (#overviewSavedCard)
    await go(base + '/app#overview');
    await waitFor("document.querySelectorAll('#overviewSavedCard .ov-saved-item').length === 2", 'overview saved 2 items');
    await sleep(220);
    await shot(path.join(baDir, 'after_overview_dashboard_1440x900.png'));
    await shot(path.join(repDir, 'overview_unified_desktop.png'));

    // Check User B isolation
    await api('/api/auth/logout', 'POST', {});
    recordCheck((await api('/api/auth/login', 'POST', { username: userB, password })).status === 200, 'login user B');
    const bSaved = await api('/api/saved-jobs');
    const bOv = await api('/api/me/overview');
    recordCheck(bSaved.data.total === 0 && bOv.data.kpis.saved_total === 0 && bOv.data.kpis.submissions_total === 0, 'user B isolated from user A');

    // Publisher archives (unpublishes) B
    await api('/api/auth/logout', 'POST', {});
    recordCheck((await api('/api/auth/login', 'POST', { username: pubAcc.username, password: pubAcc.password })).status === 200, 're-login publisher');
    const archRes = await api(`/api/submissions/${idB}/actions`, 'POST', { action: 'archive', expected_version: pubRes.data.version, reason: 'Kiểm thử ngừng công bố.' });
    recordCheck(archRes.status === 200 && archRes.data.status === 'archived', 'publisher archives B');

    // User A checks archived B disappeared from discover, 404 closes dialog, saved & overview show "Tin không còn hiển thị", and unsave works!
    await api('/api/auth/logout', 'POST', {});
    recordCheck((await api('/api/auth/login', 'POST', { username: userA, password })).status === 200, 're-login user A post-archive');
    await go(base + '/#discover');
    await waitFor("document.querySelectorAll('#jobList .job-card').length > 0 && !document.querySelector('#jobList .skeleton')", 'discover post-archive');
    const postArchIds = await ev("[...document.querySelectorAll('#jobList .job-card')].map(c => c.dataset.jobId)");
    recordCheck(!postArchIds.includes(String(idB)), 'archived B disappeared from default discover');

    // Test 404 handling via openJob on archived published ID
    await ev(`window.TinixShared.openJob({ id: ${JSON.stringify(idB)}, source: 'published' })`);
    await waitFor("!document.querySelector('#jobDialog')?.open && document.querySelector('#toastRegion')?.textContent.includes('Tin không còn hiển thị')", '404 closed modal & toasted');
    recordCheck(true, '404 on archived published job closes dialog and shows concise notice');

    // Check Tin đã lưu shows ONLY "Tin không còn hiển thị" (no old titleB!)
    await go(base + '/app#saved');
    await waitFor("document.querySelectorAll('#jobList .job-card').length === 2", 'saved post-archive');
    await sleep(180);
    const unavailCard = await ev(`(() => { const c = document.querySelector('.job-card[data-save-key="published:${idB}"]'); return c ? { text: c.textContent, unavail: c.classList.contains('is-unavailable') } : null; })()`);
    recordCheck(Boolean(unavailCard?.unavail && unavailCard.text.includes('Tin không còn hiển thị') && !unavailCard.text.includes(titleB)), 'saved unavailable item hides old content');
    await shot(path.join(baDir, 'after_saved_unavailable_1440x900.png'));

    // Check Overview also hides old content & allows unsave
    await go(base + '/app#overview');
    await waitFor("document.querySelectorAll('#overviewSavedCard .ov-saved-item').length === 2", 'overview post-archive');
    const ovUnavailText = await ev("document.querySelector('#overviewSavedCard').textContent");
    recordCheck(ovUnavailText.includes('Tin không còn hiển thị') && !ovUnavailText.includes(titleB), 'overview recent_saved hides archived content');

    // Unsave archived B from Overview
    await ev("document.querySelector('#overviewSavedCard .ov-saved-item button.button-secondary')?.click()");
    await waitFor("document.querySelectorAll('#overviewSavedCard .ov-saved-item').length === 1", 'unsaved unavailable B from overview');
    recordCheck(true, 'unsave unavailable published item from overview works');

    recordCheck(errors.length === 0, `0 JS exceptions (got ${errors.length})`);
    recordCheck(consoleErrors.length === 0, `0 unexpected console errors (got ${consoleErrors.length})`);

    const summary = {
      status: 'PASS',
      checks_count: checks.length,
      checks,
      viewports: vpResults,
      js_errors: errors,
      console_errors: consoleErrors,
      timestamp: new Date().toISOString()
    };
    fs.writeFileSync(path.join(outDir, 'browser_checks.json'), JSON.stringify(summary, null, 2));
    console.log('BROWSER_UNIFIED_FEED_PASS', checks.length);
  } catch (err) {
    console.error('FAIL:', err.stack || err.message);
    if (errors.length) console.error('JS_ERRORS:', errors);
    if (consoleErrors.length) console.error('CONSOLE_ERRORS:', consoleErrors);
    process.exitCode = 1;
  } finally {
    try { cleanupMongo(); } catch (e) { console.error('Cleanup error:', e.message); process.exitCode = 1; }
    try { ws?.close(); } catch {}
    try { chrome.kill(); } catch {}
    setTimeout(() => fs.rmSync(profile, { recursive: true, force: true }), 500).unref();
  }
})();
