// Unit checks for unified discovery identity, search-mode, and leftover-tab guards.
const assert = require('node:assert/strict');
const fs = require('node:fs');
const vm = require('node:vm');

const productSrc = fs.readFileSync('src/web/static/product.js', 'utf8');
const htmlSrc = fs.readFileSync('src/web/static/product.html', 'utf8');
const dashSrc = fs.readFileSync('src/web/static/dashboard.js', 'utf8');

const start = productSrc.indexOf('  function normalizeSource(value) {');
const end = productSrc.indexOf('\n  function readableText(value) {', start);
assert.ok(start >= 0 && end > start, 'Missing helper functions in product.js');

const state = {
  filters: { source: 'all' },
  searchMode: 'bm25',
  bm25Available: true,
  titleIndexAvailable: true,
};
const ctx = vm.createContext({ state });
vm.runInContext(
  productSrc.slice(start, end) +
    '\nthis.jobIdentity = jobIdentity; this.effectiveSearchMode = effectiveSearchMode;',
  ctx
);

const same = (actual, expected, msg) => assert.equal(JSON.stringify(actual), JSON.stringify(expected), msg);

// Historical numeric ID vs published string ID collision ("77" vs "published:77")
same(
  ctx.jobIdentity({ id: 77, source: 'historical' }),
  { source: 'historical', id: '77', saveKey: '77', available: true },
  'historical numeric 77'
);
same(
  ctx.jobIdentity({ id: '77', source: 'published' }),
  { source: 'published', id: '77', saveKey: 'published:77', available: true },
  'published string 77'
);
same(
  ctx.jobIdentity({ id: '77', job_id: 'published:77', source: 'published', available: false }),
  { source: 'published', id: '77', saveKey: 'published:77', available: false },
  'unavailable published saved item'
);
same(
  ctx.jobIdentity({ id: 77, job_id: 77, source: 'historical', available: false }),
  { source: 'historical', id: '77', saveKey: '77', available: false },
  'unavailable historical saved item'
);
same(
  ctx.jobIdentity({ id: 'abc123def456', source: 'published' }),
  { source: 'published', id: 'abc123def456', saveKey: 'published:abc123def456', available: true },
  'published opaque hex ID never coerced to Number'
);
same(
  ctx.jobIdentity('published:xyz_99'),
  { source: 'published', id: 'xyz_99', saveKey: 'published:xyz_99', available: true },
  'prefixed string fallback'
);
same(
  ctx.jobIdentity(42, 'historical'),
  { source: 'historical', id: '42', saveKey: '42', available: true },
  'numeric primitive with hint'
);

// effectiveSearchMode rules
state.searchMode = 'bm25';
state.bm25Available = true;
state.titleIndexAvailable = true;
assert.equal(ctx.effectiveSearchMode('all'), 'bm25');
assert.equal(ctx.effectiveSearchMode('historical'), 'bm25');
assert.equal(ctx.effectiveSearchMode('published'), 'title_terms');
state.searchMode = 'contains';
assert.equal(ctx.effectiveSearchMode('published'), 'contains');
state.searchMode = 'bm25';
state.bm25Available = false;
assert.equal(ctx.effectiveSearchMode('all'), 'title_terms');
state.titleIndexAvailable = false;
assert.equal(ctx.effectiveSearchMode('historical'), 'contains');

// Guard against leftover two-tab switcher in JS/HTML/dashboard
assert.equal(/renderSourceSwitcher|source-switcher|source-tab/.test(productSrc), false, 'product.js has no source switcher');
assert.equal(/Tin mới đăng/.test(productSrc), false, 'product.js has no Tin mới đăng label');
assert.equal(/tách riêng với tin mới gửi/.test(htmlSrc), false, 'product.html updated');
assert.equal(/S\.openJob\(job\.id\)/.test(dashSrc), false, 'dashboard.js passes full job object to openJob');
assert.match(dashSrc, /Tin không còn hiển thị/, 'dashboard.js handles unavailable saved items');
assert.match(productSrc, /Tin không còn hiển thị/, 'product.js handles unavailable saved items');
assert.match(productSrc, /Áp dụng cho kho tin tham khảo/, 'product.js explains representative scope');
assert.match(productSrc, /Ưu tiên tin đã công bố, sau đó/, 'product.js explains unified ordering');

console.log('UNIFIED_UI_HELPERS_PASS');
