// Execute the actual safeDate body without bootstrapping or modifying the UI.
const assert = require('node:assert/strict');
const fs = require('node:fs');
const vm = require('node:vm');
const source = fs.readFileSync('src/web/static/product.js', 'utf8');
const start = source.indexOf('  function safeDate(value) {');
const end = source.indexOf('\n  function foldAscii', start);
assert.ok(start >= 0 && end > start);
const context = vm.createContext({ Intl, Date, Number, valueText: String });
vm.runInContext(source.slice(start, end) + '\nthis.safeDate = safeDate;', context);
const format = (iso) => new Intl.DateTimeFormat('vi-VN', {
  dateStyle: 'medium', timeStyle: 'short', timeZone: 'Asia/Ho_Chi_Minh'
}).format(new Date(iso));
const safeDate = context.safeDate;
for (const value of ['2026-12-29T05:03:00Z', '2026-12-29T05:03:00+00:00',
  '2026-12-29T12:03:00+07:00', '2026-12-29T05:03:00']) {
  assert.equal(safeDate(value), format('2026-12-29T05:03:00Z'));
  assert.match(safeDate(value), /12:03/);
}
assert.equal(safeDate('2026-12-29T17:03:00Z'), format('2026-12-29T17:03:00Z'));
assert.match(safeDate('2026-12-29T17:03:00Z'), /00:03.*30|30.*00:03/);
assert.equal(safeDate('2026-12-29T23:03:00-04:00'), format('2026-12-30T03:03:00Z'));
assert.equal(safeDate('2026-12-29'), new Intl.DateTimeFormat('vi-VN', {
  dateStyle: 'medium', timeZone: 'UTC'
}).format(new Date('2026-12-29T00:00:00Z')));
for (const value of [undefined, null, '', '   ']) assert.equal(safeDate(value), '—');
assert.equal(safeDate('not-a-date'), 'not-a-date');
console.log(`safeDate regression PASS (TZ=${process.env.TZ || 'default'})`);
