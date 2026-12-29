// Unit tests for UI helpers: formatSalaryDisplay, compareSalaryMeaning, appendTextDifference, and research wording.
const assert = require('node:assert/strict');
const fs = require('node:fs');
const vm = require('node:vm');

const productSrc = fs.readFileSync('src/web/static/product.js', 'utf8');
const appSrc = fs.readFileSync('src/web/static/app.js', 'utf8');
const indexHtml = fs.readFileSync('src/web/static/index.html', 'utf8');
const workflowSrc = fs.readFileSync('src/web/static/workflow.js', 'utf8');

// Slice real functions from product.js without bootstrapping DOM
const diffStart = productSrc.indexOf('  const DIFF_TOKEN_RE =');
const safeDateStart = productSrc.indexOf('  function safeDate(value) {');
assert.ok(diffStart >= 0 && safeDateStart > diffStart, 'Could not slice helper block before safeDate');

const numberFormat = new Intl.NumberFormat('vi-VN');
function createNode(type, text = '') {
  return {
    type,
    text,
    children: [],
    className: '',
    get textContent() {
      return this.children.length ? this.children.map((c) => c.textContent).join('') : this.text;
    },
    set textContent(v) {
      this.text = String(v ?? '');
      this.children = [];
    },
    append(...nodes) {
      this.children.push(...nodes);
    },
  };
}

const context = vm.createContext({
  Intl,
  Number,
  String,
  Map,
  Set,
  Math,
  Uint8Array,
  Uint16Array,
  Array,
  Object,
  numberFormat,
  document: {
    createTextNode: (t) => createNode('text', t),
  },
  make: (tag, cls, text) => {
    const n = createNode(tag, text || '');
    n.className = cls || '';
    return n;
  },
});

vm.runInContext(
  productSrc.slice(diffStart, safeDateStart)
    + '\nthis.formatSalaryDisplay = formatSalaryDisplay;'
    + '\nthis.compareSalaryMeaning = compareSalaryMeaning;'
    + '\nthis.appendTextDifference = appendTextDifference;',
  context
);

const { formatSalaryDisplay, compareSalaryMeaning, appendTextDifference } = context;

function runDiff(cur, oth, limit = 1200) {
  const parent = createNode('dd');
  appendTextDifference(parent, cur, oth, limit);
  const marks = parent.children.filter((c) => c.type === 'mark').map((c) => c.textContent);
  return { text: parent.textContent, marks };
}

function same(actual, expected, msg) {
  assert.equal(JSON.stringify(actual), JSON.stringify(expected), msg);
}

// --- formatSalaryDisplay ---
same(formatSalaryDisplay('0 VND'), { text: 'Chưa xác định', title: '0 VND', isPlaceholder: true });
same(formatSalaryDisplay('0 VNĐ'), { text: 'Chưa xác định', title: '0 VNĐ', isPlaceholder: true });
same(formatSalaryDisplay('  0   vnd  '), { text: 'Chưa xác định', title: '0 vnd', isPlaceholder: true });

// Must NOT turn ranges starting with 0 into "Chưa xác định"
const zeroRange = formatSalaryDisplay('0 - 3.000.000 VND');
assert.notEqual(zeroRange.text, 'Chưa xác định');
assert.equal(zeroRange.isPlaceholder, undefined);
const zeroMonthRange = formatSalaryDisplay('0 - 3000000 VND MONTH');
assert.notEqual(zeroMonthRange.text, 'Chưa xác định');

// Preserve existing VND MONTH formatter
const monthly = formatSalaryDisplay('30000000 - 40000000 VND MONTH');
assert.equal(monthly.text, '30.000.000 – 40.000.000 VND/tháng');
assert.equal(monthly.title, '30000000 - 40000000 VND MONTH');
assert.equal(formatSalaryDisplay('12 triệu').text, '12 triệu');
assert.equal(formatSalaryDisplay('Thỏa thuận').text, 'Thỏa thuận');
assert.equal(formatSalaryDisplay('1500 USD MONTH').text, '1.500 USD/tháng');

// --- compareSalaryMeaning ---
assert.equal(compareSalaryMeaning('15000000 - 45000000 VND MONTH', '15.000.000 – 45.000.000 VND/tháng'), 'same');
assert.equal(compareSalaryMeaning('15 - 45 triệu', '15.000.000 - 45.000.000 VND'), 'same');
assert.equal(compareSalaryMeaning('15.000.000 - 45.000.000 VND', '8.000.000 - 50.000.000 VND'), 'different');
assert.equal(compareSalaryMeaning('15 triệu', '20000000 VND MONTH'), 'insufficient');
assert.equal(compareSalaryMeaning('15 - 45 triệu/tháng', '8000000 - 50000000 VND'), 'insufficient');
assert.equal(compareSalaryMeaning('15 triệu/tháng', '15000000 VND MONTH'), 'same');
assert.equal(compareSalaryMeaning('2000 USD MONTH', '2500 USD/tháng'), 'different');
assert.equal(compareSalaryMeaning('2000 USD MONTH', '45.000.000 VND/tháng'), 'insufficient');
assert.equal(compareSalaryMeaning('2000 USD MONTH', '24000 USD YEAR'), 'insufficient');
assert.equal(compareSalaryMeaning('0 VND', '10 - 20 triệu'), 'insufficient');
assert.equal(compareSalaryMeaning('', '10 - 20 triệu'), 'insufficient');
assert.equal(compareSalaryMeaning('Thỏa thuận', 'thoả thuận'), 'same');
assert.equal(compareSalaryMeaning('Thỏa thuận', '10 - 20 triệu'), 'insufficient');
assert.equal(compareSalaryMeaning('Theo chính sách công ty', '10 - 20 triệu'), 'insufficient');

