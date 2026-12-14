// Local Perpustakaan acceptance. Credentials stay in the local environment/file.
const assert = require('node:assert/strict');
const fs = require('node:fs');
const path = require('node:path');
const { chromium } = require(process.env.PLAYWRIGHT_MODULE_PATH || 'playwright');

async function run() {
  const root = path.resolve(__dirname, '..');
  const output = path.join(root, 'tmp/acceptance/library');
  fs.mkdirSync(output, { recursive: true });
  const password = process.env.DEMO_PASSWORD || fs.readFileSync(path.join(root, '.env.demo'), 'utf8').trim().replace(/^DEMO_PASSWORD=/, '');
  const base = process.env.BTB_TEST_URL || 'http://127.0.0.1:8000';
  const browser = await chromium.launch({ headless: true, executablePath: process.env.BROWSER_EXECUTABLE || undefined });
  const report = { browser: browser.version(), layouts: [], denied: [], downloads: [], pageErrors: [], failedResources: [] };
  const pages = [];
  const digitalBytes = Buffer.from('Koleksi digital sintetis untuk uji akses berizin.');
  async function account(username) {
    const context = await browser.newContext({ viewport: { width: 1440, height: 1000 }, reducedMotion: 'reduce', acceptDownloads: true });
    const page = await context.newPage(); pages.push(page);
    page.on('pageerror', e => report.pageErrors.push(e.message));
    page.on('requestfailed', r => { if (r.failure()?.errorText !== 'net::ERR_ABORTED') report.failedResources.push(r.url()); });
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
      assert(metrics.document <= metrics.width + 1, `${view} overflow: ${JSON.stringify(metrics)}`);
      await page.screenshot({ path: path.join(output, `${view}-${width}.png`), fullPage: true });
      report.layouts.push({ view, ...metrics });
    }
  }
  async function denied(actor, route, expected, method = 'get') {
    const csrf = (await actor.context.cookies()).find(c => c.name === 'csrftoken')?.value;
    const response = await actor.context.request[method](base + route, { headers: { 'X-CSRFToken': csrf || '', Referer: base + '/portal/' }, form: method === 'post' ? { reason: 'Uji akses sintetis' } : undefined, maxRedirects: 0 });
    assert.equal(response.status(), expected, route); report.denied.push({ route, method, status: expected });
  }
  async function download(page, label, expected) {
    const promise = page.waitForEvent('download');
    await page.getByRole('link', { name: label, exact: true }).click();
    const result = await promise; assert.equal(await result.failure(), null);
    const bytes = fs.readFileSync(await result.path());
    if (expected) assert.deepEqual(bytes, expected);
    report.downloads.push({ filename: result.suggestedFilename(), bytes: bytes.length, matched: !!expected });
    return bytes;
  }
  async function fill(page, data) {
    for (const [name, value] of Object.entries(data)) {
      const control = page.locator(`[name="${name}"]`);
      if (await control.getAttribute('type') === 'checkbox') await control.setChecked(value);
      else if (await control.evaluate(e => e.tagName) === 'SELECT') await control.selectOption(value);
      else await control.fill(String(value));
    }
  }
  async function save(page, button, destination) {
    await page.getByRole('button', { name: button, exact: true }).click();
    await page.waitForURL(destination);
  }
  try {
    const librarian = await account('demo.pustakawan');
    const student = await account('demo.siswa.a');
    const otherStudent = await account('demo.siswa.b');
    const teacher = await account('demo.guru');
    const admin = await account('demo.admin');
    const page = librarian.page;
    if (process.argv.includes('--inspect-existing')) {
      const previous = JSON.parse(fs.readFileSync(path.join(output, 'browser-results.json'), 'utf8'));
      await page.goto(base + '/perpustakaan/?q=DEMO-TIDAK-ADA-PADA-UJI');
      assert(await page.getByRole('heading', { name: 'Belum ada buku pada pilihan ini' }).isVisible());
      await layouts(page, 'catalog-empty');
      await page.goto(base + previous.bookPath); await layouts(page, 'persisted-book');
      assert(await page.getByRole('cell', { name: previous.barcode, exact: true }).isVisible());
      await page.setViewportSize({ width: 360, height: 1000 });
      const table = page.locator('.table-scroll').first();
      await table.focus();
      await page.keyboard.press('ArrowRight');
      await page.waitForFunction(() => document.querySelector('.table-scroll').scrollLeft > 0);
      report.keyboardTableScroll = await table.evaluate(e => e.scrollLeft);
      assert(report.keyboardTableScroll > 0);
      await page.setViewportSize({ width: 1440, height: 1000 });
      await page.goto(base + previous.loanPath);
      assert.equal(await page.locator('.receipt-panel strong').textContent(), previous.loanReceipt);
      assert(await page.getByText(previous.returnReceipt, { exact: true }).isVisible());
      await layouts(page, 'persisted-return');
      await page.goto(base + previous.importPath);
      assert(await page.getByRole('heading', { name: 'Impor sudah diterapkan' }).isVisible());
      await student.page.goto(base + previous.bookPath);
      await download(student.page, 'Unduh koleksi digital', digitalBytes);
      await student.page.goto(base + previous.loanPath);
      assert(await student.page.getByRole('heading', { name: 'Pengembalian terkonfirmasi' }).isVisible());
      await denied(otherStudent, previous.loanPath, 404);
      await denied(admin, previous.loanPath, 403);
      report.persisted = true;
      assert.deepEqual(report.pageErrors, []); assert.deepEqual(report.failedResources, []);
      fs.writeFileSync(path.join(output, 'inspection-results.json'), JSON.stringify(report, null, 2));
      console.log(JSON.stringify(report, null, 2)); return;
    }
    await page.getByRole('link', { name: 'Buka Perpustakaan', exact: false }).click();
    await layouts(page, 'catalog-initial');
    await page.getByRole('link', { name: 'Tambah judul', exact: true }).click();
    const suffix = Date.now().toString(36).toUpperCase();
    const code = `DEMO-LIB-${suffix}`, title = `DEMO Buku Browser ${suffix}`, barcode = `DEMO-EKS-${suffix}`;
    const isbn = `DEMO-ISBN-${suffix}`;
    await fill(page, { catalog_code: code, title, author: 'Penulis Sintetis', isbn, publisher: 'Penerbit Uji Sintetis', publication_year: '2026', category: 'DEMO', description: 'Bukan koleksi nyata sekolah.', reason: 'Membuat judul uji browser' });
    await layouts(page, 'book-form');
    await save(page, 'Simpan judul', /\/perpustakaan\/judul\/\d+\/$/);
    const bookPath = new URL(page.url()).pathname;
    await page.getByRole('link', { name: 'Tambah eksemplar', exact: true }).click();
    await fill(page, { barcode, condition: 'good', shelf: 'DEMO Rak A', reason: 'Mendaftarkan eksemplar sintetis' });
    await save(page, 'Simpan eksemplar', base + bookPath);
    await page.getByRole('link', { name: 'Tambah koleksi digital', exact: true }).click();
    await fill(page, { label: 'DEMO Koleksi Digital Browser', permission: 'pending', reason: 'Berkas sintetis menunggu izin' });
    await page.locator('[name="attachment"]').setInputFiles({ name: 'gagal.html', mimeType: 'text/html', buffer: Buffer.from('<html>bad</html>') });
    await page.getByRole('button', { name: 'Simpan koleksi digital', exact: true }).click();
    assert(await page.getByText('Tipe lampiran tidak diizinkan', { exact: false }).isVisible());
    await layouts(page, 'digital-invalid');
    await page.locator('[name="attachment"]').setInputFiles({ name: 'koleksi-sintetis.txt', mimeType: 'text/plain', buffer: digitalBytes });
    await save(page, 'Simpan koleksi digital', base + bookPath);
    const editDigitalPath = await page.getByRole('link', { name: 'Kelola izin dan berkas', exact: true }).getAttribute('href');
    const digitalId = editDigitalPath.match(/digital\/(\d+)\//)[1];
    const downloadPath = `/perpustakaan/digital/${digitalId}/unduh/`;
    await denied(student, downloadPath, 404);
    await page.goto(base + editDigitalPath);
    await fill(page, { permission: 'granted', rights_holder: 'Penulis Sintetis', permission_basis: 'Izin sintetis untuk pengujian; bukan izin buku sekolah.', allow_student: false, published: true, reason: 'Menerbitkan untuk guru pada uji' });
    await layouts(page, 'digital-permission');
    await save(page, 'Simpan koleksi digital', base + bookPath);
    await denied(student, downloadPath, 404);
    await teacher.page.goto(base + bookPath); await download(teacher.page, 'Unduh koleksi digital', digitalBytes);
    await page.goto(base + editDigitalPath);
    await fill(page, { allow_student: true, reason: 'Izin uji mencakup siswa' });
    await save(page, 'Simpan koleksi digital', base + bookPath);
    await student.page.goto(base + bookPath); await download(student.page, 'Unduh koleksi digital', digitalBytes);
    await layouts(student.page, 'reader-book');
    await page.goto(base + editDigitalPath);
    await fill(page, { permission: 'withdrawn', published: false, reason: 'Uji pencabutan izin' });
    await save(page, 'Simpan koleksi digital', base + bookPath);
    await denied(student, downloadPath, 404);
    await page.goto(base + editDigitalPath);
    await fill(page, { permission: 'granted', published: true, reason: 'Pulihkan izin sintetis untuk peninjauan' });
    await save(page, 'Simpan koleksi digital', base + bookPath);

    await page.goto(base + '/perpustakaan/impor/');
    const template = await download(page, 'Unduh template CSV');
    assert(template.toString('utf8').includes('catalog_code,title,author,isbn'));
    const header = 'catalog_code,title,author,isbn,publisher,publication_year,category,barcode,condition,shelf\r\n';
    const csv = Buffer.from('\ufeff' + header + [1, 2].map(i => `DEMO-IMP-${suffix},DEMO Buku Impor ${suffix},Penulis Impor,${isbn},Penerbit Uji,2026,DEMO,DEMO-IMP-${suffix}-${i},good,DEMO Rak B\r\n`).join(''));
    await page.locator('[name="attachment"]').setInputFiles({ name: 'rusak.csv', mimeType: 'text/csv', buffer: Buffer.from('wrong,headers\na,b') });
    await page.getByRole('button', { name: 'Pratinjau CSV', exact: true }).click();
    assert(await page.getByText('Kolom CSV harus sama persis', { exact: false }).isVisible());
    await page.locator('[name="attachment"]').setInputFiles({ name: 'impor-sintetis.csv', mimeType: 'text/csv', buffer: csv });
    await save(page, 'Pratinjau CSV', /\/perpustakaan\/impor\/[0-9a-f-]+\/$/);
    const importPath = new URL(page.url()).pathname;
    await layouts(page, 'import-preview');
    await fill(page, { reason: 'Impor dua eksemplar sintetis' });
    await save(page, 'Konfirmasi penerapan impor', base + importPath);
    assert(await page.getByText('1 judul baru · 2 eksemplar baru · 0 baris identik dilewati.', { exact: true }).isVisible());
    await layouts(page, 'import-result');
    await page.goto(base + '/perpustakaan/impor/');
    await page.locator('[name="attachment"]').setInputFiles({ name: 'ulang.csv', mimeType: 'text/csv', buffer: csv });
    await save(page, 'Pratinjau CSV', /\/perpustakaan\/impor\/[0-9a-f-]+\/$/);
    const retryImport = page.url();
    await fill(page, { reason: 'Uji impor ulang tanpa duplikasi' });
    await save(page, 'Konfirmasi penerapan impor', retryImport);
    assert(await page.getByText('0 judul baru · 0 eksemplar baru · 2 baris identik dilewati.', { exact: true }).isVisible());
    const duplicate = Buffer.from(header + `DEMO-DUP-${suffix},DEMO Konflik,Penulis,,,,DEMO,${barcode},good,Rak konflik\r\n`);
    await page.goto(base + '/perpustakaan/impor/');
    await page.locator('[name="attachment"]').setInputFiles({ name: 'konflik.csv', mimeType: 'text/csv', buffer: duplicate });
    await save(page, 'Pratinjau CSV', /\/perpustakaan\/impor\/[0-9a-f-]+\/$/);
    assert(await page.getByText('Barcode sudah dipakai', { exact: false }).isVisible());
    assert.equal(await page.getByRole('button', { name: 'Konfirmasi penerapan impor', exact: true }).count(), 0);
    await layouts(page, 'import-conflict');

    await page.goto(base + '/perpustakaan/pinjam/');
    const borrowerId = await page.locator('[name="borrower"] option').evaluateAll(opts => opts.find(o => o.textContent === 'demo.siswa.a')?.value);
    assert(borrowerId);
    await fill(page, { borrower: borrowerId, reason: 'Pinjaman sintetis browser' });
    await page.locator('[name="barcode"]').focus();
    // Keyboard input emulates a scanner sending characters and Enter.
    await page.keyboard.type(barcode); await page.keyboard.press('Enter');
    await page.getByRole('heading', { name: 'Periksa calon pinjaman', exact: true }).waitFor();
    assert(await page.getByRole('heading', { name: 'Periksa calon pinjaman', exact: true }).isVisible());
    await layouts(page, 'checkout-confirmation');
    await save(page, 'Konfirmasi pinjaman', /\/perpustakaan\/pinjaman\/\d+\/$/);
    const loanPath = new URL(page.url()).pathname;
    const loanReceipt = await page.locator('.receipt-panel strong').textContent();
    await layouts(page, 'loan-receipt');
    await student.page.goto(base + loanPath);
    assert(await student.page.getByText(loanReceipt, { exact: true }).isVisible());
    await denied(otherStudent, loanPath, 404);
    await denied(admin, loanPath, 403);
    await page.goto(base + bookPath);
    assert(await page.getByRole('cell', { name: 'Sedang dipinjam', exact: true }).isVisible());
    await page.goto(base + '/perpustakaan/pinjam/');
    await fill(page, { borrower: borrowerId, barcode, reason: 'Uji eksemplar tidak tersedia' });
    await page.getByRole('button', { name: 'Periksa ketersediaan' }).click();
    assert(await page.getByText('Eksemplar tidak tersedia', { exact: false }).isVisible());
    await page.goto(base + loanPath + 'kembali/');
    await fill(page, { condition: 'good', reason: 'Pengembalian sintetis browser' });
    await save(page, 'Konfirmasi pengembalian', base + loanPath);
    const returnReceipt = await page.locator('.attachment-panel strong').textContent();
    await layouts(page, 'return-receipt');
    await page.goto(base + loanPath + 'kembali/');
    await fill(page, { condition: 'damaged', reason: 'Retry tidak mengubah kondisi' });
    await save(page, 'Konfirmasi pengembalian', base + loanPath);
    assert.equal(await page.locator('.attachment-panel strong').textContent(), returnReceipt);
    assert(await page.getByText('Kondisi: Baik', { exact: true }).isVisible());
    await student.page.goto(base + '/perpustakaan/pinjaman/?state=all');
    await layouts(student.page, 'own-history');
    await page.goto(base + bookPath + 'riwayat/'); await layouts(page, 'catalog-audit');
    for (const actor of [student, teacher]) {
      for (const route of ['/perpustakaan/judul/tambah/', '/perpustakaan/pinjam/', '/perpustakaan/impor/', bookPath + 'riwayat/', loanPath + 'kembali/']) {
        await denied(actor, route, 403); await denied(actor, route, route.endsWith('/riwayat/') ? 405 : 403, 'post');
      }
    }
    await denied(librarian, '/kelola/', 403);
    await student.page.goto(base + '/perpustakaan/?q=' + encodeURIComponent(title));
    assert(await student.page.getByRole('link', { name: title, exact: true }).isVisible());
    await layouts(student.page, 'reader-catalog');
    await student.page.evaluate(() => { document.documentElement.style.zoom = '2'; });
    assert(await student.page.evaluate(() => document.documentElement.scrollWidth <= innerWidth + 1));
    await student.page.screenshot({ path: path.join(output, 'catalog-zoom-200.png'), fullPage: true });
    await student.page.evaluate(() => { document.documentElement.style.zoom = ''; });
    await student.page.getByRole('button', { name: 'Cari buku', exact: true }).focus();
    report.focus = await student.page.locator(':focus').evaluate(e => ({ style: getComputedStyle(e).outlineStyle, width: getComputedStyle(e).outlineWidth }));
    assert.notEqual(report.focus.style, 'none');
    report.reducedMotion = await student.page.evaluate(() => matchMedia('(prefers-reduced-motion: reduce)').matches);
    assert(report.reducedMotion);
    assert.deepEqual(report.pageErrors, []); assert.deepEqual(report.failedResources, []);
    Object.assign(report, { workflow: true, bookPath, barcode, importPath, loanPath, loanReceipt, returnReceipt, downloadPath });
    fs.writeFileSync(path.join(output, 'browser-results.json'), JSON.stringify(report, null, 2));
    console.log(JSON.stringify(report, null, 2));
  } catch (error) {
    for (let i = 0; i < pages.length; i++) await pages[i].screenshot({ path: path.join(output, `failure-${i}.png`), fullPage: true }).catch(() => {});
    throw error;
  } finally { await browser.close(); }
}
run().catch(error => { console.error(error); process.exitCode = 1; });
