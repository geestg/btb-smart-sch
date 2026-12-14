// Local synthetic BK workflow. Password stays in the ignored local file/environment.
const fs = require('node:fs');
const path = require('node:path');
const crypto = require('node:crypto');
const assert = require('node:assert/strict');
const { chromium } = require(process.env.PLAYWRIGHT_MODULE_PATH || 'playwright');
async function run() {
  const root = path.resolve(__dirname, '..'), dir = path.join(root, 'tmp/acceptance/bk');
  fs.mkdirSync(dir, { recursive: true });
  const password = process.env.DEMO_PASSWORD || fs.readFileSync(path.join(root, '.env.demo'), 'utf8').trim().replace(/^DEMO_PASSWORD=/, '');
  const base = process.env.BTB_TEST_URL || 'http://127.0.0.1:8000';
  const browser = await chromium.launch({ headless: true, executablePath: process.env.BROWSER_EXECUTABLE });
  const report = { browser: browser.version(), layouts: [], denied: [], pageErrors: [], failedResources: [] }, actors = [];
  const marker = 'DEMO BK ' + Date.now().toString(36), internal = 'INTERNAL SINTETIS ' + marker, privateText = 'KONSELING PRIVAT SINTETIS ' + marker;
  async function account(username) {
    const context = await browser.newContext({ viewport: { width:1440, height:1000 }, reducedMotion:'reduce', acceptDownloads:true });
    const page = await context.newPage(), actor = { context, page }; actors.push(actor);
    page.on('pageerror', e => report.pageErrors.push(e.message));
    page.on('requestfailed', r => { if (r.failure()?.errorText !== 'net::ERR_ABORTED') report.failedResources.push(r.url()); });
    await page.goto(base+'/masuk/'); await page.getByLabel('Nama pengguna', {exact:true}).fill(username); await page.getByLabel('Kata sandi', {exact:true}).fill(password);
    await page.getByRole('button',{name:'Masuk ke portal'}).focus(); await page.keyboard.press('Enter'); await page.waitForURL('**/portal/');
    return actor;
  }
  async function layout(page, name) {
    for(const width of [360,768,1440]) {
      await page.setViewportSize({width,height:1000});
      const documentWidth = await page.evaluate(()=>document.documentElement.scrollWidth);
      assert(documentWidth<=width+1,`${name} overflow ${documentWidth}/${width}`);
      await page.screenshot({path:path.join(dir,`${name}-${width}.png`),fullPage:true}); report.layouts.push({name,width,documentWidth});
    }
    await page.evaluate(()=>document.documentElement.style.zoom='2');
    assert(await page.evaluate(()=>document.documentElement.scrollWidth<=innerWidth+1), name+' zoom200');
    await page.evaluate(()=>document.documentElement.style.zoom='');
    assert(await page.evaluate(()=>getComputedStyle(document.documentElement).getPropertyValue('--motion').trim()==='0ms'));
  }
  async function denied(actor, route, status=404, method='get') {
    const csrf=(await actor.context.cookies()).find(c=>c.name==='csrftoken')?.value;
    const r=await actor.context.request[method](base+route,{headers:{'X-CSRFToken':csrf||'',Referer:base+'/bk/'},form:method==='post'?{reason:'Uji larangan sintetis'}:undefined,maxRedirects:0});
    assert.equal(r.status(),status,route); report.denied.push({route,method,status});
  }
  async function action(page, casePath, kind, fields={}) {
    await page.goto(base+casePath+'tindakan/'+kind+'/');
    for(const [name,value] of Object.entries(fields)) {
      const field=page.locator(`[name="${name}"]`);
      if(await field.evaluate(e=>e.tagName)==='SELECT') await field.selectOption(value); else await field.fill(value);
    }
    await page.getByLabel('Alasan tindakan').fill('Uji sintetis '+kind);
    await page.locator('main button[type=submit]').click(); await page.waitForURL(base+casePath);
  }
  try {
    if (process.argv.includes('--inspect-existing')) {
      const saved=JSON.parse(fs.readFileSync(path.join(dir,'browser-results.json'),'utf8'));
      const bk=await account('demo.bk'), student=await account('demo.siswa.a'), other=await account('demo.siswa.b'), admin=await account('demo.admin'), approver=await account('demo.bk');
      for(const [name,route] of [['home','/bk/'],['case',saved.casePath],['audit',saved.casePath+'audit/'],['private',saved.privatePath],['form','/bk/laporan/baru/'],['students','/bk/siswa/'],['staff-book',saved.studentBookPath],['report-list','/bk/laporan/'],['correction',saved.casePath+'koreksi/'],['support',saved.casePath+'tindakan/support/'],['proposal',saved.casePath+'tindakan/propose/'],['void-confirm',saved.casePath+'tindakan/void/']]) {
        assert.equal((await bk.page.goto(base+route)).status(),200); await layout(bk.page,'persisted-'+name);
      }
      assert.equal((await student.page.goto(base+saved.publicationPath)).status(),200); await layout(student.page,'persisted-publication');
      await student.page.goto(base+'/bk/buku-saya/'); await layout(student.page,'persisted-book-list');
      await approver.page.goto(base+saved.casePath+'tindakan/decide/'); await layout(approver.page,'persisted-decision-form');
      await approver.page.goto(base+saved.casePath+'tindakan/withdraw/'); await layout(approver.page,'persisted-withdraw-confirm');
      await bk.page.goto(base+'/bk/laporan/baru/');
      assert(await bk.page.locator('main form input:not([type=hidden]), main form select, main form textarea').evaluateAll(fields=>fields.every(e=>e.labels.length>0)));
      await bk.page.getByLabel('Siswa').focus(); await bk.page.keyboard.press('ArrowDown'); await bk.page.keyboard.press('Tab');
      assert(await bk.page.getByLabel('Judul laporan').evaluate(e=>e===document.activeElement));
      report.nativeSelectKeyboard=true;
      const bytes=await (await bk.context.request.get(base+saved.evidencePath)).body();
      assert.equal(crypto.createHash('sha256').update(bytes).digest('hex'),saved.evidenceSha);
      await denied(other,saved.publicationPath); await denied(student,saved.oldPublication); await denied(admin,saved.privatePath);
      assert.deepEqual(report.pageErrors,[]); assert.deepEqual(report.failedResources,[]);
      fs.writeFileSync(path.join(dir,'inspection-results.json'),JSON.stringify({...report,persisted:true,casePath:saved.casePath,publicationPath:saved.publicationPath},null,2));
      console.log(JSON.stringify({persisted:true,screenshots:report.layouts.length,privateFileHashMatched:true,errors:report.pageErrors}));
      return;
    }
    const teacher=await account('demo.guru'), bk=await account('demo.bk'), approver=await account('demo.bk'), student=await account('demo.siswa.a'), other=await account('demo.siswa.b'), admin=await account('demo.admin'), otherTeacher=await account('demo.guru.b');
    await layout(bk.page,'bk-portal');
    await bk.page.goto(base+'/bk/'); await layout(bk.page,'bk-home');
    await student.page.goto(base+'/bk/buku-saya/'); await layout(student.page,'bk-book-before');
    await student.page.goto(base+'/bk/tata-tertib/?q=handphone');
    assert((await student.page.locator('main').innerText()).toLowerCase().includes('handphone'));
    await layout(student.page,'bk-rules-search');
    await student.page.goto(base+'/bk/tata-tertib/'); assert.equal(await student.page.locator('.topic-index > li').count(),25);
    await layout(student.page,'bk-rules');
    await student.page.goto(base+'/bk/katalog/?group=A'); assert.equal(await student.page.locator('tbody tr').count(),6); await layout(student.page,'bk-catalog-A');
    await teacher.page.goto(base+'/bk/laporan/baru/'); await layout(teacher.page,'bk-report-form');
    await teacher.page.getByLabel('Siswa', {exact:false}).selectOption({label:'Siswa Sintetis A'});
    await teacher.page.getByLabel('Judul laporan').fill(marker);
    await teacher.page.getByLabel('Tanggal kejadian').fill(new Intl.DateTimeFormat('en-CA',{timeZone:'Asia/Jakarta',year:'numeric',month:'2-digit',day:'2-digit'}).format(new Date()));
    await teacher.page.getByLabel('Lokasi').fill('Lokasi demo sintetis');
    await teacher.page.getByLabel('Uraian faktual internal').fill(internal);
    await teacher.page.getByLabel('Klasifikasi utama kejadian').selectOption(await teacher.page.locator('[name=rule] option').filter({hasText:'C-30 ·'}).getAttribute('value'));
    await teacher.page.getByLabel('Alasan tindakan').fill('Laporan pengujian sintetis');
    await teacher.page.getByLabel('Bukti internal (opsional)',{exact:true}).setInputFiles({name:'gagal.html',mimeType:'text/html',buffer:Buffer.from('Bukan tipe diizinkan')});
    await teacher.page.getByRole('button',{name:'Simpan draf',exact:true}).click();
    assert((await teacher.page.locator('[role=alert]').innerText()).includes('belum tersimpan')); await layout(teacher.page,'bk-upload-error');
    await teacher.page.getByLabel('Bukti internal (opsional)',{exact:true}).setInputFiles({name:'bukti-sintetis.txt',mimeType:'text/plain',buffer:Buffer.from(internal)});
    await teacher.page.getByRole('button',{name:'Simpan draf',exact:true}).click(); await teacher.page.waitForURL(/\/bk\/laporan\/\d+\/$/);
    const casePath=new URL(teacher.page.url()).pathname; report.casePath=casePath;
    await action(teacher.page,casePath,'submit');
    await bk.page.goto(base+casePath); await layout(bk.page,'bk-pending');
    await action(bk.page,casePath,'verify'); await layout(bk.page,'bk-verified');
    const evidencePath=await bk.page.getByRole('link',{name:'Unduh bukti internal'}).getAttribute('href'); report.evidencePath=evidencePath;
    const download=await bk.context.request.get(base+evidencePath); assert.equal(download.status(),200); assert.equal((await download.body()).toString(),internal); report.download=true; report.evidenceSha=crypto.createHash('sha256').update(await download.body()).digest('hex');
    await student.page.goto(base+'/bk/buku-saya/'); assert(!(await student.page.locator('main').innerText()).includes(marker));
    await action(bk.page,casePath,'support',{text:'Pembinaan internal sintetis; bukan kebijakan sekolah.'});
    await bk.page.goto(base+'/bk/siswa/'); await bk.page.getByRole('link',{name:'Siswa Sintetis A',exact:true}).click(); const bookPath=new URL(bk.page.url()).pathname; report.studentBookPath=bookPath;
    await layout(bk.page,'bk-staff-book');
    await bk.page.getByRole('link',{name:'Konseling privat sesuai mandat'}).click(); const privatePath=new URL(bk.page.url()).pathname; report.privatePath=privatePath;
    await bk.page.getByLabel('Catatan konseling privat',{exact:true}).fill(privateText); await bk.page.getByLabel('Alasan pencatatan / koreksi').fill('Uji privat sintetis'); await bk.page.getByRole('button',{name:'Simpan catatan privat'}).click(); await bk.page.waitForURL(base+privatePath); await layout(bk.page,'bk-private');
    await action(approver.page,casePath,'decide',{kind:'guidance',text:'Pembinaan sintetis diputuskan manual.',source_reference:'Buku tata tertib 2026, hlm.16; uji sintetis, bukan keputusan sekolah.'});
    await action(bk.page,casePath,'propose',{summary:'Ringkasan disetujui '+marker,follow_up:'Pendampingan sintetis untuk siswa.',decision_summary:'Pembinaan sintetis; bukan keputusan sekolah.'});
    await approver.page.goto(base+casePath+'tindakan/approve/'); await layout(approver.page,'bk-publication-approval');
    await approver.page.getByLabel('Alasan tindakan').fill('Persetujuan ringkasan sintetis'); await approver.page.locator('main button[type=submit]').click(); await approver.page.waitForURL(base+casePath);
    await student.page.goto(base+'/bk/buku-saya/'); await student.page.getByRole('link',{name:'Baca ringkasan disetujui →'}).first().click(); const oldPublication=new URL(student.page.url()).pathname;
    report.oldPublication=oldPublication;
    await layout(student.page,'bk-public-summary');
    const studentText=await student.page.locator('main').innerText(); assert(studentText.includes(marker)); assert(!studentText.includes(internal)); assert(!studentText.includes(privateText));
    for(const actor of [student,other,admin,otherTeacher]) {
      await denied(actor,casePath); await denied(actor,evidencePath); await denied(actor,casePath+'tindakan/verify/',404,'post'); await denied(actor,privatePath);
    }
    await denied(other,oldPublication); await denied(admin,privatePath); await denied(otherTeacher,casePath+'tindakan/approve/',404,'post');
    await action(approver.page,casePath,'withdraw'); await denied(student,oldPublication);
    await bk.page.goto(base+casePath+'koreksi/'); await bk.page.getByLabel('Judul laporan').fill(marker+' dikoreksi'); await bk.page.getByLabel('Alasan tindakan').fill('Koreksi sintetis mempertahankan riwayat'); await bk.page.getByRole('button',{name:'Simpan koreksi',exact:true}).click(); await bk.page.waitForURL(base+casePath); await denied(student,oldPublication);
    await action(bk.page,casePath,'propose',{summary:'Ringkasan terbaru '+marker,follow_up:'Tindak lanjut sintetis terbaru.'}); await action(approver.page,casePath,'approve');
    await denied(student,oldPublication);
    await student.page.goto(base+'/bk/buku-saya/'); await student.page.getByRole('link',{name:'Baca ringkasan disetujui →'}).first().click(); report.publicationPath=new URL(student.page.url()).pathname; await layout(student.page,'bk-public-corrected');
    await bk.page.goto(base+casePath+'audit/'); await layout(bk.page,'bk-audit'); assert((await bk.page.locator('main').innerText()).includes('Koreksi sintetis'));
    await bk.page.goto(base+'/bk/laporan/'); await layout(bk.page,'bk-report-list');
    await student.page.goto(base+'/bk/katalog/'); await student.page.getByRole('button',{name:'Tampilkan katalog'}).focus();
    report.focus=await student.page.locator(':focus').evaluate(e=>({style:getComputedStyle(e).outlineStyle,width:getComputedStyle(e).outlineWidth})); assert.notEqual(report.focus.style,'none');
    await student.page.keyboard.press('Shift+Tab'); assert(await student.page.locator('[name=group]').evaluate(e=>e===document.activeElement));
    report.reducedMotion=true; report.cssZoom200=true;
    const rgb=h=>h.match(/\w\w/g).map(v=>{let x=parseInt(v,16)/255; return x<=.04045?x/12.92:((x+.055)/1.055)**2.4;});
    const lum=h=>rgb(h).reduce((s,v,i)=>s+v*[.2126,.7152,.0722][i],0);
    report.contrast=[['111827','FFFFFF'],['475569','FFFFFF'],['475569','E0F2FE'],['FFFFFF','0369A1'],['0369A1','E0F2FE']].map(([fg,bg])=>({fg,bg,ratio:(Math.max(lum(fg),lum(bg))+.05)/(Math.min(lum(fg),lum(bg))+.05)}));
    assert(report.contrast.every(c=>c.ratio>=4.5));
    assert.deepEqual(report.pageErrors,[]); assert.deepEqual(report.failedResources,[]);
    fs.writeFileSync(path.join(dir,'browser-results.json'),JSON.stringify(report,null,2));
    console.log(JSON.stringify({workflow:true,casePath,publicationPath:report.publicationPath,screenshots:report.layouts.length,denied:report.denied.length,contrast:report.contrast,errors:report.pageErrors}));
  } catch(e) {
    for(let i=0;i<actors.length;i++) await actors[i].page.screenshot({path:path.join(dir,`failure-${i}.png`),fullPage:true}).catch(()=>{});
    throw e;
  } finally {await browser.close();}
}
run().catch(e=>{console.error(e);process.exitCode=1;});
