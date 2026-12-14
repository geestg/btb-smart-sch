// Read-only screenshots for the shared UI. No seed, account edits or submissions.
const fs = require('node:fs');
const path = require('node:path');
const { execFileSync } = require('node:child_process');
const assert = require('node:assert/strict');
const { chromium } = require(process.env.PLAYWRIGHT_MODULE_PATH || 'playwright');
async function run() {
  const root = path.resolve(__dirname, '..');
  const phase = process.argv.includes('--before') ? 'before' : 'after';
  const decorations = process.argv.includes('--decorations');
  const only = process.argv.find(s=>s.startsWith('--only='))?.slice(7);
  const dir = path.join(root, decorations?'tmp/acceptance/visual-cleanup':'tmp/acceptance/visual-bk', phase); fs.mkdirSync(dir, { recursive: true });
  const password = fs.readFileSync(path.join(root, '.env.demo'), 'utf8').trim().replace(/^DEMO_PASSWORD=/, '');
  const previous = JSON.parse(fs.readFileSync(path.join(root, 'tmp/acceptance/library/browser-results.json'), 'utf8'));
  const report = { phase, browser: '', pages: [], states: [], pageErrors: [], failedResources: [] };
  const browser = await chromium.launch({ headless: true, executablePath: process.env.BROWSER_EXECUTABLE });
  report.browser = browser.version();
  const base = 'http://127.0.0.1:8000';
  async function surfaceState(page,name,width,state) {
    const findings=await page.evaluate(()=>{
      const blue=color=>{const v=color.match(/[\d.]+/g)?.map(Number); return v && v.length>=3 && (v.length<4||v[3]>0) && v[2]-v[0]>30 && v[1]-v[0]>20;};
      const issues=[];
      for(const e of document.querySelectorAll('body *')) {
        if(!e.getClientRects().length || e.classList.contains('skip-link')) continue;
        for(const pseudo of [null,'::before','::after']) {
          const s=getComputedStyle(e,pseudo);
          if(pseudo && (s.content==='none'||s.content==='normal')) continue;
          const id=e.tagName.toLowerCase()+(e.id?'#'+e.id:'')+'.'+String(e.className).replace(/\s+/g,'.')+(pseudo||'');
          const focused=!pseudo && e.matches(':focus-visible');
          for(const side of ['Top','Right','Bottom','Left']) if(!focused && parseFloat(s['border'+side+'Width'])>0 && s['border'+side+'Style']!=='none' && blue(s['border'+side+'Color'])) issues.push(id+' blue border '+side+' '+s['border'+side+'Color']);
          if(!focused && s.outlineStyle!=='none' && parseFloat(s.outlineWidth)>0 && blue(s.outlineColor)) issues.push(id+' decorative outline');
          if(!focused && s.boxShadow.includes('inset') && (s.boxShadow.match(/rgba?\([^)]+\)/g)||[]).some(blue)) issues.push(id+' blue inset shadow');
          if(s.backgroundImage.includes('gradient') && (parseFloat(s.width)<=4 || parseFloat(s.height)<=4)) issues.push(id+' gradient line');
          if(blue(s.backgroundColor) && (parseFloat(s.width)<=4 && parseFloat(s.height)>20 || parseFloat(s.height)<=4 && parseFloat(s.width)>20)) issues.push(id+' decorative bar');
        }
      }
      return {issues:[...new Set(issues)],current:[...document.querySelectorAll('[aria-current="page"]')].map(e=>({text:e.textContent.trim(),border:getComputedStyle(e).borderBottomWidth}))};
    });
    report.states.push({name,width,state,...findings});
    if(phase==='after' && findings.issues.length) await page.screenshot({path:path.join(dir,'decoration-failure.png'),fullPage:true});
    if(phase==='after') assert.deepEqual(findings.issues,[],name+' '+state+' '+width);
    if(state!=='normal') await page.screenshot({path:path.join(dir,`${name}-${width}-${state}.png`),fullPage:false});
  }
  async function interactionStates(page,name,width) {
    const cards=page.locator('.service-card, .material-card, .module').first();
    const current=page.locator('.header-nav a[aria-current="page"]').first();
    const target=await current.count()?current:page.locator('.header-nav a:visible, #user-tools a:visible, main button:visible, main a:visible, #content a:visible, #content input[type=submit]:visible, #content button:visible').first();
    await (await cards.count()?cards:target).hover();
    await surfaceState(page,name,width,'hover');
    await page.mouse.move(1,1);
    await target.scrollIntoViewIfNeeded();
    const box=await target.boundingBox();
    assert(box,name+' interaction target');
    // Observe :active without navigating or submitting a form.
    await page.evaluate(()=>document.addEventListener('click',e=>e.preventDefault(),{capture:true,once:true}));
    await page.mouse.move(box.x+box.width/2,box.y+box.height/2); await page.mouse.down();
    assert(await target.evaluate(e=>e.matches(':active')),name+' pressed state');
    await surfaceState(page,name,width,'active');
    await page.mouse.move(1,1); await page.mouse.up();
    const field=page.locator('main input:not([type=hidden]):not(:disabled), main select:not(:disabled), #content input:not([type=hidden]):not(:disabled)').first();
    const focusTarget=await field.count()?field:target;
    if(await page.locator('a[href]:visible, button:visible, input:not([type=hidden]):visible, select:visible, textarea:visible').count()===1) {
      // Standalone 500/503 templates have one link; restart tab order at the document.
      await page.reload(); await page.keyboard.press('Tab');
    } else {
      await focusTarget.focus(); await page.keyboard.press('Shift+Tab'); await page.keyboard.press('Tab');
    }
    const focus=await page.locator(':focus').evaluate(e=>({visible:e.matches(':focus-visible'),style:getComputedStyle(e).outlineStyle,width:getComputedStyle(e).outlineWidth}));
    assert(focus.visible && focus.style!=='none' && parseFloat(focus.width)>=2,name+' keyboard focus');
    report.states.push({name,width,state:'focus-indicator',...focus});
    await surfaceState(page,name,width,'keyboard');
    await page.locator('body').click({position:{x:1,y:1}}); await page.evaluate(()=>scrollTo(0,0));
  }
  async function inspect(username, routes) {
    if (only) routes=routes.filter(([name])=>name===only);
    if (!routes.length) return;
    const context = await browser.newContext({ viewport: { width: 1440, height: 1000 }, reducedMotion: 'reduce' });
    const page = await context.newPage();
    page.on('pageerror', e => report.pageErrors.push(e.message));
    page.on('requestfailed', r => report.failedResources.push(r.url()));
    if (username) {
      await page.goto(base + '/masuk/'); await page.locator('[name=username]').fill(username); await page.locator('[name=password]').fill(password);
      await page.getByRole('button', { name: 'Masuk ke portal' }).click(); await page.waitForURL('**/portal/');
    }
    for (const [name, route, status = 200] of routes) {
      const response = await page.goto(base + route);
      assert.equal(response.status(), status, name);
      // Blur focus so screenshots show the reading state, not a previous keyboard focus.
      await page.locator('body').click({ position: { x: 2, y: 2 } });
      for (const width of [360, 768, 1440]) {
        await page.setViewportSize({ width, height: 1000 });
        if(decorations) { await page.mouse.move(1,1); await page.evaluate(()=>scrollTo(0,0)); }
        const metrics = await page.evaluate(() => ({ width: innerWidth, document: document.documentElement.scrollWidth }));
        if (phase === 'after' && metrics.document > width + 1) {
          await page.screenshot({path:path.join(dir,'overflow-failure.png'),fullPage:true});
          console.log(JSON.stringify(await page.evaluate(()=>({scrollX,innerWidth,bodyWidth:document.body.scrollWidth,elements:[...document.querySelectorAll('body *')].map(e=>({tag:e.tagName,id:e.id,cls:e.className,left:e.getBoundingClientRect().left,right:e.getBoundingClientRect().right,width:e.getBoundingClientRect().width,scroll:e.scrollWidth})).filter(e=>e.right+scrollX>innerWidth+1||e.left+scrollX<0).slice(-20)}))));
          assert.fail(`${name} overflow ${JSON.stringify(metrics)}`);
        }
        report.pages.push({ name, route, status, ...metrics });
        await page.screenshot({ path: path.join(dir, `${name}-${width}.png`), fullPage: true });
        if(decorations) {
          try { await surfaceState(page,name,width,'normal'); await interactionStates(page,name,width); }
          catch(error) { console.log(JSON.stringify({failedPage:name,route,width})); await page.screenshot({path:path.join(dir,'interaction-failure.png'),fullPage:true}); throw error; }
        }
      }
    }
    if (phase === 'after' || decorations) {
      await page.evaluate(() => { document.documentElement.style.zoom = '2'; });
      if (!await page.evaluate(() => document.documentElement.scrollWidth <= innerWidth + 1)) {
        console.log(JSON.stringify(await page.evaluate(() => [...document.querySelectorAll('body *')].map(e => ({ tag:e.tagName, id:e.id, cls:e.className, right:e.getBoundingClientRect().right, width:e.getBoundingClientRect().width })).filter(e => e.right > innerWidth + 1).slice(-12))));
        await page.screenshot({path:path.join(dir,'zoom-failure.png'),fullPage:true});
      }
      assert(await page.evaluate(() => document.documentElement.scrollWidth <= innerWidth + 1), 'CSS zoom 200%');
      assert(await page.evaluate(() => matchMedia('(prefers-reduced-motion: reduce)').matches));
    }
    await context.close();
  }
  try {
    await inspect(null, [['login', '/masuk/'], ['not-found', '/halaman-tidak-ada/', 404]]);
    await inspect('demo.admin', [['admin-portal', '/portal/'], ['admin-index', '/kelola/'], ['admin-accounts', '/kelola/accounts/user/'],
      ['admin-account-form', '/kelola/accounts/user/add/'], ['admin-year', '/kelola/academics/academicyear/add/'], ['admin-semester', '/kelola/academics/semester/add/'],
      ['admin-class', '/kelola/academics/classgroup/add/'], ['admin-subject', '/kelola/academics/subject/add/'], ['admin-profile', '/kelola/academics/studentprofile/add/'],
      ['admin-enrollment', '/kelola/academics/enrollment/add/'], ['admin-teaching', '/kelola/academics/teachingassignment/add/']]);
    await inspect('demo.guru', [['teacher-portal', '/portal/'], ['material-list', '/materi/'], ['material-empty', '/materi/?q=TIDAKADA-XY'], ['material-form', '/materi/baru/'],
      ['material-detail', '/materi/1/'], ['material-history', '/materi/1/riwayat/'], ['material-confirm', '/materi/1/status/archive/'],
      ['task-list', '/tugas/'], ['task-form', '/tugas/tambah/'], ['task-detail', '/tugas/1/'], ['task-recap', '/tugas/1/rekap/'], ['task-history', '/tugas/1/riwayat/'],
      ['task-confirm', '/tugas/1/status/archive/'], ['task-feedback', '/tugas/jawaban/2/nilai/'], ['forbidden', '/kelola/', 403]]);
    await inspect('demo.siswa.a', [['student-portal', '/portal/'], ['answer-form', '/tugas/1/jawab/'], ['answer-receipt', '/tugas/jawaban/2/']]);
    await inspect('demo.pustakawan', [['librarian-portal', '/portal/'], ['catalog', '/perpustakaan/'], ['book-detail', previous.bookPath],
      ['book-form', '/perpustakaan/judul/tambah/'], ['copy-form', previous.bookPath + 'eksemplar/tambah/'], ['digital-form', previous.bookPath + 'digital/tambah/'],
      ['library-import', '/perpustakaan/impor/'], ['import-preview', previous.importPath], ['checkout', '/perpustakaan/pinjam/'], ['return-form', previous.loanPath + 'kembali/'],
      ['loan-receipt', previous.loanPath], ['library-history', '/perpustakaan/pinjaman/?state=all'], ['catalog-history', previous.bookPath + 'riwayat/']]);
    if (phase === 'after' || decorations) {
      const stage3=JSON.parse(fs.readFileSync(path.join(root,'tmp/acceptance/stage3/browser-results.json'),'utf8'));
      const bookId=Number(previous.bookPath.match(/\/judul\/(\d+)\//)[1]);
      const query=`import json
from django.template.loader import render_to_string
from django.test import RequestFactory
from django.contrib.auth.models import AnonymousUser
from modules.accounts.models import User
from modules.library.models import BookCopy, ImportBatch
request=RequestFactory().get('/masuk/'); request.user=AnonymousUser()
result={'errors':{code:render_to_string(template,{'cooloff_timedelta':'15 menit'},request=request) for code,template in [('500','500.html'),('503','503.html'),('429','registration/locked.html')]},'ordinaryAccountId':User.objects.get(username=${JSON.stringify(stage3.admin.createdSyntheticUsername)}).pk,'copyId':BookCopy.objects.filter(book_id=${bookId}).first().pk,'invalidImportId':str(next(b.pk for b in ImportBatch.objects.order_by('pk') if any(row['errors'] for row in b.preview)))}
print(json.dumps(result))`;
      const rendered=execFileSync('docker',['compose','exec','-T','web','python','manage.py','shell','-c',query],{cwd:root,encoding:'utf8'});
      fs.writeFileSync(path.join(root,'tmp/acceptance/visual-bk/extra-pages.json'),rendered);
      const extra = JSON.parse(rendered.split(/\r?\n/).find(s=>s.startsWith('{')));
      const accountPath='/kelola/accounts/user/'+extra.ordinaryAccountId+'/';
      await inspect('demo.admin', [['admin-account-change',accountPath+'change/'],['admin-account-password',accountPath+'password/'],['admin-account-history',accountPath+'history/'],['admin-self-password','/kelola/password_change/'],['admin-bk-general','/bk/'],
        ...['academicyear','semester','classgroup','subject','studentprofile','enrollment','teachingassignment'].map(model=>['admin-list-'+model,'/kelola/academics/'+model+'/'])]);
      await inspect('demo.operator',[['operator-portal','/portal/'],['operator-management','/kelola/']]);
      await inspect('demo.guru',[['material-edit-conflict','/materi/1/ubah/',409],['task-edit-conflict','/tugas/1/ubah/',409]]);
      await inspect('demo.siswa.a',[['student-material','/materi/1/'],['student-task','/tugas/1/'],['student-loans','/perpustakaan/pinjaman/'],['student-catalog-detail',previous.bookPath]]);
      await inspect('demo.pustakawan',[['book-edit',previous.bookPath+'ubah/'],['copy-edit',previous.bookPath+'eksemplar/'+extra.copyId+'/ubah/'],['digital-edit',previous.bookPath+'digital/3/ubah/'],['import-invalid','/perpustakaan/impor/'+extra.invalidImportId+'/'],['library-empty','/perpustakaan/?q=TIDAKADA-XY']]);
      if(decorations) {
        const bk=JSON.parse(fs.readFileSync(path.join(root,'tmp/acceptance/bk/browser-results.json'),'utf8'));
        await inspect('demo.bk',[['bk-portal','/portal/'],['bk-home','/bk/'],['bk-rules-search','/bk/tata-tertib/?q=handphone'],['bk-catalog','/bk/katalog/?group=A'],['bk-list','/bk/laporan/'],['bk-case',bk.casePath],['bk-form','/bk/laporan/baru/'],['bk-correction',bk.casePath+'koreksi/'],['bk-audit',bk.casePath+'audit/'],['bk-private',bk.privatePath],['bk-students','/bk/siswa/'],['bk-staff-book',bk.studentBookPath],['bk-support',bk.casePath+'tindakan/support/'],['bk-proposal',bk.casePath+'tindakan/propose/'],['bk-confirm',bk.casePath+'tindakan/void/']]);
        await inspect('demo.bk',[['approver-portal','/portal/'],['bk-decision',bk.casePath+'tindakan/decide/'],['bk-withdraw',bk.casePath+'tindakan/withdraw/']]);
        await inspect('demo.siswa.a',[['bk-own-book','/bk/buku-saya/'],['bk-publication',bk.publicationPath]]);
        const familyPath=path.join(root,'tmp/acceptance/bk-followup/browser/workflow.json');
        if(fs.existsSync(familyPath)) {
          const f=JSON.parse(fs.readFileSync(familyPath,'utf8'));
          await inspect('demo.orangtua',[['family-portal','/portal/'],['family-home','/bk/'],['family-book',f.childLinks[0]],['family-inbox','/bk/kotak-masuk/'],['family-inbox-detail',f.delivery],['family-topic-index','/bk/tata-tertib/'],['family-topic-hp','/bk/tata-tertib/hp/'],['family-topic-nested','/bk/tata-tertib/seragam/']]);
          await inspect('demo.bk',[['family-links','/bk/relasi-wali/'],['family-link-new','/bk/relasi-wali/baru/'],['family-link-change','/bk/relasi-wali/1/ubah/'],['family-link-revoke','/bk/relasi-wali/1/cabut/'],['family-letters','/bk/surat/'],['family-letter-detail',f.replacement],['family-letter-retry',f.replacement+'retry/'],['family-letter-draft','/bk/surat/4/'],['family-letter-edit','/bk/surat/4/edit/'],['family-reviews','/bk/peninjauan/'],['family-review','/bk/peninjauan/1/']]);
          await inspect('demo.bk',[['family-letter-authorize','/bk/surat/4/authorize/'],['family-letter-withdraw',f.replacement+'withdraw/'],['family-letter-reissue',f.replacement+'reissue/'],['family-publication',f.cases[0]+'publikasi-wali/'],['family-publication-withdraw',f.cases[0]+'tarik-publikasi-wali/']]);
        }
        const directPath=path.join(root,'tmp/acceptance/bk-direct/browser/workflow.json');
        if(fs.existsSync(directPath)) {
          const d=JSON.parse(fs.readFileSync(directPath,'utf8'));
          await inspect('demo.bk',[['direct-review',d.review],['direct-letter',d.letter]]);
          await inspect('demo.orangtua',[['direct-inbox-detail',d.delivery]]);
        }
        const learningPath=path.join(root,'tmp/acceptance/learning/browser/workflow.json');
        if(fs.existsSync(learningPath)) {
          const l=JSON.parse(fs.readFileSync(learningPath,'utf8'));
          await inspect('demo.guru',[['lms-teacher-index','/lms/'],['lms-teacher-room',l.room],['lms-teacher-report',l.room+'rekap/'],['lms-history',l.room+'riwayat/'],['lms-create',l.empty_teacher_room+'tindakan/create/'],['lms-topic-form',l.room+'tindakan/topic/'],['lms-draft-confirm',l.room+'tindakan/draft/']]);
          await inspect('demo.siswa.a',[['lms-student-room',l.room],['lms-student-report',l.room+'rekap/'],['lms-invalid-filter','/lms/?class_group=2']]);
          await inspect('demo.kurikulum',[['lms-curriculum-portal','/portal/'],['lms-coverage','/lms/'],['lms-missing','/lms/?coverage=missing'],['lms-review-room',l.room],['lms-review-report',l.room+'rekap/'],['lms-empty-room',l.empty_review_room],['lms-empty-report',l.empty_review_room+'rekap/']]);
        }
        for(const [name,username] of [['multi','demo.semua'],['no-role','demo.tanpa.peran'],['parent','demo.orangtua'],['teacher-b','demo.guru.b'],['student-b','demo.siswa.b']]) await inspect(username,[[name+'-portal','/portal/']]);
      }
      const context=await browser.newContext({viewport:{width:1440,height:1000}}), page=await context.newPage();
      page.on('pageerror',e=>report.pageErrors.push(e.message));
      page.on('requestfailed',r=>report.failedResources.push(r.url()));
      for (const [code,html] of Object.entries(extra.errors)) {
        if (only && only!=='rendered-error-'+code) continue;
        const route='/__visual_fixture__/'+code+'/';
        await page.route(base+route,r=>r.fulfill({status:Number(code),contentType:'text/html',body:html}));
        await page.goto(base+route);
        for(const width of [360,768,1440]) {
          await page.setViewportSize({width,height:1000}); const document=await page.evaluate(()=>globalThis.document.documentElement.scrollWidth);
          assert(document<=width+1,'rendered error '+code); report.pages.push({name:'rendered-error-'+code,route,status:Number(code),width,document,fixture:true});
          await page.screenshot({path:path.join(dir,`rendered-error-${code}-${width}.png`),fullPage:true});
          if(decorations) { await surfaceState(page,'rendered-error-'+code,width,'normal'); await interactionStates(page,'rendered-error-'+code,width); }
        }
      }
      await context.close();
    }
    assert.deepEqual(report.pageErrors, []); assert.deepEqual(report.failedResources, []);
    fs.writeFileSync(path.join(dir, only?'diagnostic-results.json':'results.json'), JSON.stringify(report, null, 2));
    console.log(JSON.stringify({ phase, browser: report.browser, pages: report.pages.length / 3, screenshots: report.pages.length+(decorations?report.states.filter(s=>!['focus-indicator','normal'].includes(s.state)).length:0), stateChecks:report.states.length, errors: report.pageErrors }));
  } finally {
    if(decorations) fs.writeFileSync(path.join(dir,only?'diagnostic-progress.json':'progress.json'),JSON.stringify(report,null,2));
    await browser.close();
  }
}
run().catch(e => { console.error(e); process.exitCode = 1; });
