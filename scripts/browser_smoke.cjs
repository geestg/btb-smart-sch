// Local browser acceptance test. Uses synthetic credentials only; no browser profile is reused.
const assert = require('node:assert/strict');
const fs = require('node:fs');
const path = require('node:path');
const { chromium } = require(process.env.PLAYWRIGHT_MODULE_PATH || 'playwright');

async function run() {
  const root = path.resolve(__dirname, '..');
  const output = path.join(root, 'tmp', 'acceptance');
  fs.mkdirSync(output, { recursive: true });
  const password = process.env.DEMO_PASSWORD || fs.readFileSync(path.join(root, '.env.demo'), 'utf8').trim().replace(/^DEMO_PASSWORD=/, '');
  assert(password.length >= 12, 'Supply the local synthetic password, never a production credential.');
  const browser = await chromium.launch({ headless: true, executablePath: process.env.BROWSER_EXECUTABLE || undefined });
  const context = await browser.newContext({ viewport: { width: 1440, height: 1000 }, reducedMotion: 'reduce' });
  const page = await context.newPage();
  const problems = [];
  const failedResources = [];
  page.on('pageerror', (error) => problems.push(error.message));
  page.on('requestfailed', (request) => failedResources.push(request.url()));
  const base = process.env.BTB_TEST_URL || 'http://127.0.0.1:8000';
  const report = { browser: browser.version(), viewports: [], keyboard: false, workflow: false };
  const visualOnly = process.argv.includes('--visual-only');

  async function noOverflow(label) {
    const sizes = await page.evaluate(() => ({ width: innerWidth, document: document.documentElement.scrollWidth }));
    assert(sizes.document <= sizes.width + 1, `${label}: horizontal page overflow ${JSON.stringify(sizes)}`);
    report.viewports.push({ label, ...sizes });
  }
  async function login(username) {
    await page.goto(base + '/masuk/');
    await page.getByLabel('Nama pengguna', { exact: true }).fill(username);
    await page.getByLabel('Kata sandi', { exact: true }).fill(password);
    await page.getByRole('button', { name: 'Masuk ke portal' }).focus();
    await page.keyboard.press('Enter');
    await page.waitForURL('**/portal/');
  }
  async function logout() {
    await page.getByRole('button', { name: 'Keluar', exact: true }).click();
    await page.waitForURL('**/masuk/');
  }
  async function add(model, fields) {
    await page.goto(`${base}/kelola/${model}/add/`);
    for (const [name, value] of Object.entries(fields)) {
      const control = page.locator(`[name="${name}"]`);
      const tag = await control.evaluate((element) => element.tagName);
      if (tag === 'SELECT') await control.selectOption(value);
      else if (await control.getAttribute('type') === 'checkbox') await control.setChecked(value);
      else await control.fill(value);
    }
    await page.locator('[name="change_reason"]').fill('Pengujian penerimaan browser dengan data sintetis');
    await page.locator('[name="_save"]').click();
    await page.waitForURL((url) => !url.pathname.endsWith('/add/'));
    assert.equal(await page.locator('.errornote, .errorlist').count(), 0, `Invalid admin form: ${model}`);
  }
  async function contrastSamples(selectors) {
    const samples = await page.evaluate((selectors) => selectors.map((selector) => {
      const element = document.querySelector(selector);
      let parent = element;
      let background;
      while (parent) {
        background = getComputedStyle(parent).backgroundColor;
        if (background !== 'rgba(0, 0, 0, 0)' && background !== 'transparent') break;
        parent = parent.parentElement;
      }
      return { selector, color: getComputedStyle(element).color, background };
    }), selectors);
    function luminance(rgb) {
      const channels = rgb.match(/[\d.]+/g).slice(0, 3).map(Number).map((value) => {
        value /= 255;
        return value <= 0.04045 ? value / 12.92 : ((value + .055) / 1.055) ** 2.4;
      });
      return channels[0] * .2126 + channels[1] * .7152 + channels[2] * .0722;
    }
    for (const sample of samples) {
      const values = [luminance(sample.color), luminance(sample.background)].sort((a, b) => b - a);
      sample.ratio = (values[0] + .05) / (values[1] + .05);
      assert(sample.ratio >= 4.5, `Text contrast: ${JSON.stringify(sample)}`);
    }
    return samples;
  }
  try {
    await page.goto(base + '/masuk/');
    await page.screenshot({ path: path.join(output, 'login-1440.png'), fullPage: true });
    report.contrast = await contrastSamples(['.login-card h2', '.login-card .muted', '.form-field label', '.button-primary']);
    await noOverflow('login 1440');
    await page.getByLabel('Nama pengguna', { exact: true }).focus();
    await page.keyboard.press('Shift+Tab');
    await page.keyboard.press('Shift+Tab');
    assert.equal(await page.locator(':focus').getAttribute('class'), 'skip-link');
    const focusStyle = await page.locator(':focus').evaluate((element) => ({ width: getComputedStyle(element).outlineWidth, style: getComputedStyle(element).outlineStyle }));
    assert.notEqual(focusStyle.style, 'none');
    assert.notEqual(focusStyle.width, '0px');
    await page.keyboard.press('Enter');
    await page.keyboard.press('Tab');
    assert.equal(await page.locator(':focus').getAttribute('name'), 'username');
    report.keyboard = true;
    for (const width of [360, 768]) {
      await page.setViewportSize({ width, height: 1000 });
      await noOverflow(`login ${width}`);
      await page.screenshot({ path: path.join(output, `login-${width}.png`), fullPage: true });
    }

    await page.setViewportSize({ width: 1440, height: 1000 });
    if (!visualOnly) {
    await login('demo.operator');
    await page.getByRole('link', { name: 'Kelola akun dan data' }).click();
    await page.waitForURL('**/kelola/');
    const token = Date.now().toString(36);
    const newUsername = `demo.browser.${token}`;
    const yearName = `DEMO Browser ${token} — sintetis`;
    await page.goto(base + '/kelola/accounts/user/add/');
    const studentRole = await page.locator('[name="groups"] option').evaluateAll((options) => options.find((option) => option.textContent === 'Siswa').value);
    await add('accounts/user', { username: newUsername, first_name: 'Siswa Uji Browser Sintetis', password1: password, password2: password, groups: studentRole });
    await add('academics/academicyear', { name: yearName, starts_on: '2028-07-01', ends_on: '2029-06-30' });
    await page.goto(base + '/kelola/academics/classgroup/add/');
    const yearId = await page.locator('[name="academic_year"] option').evaluateAll((options, label) => options.find((option) => option.textContent === label).value, yearName);
    await add('academics/classgroup', { name: 'DEMO Browser A', academic_year: yearId });
    await add('academics/semester', { name: 'Semester uji browser', academic_year: yearId, starts_on: '2028-07-01', ends_on: '2028-12-31' });
    await add('academics/subject', { code: `DEMO-${token}`, name: 'Mapel Uji Browser Sintetis' });
    await page.goto(base + '/kelola/academics/studentprofile/add/');
    const userId = await page.locator('[name="user"] option').evaluateAll((options, username) => options.find((option) => option.textContent === username).value, newUsername);
    await add('academics/studentprofile', { user: userId });
    await page.goto(base + '/kelola/academics/enrollment/add/');
    const studentId = await page.locator('[name="student"] option').evaluateAll((options) => options.find((option) => option.textContent === 'Siswa Uji Browser Sintetis').value);
    const classId = await page.locator('[name="class_group"] option').evaluateAll((options, label) => options.find((option) => option.textContent.includes(label)).value, yearName);
    await add('academics/enrollment', { student: studentId, class_group: classId, is_active: true });
    await page.goto(base + '/kelola/academics/teachingassignment/add/');
    const teacherId = await page.locator('[name="teacher"] option').evaluateAll((options) => options.find((option) => option.textContent === 'demo.guru').value);
    const semesterId = await page.locator('[name="semester"] option').evaluateAll((options, label) => options.find((option) => option.textContent.includes(label)).value, yearName);
    const subjectId = await page.locator('[name="subject"] option').evaluateAll((options, code) => options.find((option) => option.textContent.includes(code)).value, `DEMO-${token}`);
    await add('academics/teachingassignment', { teacher: teacherId, semester: semesterId, subject: subjectId, class_group: classId, is_active: true });
    await page.screenshot({ path: path.join(output, 'admin-1440.png'), fullPage: true });
    for (const width of [360, 768, 1440]) {
      await page.setViewportSize({ width, height: 1000 });
      await noOverflow(`admin ${width}`);
    }
    await page.getByRole('link', { name: 'Kembali ke portal', exact: true }).click();
    await logout();
    await login(newUsername);
    assert.equal(await page.locator('.service-card').count(), 5);
    assert.equal(await page.getByText('Lingkungan uji sintetis', { exact: true }).count(), 1);
    assert.equal((await page.goto(base + '/kelola/')).status(), 403);
    await page.goto(base + '/portal/');
    await logout();
    report.createdSyntheticUsername = newUsername;
    report.createdAcademicYear = yearName;
    report.workflow = true;
    }
    await login('demo.semua');
    report.contrast.push(...await contrastSamples(['.badge', '.service-category', '.service-foot', '.welcome .eyebrow']));
    assert.equal(await page.locator('.service-card').count(), 7);
    for (const width of [360, 768, 1440]) {
      await page.setViewportSize({ width, height: 1000 });
      await noOverflow(`portal ${width}`);
      await page.screenshot({ path: path.join(output, `portal-${width}.png`), fullPage: true });
    }
    await page.evaluate(() => { document.documentElement.style.zoom = '2'; });
    await noOverflow('portal CSS zoom 200%');
    await page.screenshot({ path: path.join(output, 'portal-zoom-200.png'), fullPage: true });
    await page.evaluate(() => { document.documentElement.style.zoom = ''; });
    report.reducedMotion = await page.evaluate(() => ({
      active: matchMedia('(prefers-reduced-motion: reduce)').matches,
      controlTransition: getComputedStyle(document.querySelector('button')).transitionDuration,
      repeatedAnimations: [...document.querySelectorAll('*')].filter((element) => {
        const style = getComputedStyle(element);
        return style.animationName !== 'none' && style.animationIterationCount.includes('infinite');
      }).length,
    }));
    assert(report.reducedMotion.active);
    assert(report.reducedMotion.controlTransition.split(',').every((value) => Number.parseFloat(value) === 0));
    assert.equal(report.reducedMotion.repeatedAnimations, 0);
    assert.equal(problems.length, 0, `Page errors: ${problems}`);
    assert.equal(failedResources.length, 0, `Failed resources: ${failedResources}`);
    report.pageErrors = problems;
    report.failedResources = failedResources;
    fs.writeFileSync(path.join(output, visualOnly ? 'visual-results.json' : 'browser-results.json'), JSON.stringify(report, null, 2));
    console.log(JSON.stringify(report, null, 2));
  } catch (error) {
    await page.screenshot({ path: path.join(output, 'browser-failure.png'), fullPage: true }).catch(() => {});
    throw error;
  } finally {
    await browser.close();
  }
}
run().catch((error) => { console.error(error); process.exitCode = 1; });
