// Local acceptance: existing synthetic credentials are read locally, never logged.
const assert = require('node:assert/strict');
const fs = require('node:fs');
const path = require('node:path');
const { chromium } = require(process.env.PLAYWRIGHT_MODULE_PATH || 'playwright');

async function run() {
  const root = path.resolve(__dirname, '..');
  const output = path.join(root, 'tmp/acceptance/stage3');
  fs.mkdirSync(output, { recursive: true });
  const password = process.env.DEMO_PASSWORD || fs.readFileSync(path.join(root, '.env.demo'), 'utf8').trim().replace(/^DEMO_PASSWORD=/, '');
  const base = process.env.BTB_TEST_URL || 'http://127.0.0.1:8000';
  const browser = await chromium.launch({ headless: true, executablePath: process.env.BROWSER_EXECUTABLE || undefined });
  const report = { browser: browser.version(), layouts: [], denied: [], downloads: [], pageErrors: [], failedResources: [] };
  const pages = [];
  const localTime = (days) => new Date(Date.now() + (days * 24 + 7) * 3600000).toISOString().slice(0, 16);
  async function account(username) {
    const context = await browser.newContext({ viewport: { width: 1440, height: 1000 }, reducedMotion: 'reduce', acceptDownloads: true });
    const page = await context.newPage(); pages.push(page);
    page.on('pageerror', (e) => report.pageErrors.push(e.message));
    page.on('requestfailed', (r) => { if (r.failure()?.errorText !== 'net::ERR_ABORTED') report.failedResources.push(r.url()); });
    await page.goto(base + '/masuk/');
    await page.getByLabel('Nama pengguna', { exact: true }).fill(username);
    await page.getByLabel('Kata sandi', { exact: true }).fill(password);
    await page.getByRole('button', { name: 'Masuk ke portal' }).focus();
    await page.keyboard.press('Enter'); await page.waitForURL('**/portal/');
    return { page, context };
  }
  async function layouts(page, view) {
    for (const width of [360, 768, 1440]) {
      await page.setViewportSize({ width, height: 1000 });
      const metrics = await page.evaluate(() => ({ width: innerWidth, document: document.documentElement.scrollWidth }));
      assert(metrics.document <= metrics.width + 1, `${view}: ${JSON.stringify(metrics)}`);
      await page.screenshot({ path: path.join(output, `${view}-${width}.png`), fullPage: true });
      report.layouts.push({ view, ...metrics });
    }
  }
  async function choose(page, name, label) {
    const value = await page.locator(`[name="${name}"] option`).evaluateAll((opts, label) => opts.find(o => o.textContent.includes(label))?.value, label);
    assert(value, `Option missing: ${name} ${label}`);
    await page.locator(`[name="${name}"]`).selectOption(value); return value;
  }
  async function denied(context, route, expected, label, method = 'get', data = undefined) {
    const cookies = await context.cookies();
    const csrf = cookies.find(c => c.name === 'csrftoken')?.value;
    const response = await context.request[method](base + route, { form: data, headers: { 'X-CSRFToken': csrf || '', Referer: base + '/portal/' }, maxRedirects: 0 });
    assert.equal(response.status(), expected, label); report.denied.push({ label, status: expected });
  }
  async function download(page, label, expected) {
    const promise = page.waitForEvent('download');
    await page.getByRole('link', { name: label, exact: true }).click();
    const result = await promise; assert.equal(await result.failure(), null);
    assert.deepEqual(fs.readFileSync(await result.path()), expected);
    report.downloads.push({ filename: result.suggestedFilename(), bytes: expected.length, matched: true });
  }
  async function transition(page, taskPath, action, label) {
    await page.goto(base + taskPath + `status/${action}/`);
    await page.locator('[name="reason"]').fill('Pengujian browser sintetis');
    await page.getByRole('button', { name: label, exact: true }).click();
    await page.waitForURL(base + taskPath);
  }
  try {
    if (process.argv.includes('--inspect-existing')) {
      const previous = JSON.parse(fs.readFileSync(path.join(output, 'browser-results.json'), 'utf8'));
      const admin = await account('demo.admin');
      assert.equal((await admin.page.goto(base + '/kelola/')).status(), 200);
      const teacher = await account('demo.guru');
      const student = await account('demo.siswa.a');
      await teacher.page.goto(base + '/tugas/tambah/');
      await layouts(teacher.page, 'task-form-final');
      await teacher.page.goto(base + previous.taskPath);
      await layouts(teacher.page, 'task-detail-persisted');
      await teacher.page.goto(base + previous.taskPath + 'rekap/');
      assert(await teacher.page.getByRole('link', { name: 'Buka jawaban' }).isVisible());
      await teacher.page.goto(base + previous.taskPath + 'riwayat/');
      await layouts(teacher.page, 'task-history-persisted');
      await student.page.goto(base + '/tugas/');
      await layouts(student.page, 'task-list-persisted');
      await student.page.goto(base + previous.firstPath);
      assert.equal(await student.page.locator('.receipt-panel strong').textContent(), previous.receipt);
      assert.equal(await student.page.locator('.history-entry').count(), 2);
      await download(student.page, 'Unduh lampiran jawaban', Buffer.from('Lampiran jawaban pertama sintetis.'));
      await student.page.goto(base + previous.revisedPath);
      assert(await student.page.getByText('Nilai: 18,00 / 20,00', { exact: false }).isVisible());
      await download(student.page, 'Unduh lampiran jawaban', Buffer.from('Lampiran revisi sintetis.'));
      await denied(admin.context, previous.revisedPath, 403, 'Admin remains outside answer scope');
      report.persisted = true;
      assert.deepEqual(report.pageErrors, []); assert.deepEqual(report.failedResources, []);
      fs.writeFileSync(path.join(output, 'inspection-results.json'), JSON.stringify(report, null, 2));
      console.log(JSON.stringify(report, null, 2));
      return;
    }
    const admin = await account('demo.admin');
    await admin.page.getByRole('link', { name: 'Kelola akun dan data' }).click();
    await admin.page.waitForURL('**/kelola/');
    assert(await admin.page.getByRole('heading', { name: 'Data saat ini' }).isVisible());
    await layouts(admin.page, 'admin-summary');
    for (const model of ['academicyear', 'semester', 'classgroup', 'subject', 'studentprofile', 'enrollment', 'teachingassignment']) {
      assert.equal((await admin.page.goto(base + `/kelola/academics/${model}/`)).status(), 200);
    }
    const suffix = Date.now().toString(36);
    const username = `demo.admin.browser.${suffix}`;
    await admin.page.goto(base + '/kelola/accounts/user/add/');
    await admin.page.locator('[name="username"]').fill(username);
    await admin.page.locator('[name="first_name"]').fill('Akun Uji Admin Sintetis');
    await admin.page.locator('[name="password1"]').fill(password);
    await admin.page.locator('[name="password2"]').fill(password);
    await choose(admin.page, 'groups', 'Siswa');
    await admin.page.locator('[name="change_reason"]').fill('Membuat akun sintetis untuk pengujian');
    await admin.page.locator('[name="_save"]').click(); await admin.page.waitForURL(/\/accounts\/user\/\d+\/change\/$/);
    const userPath = new URL(admin.page.url()).pathname;
    await choose(admin.page, 'groups', 'Guru');
    await admin.page.locator('[name="is_active"]').uncheck();
    await admin.page.locator('[name="change_reason"]').fill('Uji perubahan peran dan penonaktifan');
    await admin.page.locator('[name="_save"]').click(); await admin.page.waitForURL('**/accounts/user/');
    await admin.page.goto(base + userPath);
    assert.equal(await admin.page.locator('[name="is_active"]').isChecked(), false);
    await admin.page.locator('[name="is_active"]').check();
    await admin.page.locator('[name="change_reason"]').fill('Aktifkan kembali akun uji');
    await layouts(admin.page, 'admin-account');
    await admin.page.locator('[name="_save"]').click(); await admin.page.waitForURL('**/accounts/user/');
    await admin.page.goto(base + userPath.replace(/change\/$/, 'history/'));
    assert(await admin.page.getByText('Uji perubahan peran dan penonaktifan', { exact: false }).count());
    await denied(admin.context, '/kelola/auth/group/', 403, 'Admin cannot edit role permissions');
    report.admin = { username: 'demo.admin', createdSyntheticUsername: username, audit: true };

    const teacher = await account('demo.guru');
    const student = await account('demo.siswa.a');
    const otherStudent = await account('demo.siswa.b');
    const otherTeacher = await account('demo.guru.b');
    for (const actor of [teacher, student]) {
      await denied(actor.context, '/kelola/', 403, 'Academic account admin GET');
      await denied(actor.context, '/kelola/accounts/user/add/', 403, 'Academic account admin POST', 'post', { username: 'forged.synthetic' });
    }
    await teacher.page.getByRole('link', { name: 'Buka Tugas', exact: false }).click();
    await teacher.page.getByRole('link', { name: 'Tambah tugas', exact: true }).click();
    const title = `DEMO Tugas Browser ${suffix}`;
    await choose(teacher.page, 'teaching_assignment', 'DEMO-MAPEL · DEMO Kelas A');
    await teacher.page.locator('[name="title"]').fill(title);
    await teacher.page.locator('[name="instructions"]').fill('Jawab dengan teks dan lampiran sintetis. Bukan tugas sekolah nyata.');
    await teacher.page.locator('[name="due_at"]').fill(localTime(2));
    await teacher.page.locator('[name="max_score"]').fill('20');
    await teacher.page.locator('[name="reason"]').fill('Tugas uji browser');
    const taskBytes = Buffer.from('Instruksi lampiran sintetis.');
    await teacher.page.locator('[name="attachment"]').setInputFiles({ name: 'instruksi.txt', mimeType: 'text/plain', buffer: taskBytes });
    await layouts(teacher.page, 'task-form');
    await teacher.page.getByRole('button', { name: 'Simpan draf', exact: true }).click();
    await teacher.page.waitForURL(/\/tugas\/\d+\/$/);
    const taskPath = new URL(teacher.page.url()).pathname;
    await denied(student.context, taskPath, 404, 'Student draft task');
    await transition(teacher.page, taskPath, 'publish', 'Terbitkan tugas');
    await student.page.goto(base + taskPath);
    await download(student.page, 'Unduh lampiran tugas', taskBytes);
    await student.page.getByRole('link', { name: 'Tulis jawaban' }).click();
    await student.page.locator('[name="text"]').fill('Jawaban pertama untuk uji browser.');
    await student.page.locator('[name="attachment"]').setInputFiles({ name: 'rusak.html', mimeType: 'text/html', buffer: Buffer.from('<html>bad</html>') });
    await student.page.getByRole('button', { name: 'Kumpulkan jawaban', exact: true }).click();
    assert(await student.page.getByText('Tipe lampiran tidak diizinkan', { exact: false }).isVisible());
    assert.equal(await student.page.locator('[name="text"]').inputValue(), 'Jawaban pertama untuk uji browser.');
    await layouts(student.page, 'answer-invalid');
    const answerBytes = Buffer.from('Lampiran jawaban pertama sintetis.');
    await student.page.locator('[name="attachment"]').setInputFiles({ name: 'jawaban.txt', mimeType: 'text/plain', buffer: answerBytes });
    await student.page.getByRole('button', { name: 'Simpan draf jawaban' }).click();
    await student.page.waitForURL(base + taskPath + 'jawab/');
    assert(await student.page.getByText('Draf tersimpan;', { exact: false }).isVisible());
    await student.page.getByRole('button', { name: 'Kumpulkan jawaban', exact: true }).focus();
    await student.page.keyboard.press('Enter');
    await student.page.waitForURL(/\/tugas\/jawaban\/\d+\/$/);
    const firstPath = new URL(student.page.url()).pathname;
    report.receipt = await student.page.locator('.receipt-panel strong').textContent();
    await download(student.page, 'Unduh lampiran jawaban', answerBytes);
    await layouts(student.page, 'receipt-first');
    await teacher.page.goto(base + taskPath + 'rekap/');
    await layouts(teacher.page, 'teacher-recap');
    await teacher.page.getByRole('link', { name: 'Buka jawaban' }).click();
    await teacher.page.getByRole('link', { name: 'Nilai / beri umpan balik' }).click();
    await teacher.page.locator('[name="score"]').fill('15');
    await teacher.page.locator('[name="comment"]').fill('Tambahkan contoh pada revisi.');
    await teacher.page.locator('[name="allow_revision"]').check();
    await teacher.page.locator('[name="revision_until"]').fill(localTime(3));
    await teacher.page.locator('[name="reason"]').fill('Penilaian pertama sintetis');
    await layouts(teacher.page, 'feedback-form');
    await teacher.page.getByRole('button', { name: 'Simpan penilaian' }).click();
    await teacher.page.waitForURL(base + firstPath);
    await teacher.page.getByRole('link', { name: 'Nilai / beri umpan balik' }).click();
    await teacher.page.locator('[name="score"]').fill('16');
    await teacher.page.locator('[name="allow_revision"]').check();
    await teacher.page.locator('[name="revision_until"]').fill(localTime(3));
    await teacher.page.locator('[name="reason"]').fill('Koreksi pemeriksaan sintetis');
    await teacher.page.getByRole('button', { name: 'Simpan penilaian' }).click();
    await teacher.page.waitForURL(base + firstPath);
    await student.page.goto(base + firstPath);
    assert.equal(await student.page.locator('.history-entry').count(), 2);
    await student.page.goto(base + taskPath);
    await student.page.getByRole('link', { name: 'Revisi jawaban', exact: true }).click();
    await student.page.locator('[name="text"]').fill('Jawaban revisi dengan contoh sintetis.');
    const revisedBytes = Buffer.from('Lampiran revisi sintetis.');
    await student.page.locator('[name="attachment"]').setInputFiles({ name: 'revisi.txt', mimeType: 'text/plain', buffer: revisedBytes });
    await student.page.getByRole('button', { name: 'Kumpulkan jawaban', exact: true }).click();
    await student.page.waitForURL(/\/tugas\/jawaban\/\d+\/$/);
    const revisedPath = new URL(student.page.url()).pathname;
    assert.notEqual(revisedPath, firstPath);
    await teacher.page.goto(base + revisedPath + 'nilai/');
    await teacher.page.locator('[name="score"]').fill('18');
    await teacher.page.locator('[name="comment"]').fill('Revisi sudah lengkap.');
    await teacher.page.locator('[name="reason"]').fill('Menilai versi revisi sintetis');
    await teacher.page.getByRole('button', { name: 'Simpan penilaian' }).click();
    await teacher.page.waitForURL(base + revisedPath);
    await student.page.reload();
    assert(await student.page.getByText('Nilai: 18,00 / 20,00', { exact: false }).isVisible());
    await download(student.page, 'Unduh lampiran jawaban', revisedBytes);
    await layouts(student.page, 'receipt-revised');
    await student.page.goto(base + firstPath); await download(student.page, 'Unduh lampiran jawaban', answerBytes);
    for (const actor of [otherStudent, otherTeacher]) {
      for (const route of [taskPath, taskPath + 'lampiran/', firstPath, firstPath + 'lampiran/', taskPath + 'rekap/']) {
        await denied(actor.context, route, 404, 'Cross class / teaching assignment');
      }
    }
    await denied(student.context, firstPath + 'nilai/', 403, 'Student grading POST', 'post', { score: '20' });
    await denied(admin.context, revisedPath, 403, 'Admin cannot read student answers');
    await student.page.goto(base + revisedPath);
    await student.page.evaluate(() => { document.documentElement.style.zoom = '2'; });
    assert(await student.page.evaluate(() => document.documentElement.scrollWidth <= innerWidth + 1));
    await student.page.screenshot({ path: path.join(output, 'receipt-zoom-200.png'), fullPage: true });
    await student.page.evaluate(() => { document.documentElement.style.zoom = ''; });
    await student.page.getByRole('link', { name: 'Unduh lampiran jawaban', exact: true }).focus();
    report.keyboardFocus = await student.page.locator(':focus').evaluate(el => ({ outline: getComputedStyle(el).outlineStyle, width: getComputedStyle(el).outlineWidth }));
    assert.notEqual(report.keyboardFocus.outline, 'none');
    report.reducedMotion = await student.page.evaluate(() => matchMedia('(prefers-reduced-motion: reduce)').matches);
    assert(report.reducedMotion);
    report.taskPath = taskPath; report.firstPath = firstPath; report.revisedPath = revisedPath;
    report.workflow = true; assert.deepEqual(report.pageErrors, []); assert.deepEqual(report.failedResources, []);
    fs.writeFileSync(path.join(output, 'browser-results.json'), JSON.stringify(report, null, 2));
    console.log(JSON.stringify(report, null, 2));
  } catch (error) {
    for (let i = 0; i < pages.length; i++) await pages[i].screenshot({ path: path.join(output, `failure-${i}.png`), fullPage: true }).catch(() => {});
    throw error;
  } finally { await browser.close(); }
}
run().catch(error => { console.error(error); process.exitCode = 1; });
