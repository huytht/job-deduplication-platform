/* Read-only DOM acceptance using mocked filter/search responses. No Mongo writes. */
const assert = require('node:assert/strict');
const fs = require('node:fs');
const os = require('node:os');
const path = require('node:path');
const { spawn } = require('node:child_process');
const base = process.env.TINIX_BASE_URL || 'http://127.0.0.1:8088';
const profile = fs.mkdtempSync(path.join(os.tmpdir(), 'tinix-filters-'));
const port = 41000 + Math.floor(Math.random() * 10000);
const chrome = spawn(require('./chromium_path.cjs').chromiumPath(), [
  '--headless=new', '--no-sandbox', '--remote-debugging-address=127.0.0.1',
  '--remote-debugging-port=' + port, '--user-data-dir=' + profile, 'about:blank'
], { stdio: 'ignore' });
const sleep = ms => new Promise(resolve => setTimeout(resolve, ms));
let ws, seq = 0;
const pending = new Map(), errors = [];
function send(method, params = {}) {
  return new Promise((resolve, reject) => {
    const id = ++seq;
    const timer = setTimeout(() => { pending.delete(id); reject(Error('CDP timeout ' + method)); }, 15000);
    pending.set(id, { resolve, reject, timer });
    ws.send(JSON.stringify({ id, method, params }));
  });
}
async function evaluate(expression) {
  const r = await send('Runtime.evaluate', { expression, awaitPromise: true, returnByValue: true });
  if (r.exceptionDetails) throw Error(r.exceptionDetails.exception?.description || r.exceptionDetails.text);
  return r.result.value;
}
async function wait(expression) {
  for (let n = 0; n < 80; n++) { if (await evaluate(expression)) return; await sleep(100); }
  throw Error('Wait timeout: ' + expression);
}
async function change(id, value) {
  const count = await evaluate('window.filterRequests.length');
  await evaluate(`(()=>{const s=document.getElementById(${JSON.stringify(id)});s.value=${JSON.stringify(value)};s.dispatchEvent(new Event('change',{bubbles:true}));})()`);
  await wait(`window.filterRequests.length>${count} && !!document.querySelector('#jobPager button')`);
}
async function lastParams() { return new URL(await evaluate('window.filterRequests.at(-1)'), base).searchParams; }
(async () => {
  try {
    let pages;
    for (let n = 0; n < 80; n++) { try { pages = await (await fetch(`http://127.0.0.1:${port}/json/list`)).json(); break; } catch { await sleep(100); } }
    ws = new WebSocket(pages.find(p => p.type === 'page').webSocketDebuggerUrl);
    await new Promise((resolve, reject) => { ws.onopen = resolve; ws.onerror = reject; });
    ws.onmessage = e => {
      const m = JSON.parse(e.data);
      if (m.method === 'Runtime.exceptionThrown') errors.push(m.params.exceptionDetails.text);
      if (pending.has(m.id)) { const p = pending.get(m.id); clearTimeout(p.timer); pending.delete(m.id); m.error ? p.reject(Error(m.error.message)) : p.resolve(m.result); }
    };
    await send('Runtime.enable'); await send('Page.enable');
    await send('Page.addScriptToEvaluateOnNewDocument', { source: `
      window.filterRequests=[];
      const originalFetch=window.fetch.bind(window);
      window.fetch=async (input,init)=>{
        const url=new URL(typeof input==='string'?input:input.url,location.href);
        if(url.pathname==='/api/jobs-filters')return new Response(JSON.stringify({
          industries:['IT phần mềm'],industry_counts:{'IT phần mềm':7367},years:[2026],locations:['Hà Nội'],
          title_index_available:true,bm25_available:true,advanced_filters_available:!location.search.includes('unavailable'),
          salary_options:[{value:'10_20',label:'Từ 10 đến dưới 20 triệu / tháng'}],
          experience_options:[{value:'1_3',label:'Từ 1 đến dưới 3 năm'}],
          education_options:[{value:'đại học',label:'Đại học'}]
        }),{headers:{'Content-Type':'application/json'}});
        if(url.pathname==='/api/jobs'){
          window.filterRequests.push(url.href);
          return new Response(JSON.stringify({items:[{id:1,job_title:'Kiểm thử bộ lọc',company_name:'Công ty kiểm thử',year:2026}],next_cursor:'mock-next',page_cursors:['mock-next'],has_more_after_peek:true}),{headers:{'Content-Type':'application/json'}});
        }
        return originalFetch(input,init);
      };` });
    await send('Page.navigate', { url: base });
    await wait("!!document.querySelector('#jobSalary') && !!document.querySelector('#jobPager button')");
    await change('jobSalary', '10_20');
    await change('jobExperience', '1_3');
    await change('jobEducation', 'đại học');
    let params = await lastParams();
    assert.equal(params.get('source'), 'all');
    assert.equal(params.get('salary_band'), '10_20');
    assert.equal(params.get('experience_band'), '1_3');
    assert.equal(params.get('education'), 'đại học');
    assert.match(await evaluate("document.querySelector('#activeFiltersBar').textContent"), /Đại học/);
    assert.match(await evaluate("document.querySelector('#activeFiltersBar').textContent"), /Từ 10 đến dưới 20 triệu/);
    await evaluate("document.querySelector('#jobPager button[aria-label=\"Trang sau\"]').click()");
    await wait("document.querySelector('#jobPager [aria-current=page]')?.textContent==='2'");
    assert.equal((await lastParams()).get('after'), 'mock-next');
    await change('jobSearchMode', 'title_terms');
    params = await lastParams();
    assert.equal(params.has('after'), false);
    assert.equal(params.get('source'), 'all');
    assert.equal(params.get('salary_band'), '10_20');
    assert.equal(params.get('experience_band'), '1_3');
    assert.equal(params.get('education'), 'đại học');
    assert.equal(params.get('search_mode'), 'title_terms');
    await evaluate("document.querySelector('#consumerSearchForm').requestSubmit()");
    await wait("document.querySelector('#jobPager [aria-current=page]')?.textContent==='1'");
    assert.equal((await lastParams()).get('education'), 'đại học');
    await evaluate("[...document.querySelectorAll('#activeFiltersBar button')].find(b=>b.getAttribute('aria-label')?.startsWith('Bỏ lọc Mức lương')).click()");
    await wait("document.querySelector('#jobSalary')?.value===''");
    params = await lastParams();
    assert.equal(params.has('salary_band'), false);
    assert.equal(params.get('experience_band'), '1_3');
    await evaluate("[...document.querySelectorAll('#activeFiltersBar button')].find(b=>b.textContent==='Xóa tất cả').click()");
    await wait("document.querySelector('#activeFiltersBar')?.hidden===true");
    params = await lastParams();
    for (const key of ['salary_band','experience_band','education']) assert.equal(params.has(key), false);
    await send('Page.navigate', { url: base + '?unavailable=1' });
    await wait("!!document.querySelector('#jobIndustry') && !!document.querySelector('#jobPager button')");
    assert.equal(await evaluate("!!document.querySelector('#jobSalary,#jobExperience,#jobEducation')"), false);
    assert.deepEqual(errors, []);
    console.log('BROWSER_ADVANCED_FILTERS_PASS: mocked API labels, combined parameters, submit persistence, paging and reset, search mode persistence, individual/all removal, unavailable controls hidden; no runtime errors.');
  } finally {
    ws?.close(); chrome.kill();
    setTimeout(() => fs.rmSync(profile, { recursive: true, force: true }), 500).unref();
  }
})().catch(error => { console.error(error.stack); process.exitCode = 1; });