// --- Bidirectional diff cases ---
// 1. Case & punctuation only -> 0 marks, original text preserved
{
  const a = 'Phát triển backend dùng Java. Làm việc nhóm!';
  const b = 'phát triển backend dùng java, làm việc nhóm.';
  const ab = runDiff(a, b);
  const ba = runDiff(b, a);
  same(ab.marks, []);
  same(ba.marks, []);
  assert.equal(ab.text, a);
  assert.equal(ba.text, b);
}

// 2. Added "Backend" in title -> ONLY "Backend" marked, NO "∅" on the other side
{
  const ab = runDiff('Java Backend Developer', 'Java Developer');
  const ba = runDiff('Java Developer', 'Java Backend Developer');
  same(ab.marks, ['Backend']);
  same(ba.marks, []);
  assert.ok(!ba.text.includes('∅'));
}

// 3. Experience "1 năm" vs "3 năm"
{
  const ab = runDiff('Yêu cầu 1 năm kinh nghiệm.', 'Yêu cầu 3 năm kinh nghiệm.');
  const ba = runDiff('Yêu cầu 3 năm kinh nghiệm.', 'Yêu cầu 1 năm kinh nghiệm.');
  same(ab.marks, ['1']);
  same(ba.marks, ['3']);
}

// 4. Tech stack "C++" vs "C#"
{
  const ab = runDiff('Thành thạo C++ và SQL.', 'Thành thạo C# và SQL.');
  const ba = runDiff('Thành thạo C# và SQL.', 'Thành thạo C++ và SQL.');
  same(ab.marks, ['C++']);
  same(ba.marks, ['C#']);
}

// 5. Salary numeric diff
{
  const ab = runDiff('15.000.000 - 45.000.000 VND', '8.000.000 - 50.000.000 VND');
  const ba = runDiff('8.000.000 - 50.000.000 VND', '15.000.000 - 45.000.000 VND');
  same(ab.marks, ['15.000.000 - 45.000.000']);
  same(ba.marks, ['8.000.000 - 50.000.000']);
}

// 6. Negation words
{
  const ab = runDiff('Không yêu cầu bằng đại học.', 'Yêu cầu bằng đại học.');
  const ba = runDiff('Yêu cầu bằng đại học.', 'Không yêu cầu bằng đại học.');
  same(ab.marks, ['Không']);
  same(ba.marks, []);
}

// 7. Multiple separate differences without highlighting shared middle
{
  const a = 'Xây dựng hệ thống Python cho ngân hàng tại Hà Nội.';
  const b = 'Xây dựng hệ thống Java cho ngân hàng tại Đà Nẵng.';
  const ab = runDiff(a, b);
  same(ab.marks, ['Python', 'Hà Nội']);
  assert.ok(!ab.marks.some((m) => m.includes('ngân hàng')));
}

// 8. Decimals & year ranges (en-dash == hyphen)
{
  same(runDiff('Kinh nghiệm 1–3 năm, hệ số 1,5.', 'Kinh nghiệm 1-3 năm, hệ số 1,5.').marks, []);
  same(runDiff('Kinh nghiệm 1–3 năm.', 'Kinh nghiệm 3–5 năm.').marks, ['1–3']);
}

// 9. Empty fields -> never emit "∅"
{
  const ab = runDiff('', 'Có nội dung');
  assert.equal(ab.text, '');
  same(ab.marks, []);
  assert.ok(!ab.text.includes('∅'));
}

// 10. Long text stays fast (fallback path when nA * nB > 160000)
{
  const baseWords = Array.from({ length: 480 }, (_, idx) => `tu${idx}`);
  const longA = ['khacA', ...baseWords, 'cuoiA'].join(' ');
  const longB = ['khacB', ...baseWords.map((w, i) => (i === 240 ? 'thay240' : w)), 'cuoiB'].join(' ');
  const t0 = Date.now();
  const res = runDiff(longA, longB, 4000);
  const elapsed = Date.now() - t0;
  assert.ok(elapsed < 500, `Diff took too long: ${elapsed}ms`);
  assert.ok(res.marks.includes('khacA'));
  assert.ok(res.marks.includes('cuoiA'));
  assert.ok(!res.marks.includes('tu10'));
}

// --- Forbidden internal wording checks ---
for (const bad of ['Chặng 3A', 'Chặng 3B', 'Chặng 2', 'Hướng 0B', 'Mốc 3', 'Khóa bắc cầu', 'Chặn bắc cầu', 'chặn bắc cầu', 'đồ thị sạch', 'Dữ liệu sạch cuối', 'Quy luật mở rộng']) {
  assert.ok(!appSrc.includes(bad), `app.js still contains forbidden text: ${bad}`);
  assert.ok(!indexHtml.includes(bad), `index.html still contains forbidden text: ${bad}`);
}
assert.ok(workflowSrc.includes('Độ tương đồng từ khóa'));
assert.ok(workflowSrc.includes('Không có cảnh báo về địa điểm hoặc yêu cầu kinh nghiệm'));
assert.ok(workflowSrc.includes('Mức lương khác nhau'));
assert.ok(workflowSrc.includes('Chưa có tin cùng doanh nghiệp và năm đăng để đối chiếu.'));

console.log('UI_DIFF_SALARY_A1_TESTS_PASS');
