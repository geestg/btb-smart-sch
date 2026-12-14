// End-to-end Materi acceptance with synthetic accounts and generated UTF-8 fixtures.
const assert = require('node:assert/strict');
const fs = require('node:fs');
const path = require('node:path');
const { chromium } = require(process.env.PLAYWRIGHT_MODULE_PATH || 'playwright');

async function run() {
  const root = path.resolve(__dirname, '..');
  const output = path.join(root, 'tmp', 'acceptance', 'materials');
  fs.mkdirSync(output, { recursive: true });
  const password = process.env.DEMO_PASSWORD || fs.readFileSync(path.join(root, '.env.demo'), 'utf8').trim().replace(/^DEMO_PASSWORD=/, '');
  const base = process.env.BTB_TEST_URL || 'http://127.0.0.1:8000';
  const browser = await chromium.launch({ headless: true, executablePath: process.env.BROWSER_EXECUTABLE || undefined });
  const report = { browser: browser.version(), layouts: [], denied: [], downloads: [], pageErrors: [], failedResources: [] };
  const pages = [];
  async function account(username) {
    const context = await browser.newContext({ viewport: { width: 1440, height: 1000 }, reducedMotion: 'reduce', acceptDownloads: true });
    const page = await context.newPage();
    pages.push(page);
    page.on('pageerror', (error) => report.pageErrors.push(error.message));
    page.on('requestfailed', (request) => {
      if (!(request.url().includes('/lampiran/') && request.failure()?.errorText === 'net::ERR_ABORTED')) report.failedResources.push(request.url());
    });
    await page.goto(base + '/masuk/');
    await page.getByLabel('Nama pengguna', { exact: true }).fill(username);
    await page.getByLabel('Kata sandi', { exact: true }).fill(password);
    await page.getByRole('button', { name: 'Masuk ke portal' }).focus();
    await page.keyboard.press('Enter');
    await page.waitForURL('**/portal/');
    return { context, page };
  }
  async function layouts(page, label, widths = [360, 768, 1440]) {
    for (const width of widths) {
      await page.setViewportSize({ width, height: 1000 });
      const metrics = await page.evaluate(() => ({ width: innerWidth, document: document.documentElement.scrollWidth }));
      assert(metrics.document <= metrics.width + 1, `${label} overflow: ${JSON.stringify(metrics)}`);
      report.layouts.push({ view: label, ...metrics });
      await page.screenshot({ path: path.join(output, `${label}-${width}.png`), fullPage: true });
    }
  }
  async function choose(page, name, text) {
    const value = await page.locator(`[name="${name}"] option`).evaluateAll((options, expected) => options.find((option) => option.textContent.includes(expected))?.value, text);
    assert(value, `Missing ${name} option ${text}`);
    await page.locator(`[name="${name}"]`).selectOption(value);
  }
  async function status(page, materialPath, action, label, reason) {
    await page.goto(base + materialPath + `status/${action}/`);
    await page.locator('[name="reason"]').fill(reason);
    await page.getByRole('button', { name: label, exact: true }).click();
    await page.waitForURL(base + materialPath);
  }
  async function denied(context, url, expected, label) {
    const response = await context.request.get(base + url);
    assert.equal(response.status(), expected, label);
    report.denied.push({ label, status: response.status() });
  }
  async function download(page, expected) {
    const event = page.waitForEvent('download');
    await page.getByRole('link', { name: 'Unduh lampiran', exact: true }).click();
    const result = await event;
    assert.equal(await result.failure(), null);
    assert.deepEqual(fs.readFileSync(await result.path()), expected);
    report.downloads.push({ filename: result.suggestedFilename(), bytes: expected.length, matched: true });
  }
  let teacher;
  try {
    teacher = await account('demo.guru');
    const student = await account('demo.siswa.a');
    const otherStudent = await account('demo.siswa.b');
    const otherTeacher = await account('demo.guru.b');
    const page = teacher.page;
    if (process.argv.includes('--inspect-existing')) {
      const previous = JSON.parse(fs.readFileSync(path.join(output, 'results.json'), 'utf8'));
      const materialPath = previous.materialPath;
      await page.goto(base + '/materi/baru/');
      await layouts(page, 'create-form');
      await page.goto(base + materialPath);
      await layouts(page, 'teacher-final-detail');
      await student.page.goto(base + materialPath);
      await layouts(student.page, 'student-detail');
      await download(student.page, Buffer.from('Bahan belajar sintetis versi koreksi.\n', 'utf8'));
      const latestDownload = await student.page.getByRole('link', { name: 'Unduh lampiran', exact: true }).getAttribute('href');
      const title = await student.page.locator('h1').innerText();
      await student.page.goto(base + '/materi/?q=' + encodeURIComponent(title));
      await layouts(student.page, 'student-list');
      await page.goto(base + materialPath + 'riwayat/');
      await layouts(page, 'history');
      await page.locator('details.revision summary').filter({ hasText: /^Revisi 2 ·/ }).click();
      const oldDownload = await page.getByRole('link', { name: 'Unduh lampiran revisi 2', exact: true }).getAttribute('href');
      const oldResponse = await teacher.context.request.get(base + oldDownload);
      assert.equal(oldResponse.status(), 200);
      assert.deepEqual(await oldResponse.body(), Buffer.from('Bahan belajar sintetis. Bukan data sekolah nyata.\n', 'utf8'));
      await denied(student.context, oldDownload, 404, 'Old revision remains closed after container recreation');
      await denied(otherStudent.context, materialPath, 404, 'Other class remains denied');
      await denied(otherStudent.context, latestDownload, 404, 'Other class attachment remains denied');
      await denied(otherTeacher.context, materialPath + 'ubah/', 404, 'Other teacher remains denied');
      assert.equal(report.pageErrors.length, 0);
      assert.equal(report.failedResources.length, 0);
      report.materialPath = materialPath;
      report.persistedFileAndHistory = true;
      fs.writeFileSync(path.join(output, 'inspection-results.json'), JSON.stringify(report, null, 2));
      console.log(JSON.stringify(report, null, 2));
      return;
    }
    await page.getByRole('link', { name: 'Buka Materi' }).click();
    await page.waitForURL('**/materi/');
    await layouts(page, 'teacher-list');
    await page.getByRole('link', { name: 'Tambah materi' }).click();
    await layouts(page, 'create-form');
    await choose(page, 'class_group', 'DEMO Kelas A');
    await choose(page, 'subject', 'DEMO-MAPEL');
    await choose(page, 'semester', 'Semester contoh');
    const title = `DEMO Materi Browser ${Date.now().toString(36)}`;
    const first = Buffer.from('Bahan belajar sintetis. Bukan data sekolah nyata.\n', 'utf8');
    const second = Buffer.from('Bahan belajar sintetis versi koreksi.\n', 'utf8');
    await page.locator('[name="title"]').fill(title);
    await page.locator('[name="summary"]').fill('Tujuan belajar sintetis.\nBaca lampiran dan gunakan sebagai referensi contoh.');
    await page.locator('[name="week_number"]').fill('2');
    await page.locator('[name="title"]').focus();
    await page.keyboard.press('Tab');
    assert.equal(await page.locator(':focus').getAttribute('name'), 'summary');
    assert.equal(await page.locator(':focus').evaluate((element) => getComputedStyle(element).outlineStyle), 'solid');
    report.keyboardFormFocus = true;
    await page.locator('[name="attachment"]').setInputFiles({ name: 'palsu.pdf', mimeType: 'application/pdf', buffer: Buffer.from('<html>not PDF</html>') });
    await page.getByRole('button', { name: 'Simpan draf' }).click();
    await page.getByRole('alert').waitFor();
    assert.equal(await page.locator('[name="title"]').inputValue(), title);
    assert(await page.getByText('PDF tidak dapat diperiksa.', { exact: false }).count());
    await layouts(page, 'upload-error');
    await page.locator('[name="attachment"]').setInputFiles({ name: 'materi-sintetis.txt', mimeType: 'text/plain', buffer: first });
    await page.getByRole('button', { name: 'Simpan draf' }).click();
    await page.waitForURL(/\/materi\/\d+\/$/);
    const materialPath = new URL(page.url()).pathname;
    const draftDownload = await page.getByRole('link', { name: 'Unduh lampiran', exact: true }).getAttribute('href');
    await layouts(page, 'draft-detail');
    await denied(student.context, materialPath, 404, 'Student cannot read draft');
    await denied(student.context, draftDownload, 404, 'Student cannot download draft');
    await denied(otherTeacher.context, materialPath + 'ubah/', 404, 'Other teacher cannot edit');
    await denied(otherTeacher.context, materialPath + 'status/publish/', 404, 'Other teacher cannot publish');
    await page.goto(base + materialPath + 'status/publish/');
    await layouts(page, 'publish-confirm');
    await status(page, materialPath, 'publish', 'Terbitkan materi', 'Publikasi materi sintetis untuk uji siswa');
    const oldPublishedDownload = await page.getByRole('link', { name: 'Unduh lampiran', exact: true }).getAttribute('href');
    await student.page.goto(base + '/materi/');
    await student.page.locator('[name="q"]').fill(title);
    await student.page.locator('[name="week_number"]').fill('2');
    await student.page.getByRole('button', { name: 'Terapkan filter' }).click();
    await student.page.getByRole('link', { name: title, exact: true }).waitFor();
    await layouts(student.page, 'student-list');
    await student.page.getByRole('link', { name: title, exact: true }).click();
    await layouts(student.page, 'student-detail');
    await download(student.page, first);
    await denied(otherStudent.context, materialPath, 404, 'Other class cannot read published material');
    await denied(otherStudent.context, oldPublishedDownload, 404, 'Other class cannot download published attachment');
    await denied(otherTeacher.context, oldPublishedDownload, 404, 'Other assignment cannot download attachment');
    await status(page, materialPath, 'archive', 'Arsipkan materi', 'Arsip sintetis sebelum koreksi');
    await denied(student.context, materialPath, 404, 'Archived material is closed to students');
    await denied(student.context, oldPublishedDownload, 404, 'Archived attachment is closed to students');
    await student.page.goto(base + '/materi/?q=' + encodeURIComponent(title));
    await student.page.getByText('Tidak ada materi yang sesuai').waitFor();
    await layouts(student.page, 'empty-filter', [360, 1440]);
    await status(page, materialPath, 'draft', 'Kembalikan ke draf', 'Buka draf untuk pembaruan sintetis');
    await page.getByRole('link', { name: 'Ubah draf' }).click();
    assert(await page.locator('[name="class_group"]').isDisabled());
    await page.locator('[name="summary"]').fill('Ringkasan sintetis yang diperbarui. Versi lampiran lama tetap ada pada riwayat guru.');
    await page.locator('[name="week_number"]').fill('3');
    await page.locator('[name="reason"]').fill('Koreksi ringkasan dan penggantian lampiran sintetis');
    await page.locator('[name="attachment"]').setInputFiles({ name: 'materi-revisi.txt', mimeType: 'text/plain', buffer: second });
    await page.getByRole('button', { name: 'Simpan draf' }).click();
    await page.waitForURL(base + materialPath);
    await status(page, materialPath, 'publish', 'Terbitkan materi', 'Terbit ulang versi koreksi sintetis');
    await student.page.goto(base + materialPath);
    await download(student.page, second);
    await denied(student.context, oldPublishedDownload, 404, 'Superseded attachment cannot be fetched by student');
    const oldTeacherDownload = await teacher.context.request.get(base + oldPublishedDownload);
    assert.equal(oldTeacherDownload.status(), 200);
    assert.deepEqual(await oldTeacherDownload.body(), first);
    await page.getByRole('link', { name: 'Lihat riwayat perubahan' }).click();
    await layouts(page, 'history');
    assert.equal(await page.locator('details.revision').count(), 6);
    await page.locator('details.revision summary').first().focus();
    await page.keyboard.press('Enter');
    assert.equal(await page.locator('details.revision').first().getAttribute('open'), null);
    await page.keyboard.press('Enter');
    report.keyboardHistory = true;
    assert.equal(await page.locator('button').first().evaluate((element) => getComputedStyle(element).transitionDuration), '0s, 0s');
    await page.evaluate(() => { document.documentElement.style.zoom = '2'; });
    const zoom = await page.evaluate(() => ({ width: innerWidth, document: document.documentElement.scrollWidth }));
    assert(zoom.document <= zoom.width + 1);
    await page.screenshot({ path: path.join(output, 'history-css-zoom-200.png'), fullPage: true });
    report.cssZoom200 = zoom;
    await page.evaluate(() => { document.documentElement.style.zoom = ''; });
    await otherStudent.page.goto(base + materialPath);
    await layouts(otherStudent.page, 'denied', [360, 1440]);
    assert.equal(report.pageErrors.length, 0);
    assert.equal(report.failedResources.length, 0);
    report.materialPath = materialPath;
    report.historyRevisions = 6;
    report.uploadFailureRetainsInputs = true;
    report.oldTeacherFilePreserved = true;
    fs.writeFileSync(path.join(output, 'results.json'), JSON.stringify(report, null, 2));
    console.log(JSON.stringify(report, null, 2));
  } catch (error) {
    for (const [index, page] of pages.entries()) await page.screenshot({ path: path.join(output, `failure-${index}.png`), fullPage: true }).catch(() => {});
    throw error;
  } finally {
    await browser.close();
  }
}
run().catch((error) => { console.error(error); process.exitCode = 1; });
