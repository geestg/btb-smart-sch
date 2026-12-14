// Read-only UI comparison. Uses existing synthetic data and local demo credentials.
const fs=require('node:fs'),path=require('node:path'),assert=require('node:assert/strict');
const {chromium}=require(process.env.PLAYWRIGHT_MODULE_PATH||'playwright');
async function run(){
 const root=path.resolve(__dirname,'..'),phase=process.argv.includes('--before')?'before':'after',dir=path.join(root,'tmp/acceptance/ux-review',phase);
 fs.mkdirSync(dir,{recursive:true});
 const state=JSON.parse(fs.readFileSync(path.join(root,'tmp/acceptance/learning/browser/workflow.json'),'utf8'));
 const password=fs.readFileSync(path.join(root,'.env.demo'),'utf8').trim().replace(/^DEMO_PASSWORD=/,'');
 const base='http://127.0.0.1:8000',browser=await chromium.launch({headless:true,executablePath:process.env.BROWSER_EXECUTABLE});
 const result={phase,browser:browser.version(),views:[],errors:[],failed:[]};
 const cases={
  'demo.guru':[['rooms','/lms/'],['plan',state.room],['history',state.room+'riwayat/'],['draft-confirm',state.room+'tindakan/draft/'],['bk','/bk/']],
  'demo.guru.b':[['rooms','/lms/'],['empty-plan',state.empty_review_room],['bk','/bk/']],
  'demo.siswa.a':[['rooms','/lms/'],['plan',state.room],['bk','/bk/']],
  'demo.siswa.b':[['rooms','/lms/'],['bk','/bk/']],
  'demo.kurikulum':[['rooms','/lms/'],['plan',state.room],['empty-plan',state.empty_review_room],['bk','/bk/']],
  'demo.admin':[['bk','/bk/']], 'demo.operator':[['bk','/bk/']],
  'demo.pustakawan':[['bk','/bk/']], 'demo.bk':[['bk','/bk/']], 'demo.orangtua':[['bk','/bk/']]
 };
 try{for(const [name,pages] of Object.entries(cases)){
  const context=await browser.newContext({viewport:{width:1440,height:1000},reducedMotion:'reduce'}),p=await context.newPage();
  p.on('pageerror',e=>result.errors.push(e.message));p.on('requestfailed',q=>{if(q.failure()?.errorText!=='net::ERR_ABORTED')result.failed.push(q.url());});
  await p.goto(base+'/masuk/');await p.locator('[name=username]').fill(name);await p.locator('[name=password]').fill(password);await p.getByRole('button',{name:'Masuk ke portal'}).click();await p.waitForURL('**/portal/');
  for(const [label,url] of pages){
   assert.equal((await p.goto(base+url)).status(),200,name+url);
   if(phase==='after'){
    if(label==='bk'&&['demo.admin','demo.operator','demo.pustakawan','demo.kurikulum'].includes(name))assert.equal(await p.getByText('Pendampingan sesuai mandat',{exact:true}).count(),0);
    if(label==='plan')assert.equal(await p.locator('main details.topic-row').count(),2);
    if(label==='history')assert.equal(await p.locator('main details.revision-row').count(),5);
    if(label==='rooms'&&name==='demo.kurikulum')assert.equal(await p.locator('details.filter-more').count(),1);
   }
   for(const width of [360,768,1440]){
    await p.setViewportSize({width,height:1000});await p.evaluate(()=>{document.documentElement.style.zoom='1';window.scrollTo(0,0);});
    await p.locator('body').click({position:{x:1,y:1}});
    assert(await p.evaluate(()=>document.documentElement.scrollWidth<=innerWidth+1),`${name} ${label} ${width} overflow`);
    const slug=`${name}-${label}-${width}`;
    await p.screenshot({path:path.join(dir,slug+'.png'),fullPage:true});
    const control=p.locator('main summary,main a,main button').first();await control.hover();
    await p.screenshot({path:path.join(dir,slug+'-hover.png'),fullPage:true});
    await control.evaluate(e=>e.addEventListener('click',ev=>ev.preventDefault(),{once:true}));const box=await control.boundingBox();await p.mouse.move(box.x+box.width/2,box.y+box.height/2);await p.mouse.down();assert(await control.evaluate(e=>e.matches(':active')));await p.screenshot({path:path.join(dir,slug+'-active.png'),fullPage:true});await p.mouse.up();
    await control.focus();await p.keyboard.press('Tab');
    const focus=await p.locator(':focus').evaluate(e=>({visible:e.matches(':focus-visible'),width:parseFloat(getComputedStyle(e).outlineWidth)}));
    assert(focus.visible&&focus.width>=2,slug+' keyboard focus');
    await p.screenshot({path:path.join(dir,slug+'-focus.png'),fullPage:true});
    result.views.push({name,label,width,zoom:1,height:await p.locator('main').evaluate(e=>e.getBoundingClientRect().height)});
    if(phase==='after'){
     const disclosure=p.locator('main details').first();
     if(await disclosure.count()){
      await disclosure.locator('summary').first().focus();await p.keyboard.press('Enter');assert(await disclosure.getAttribute('open')!==null);
      const toggle=disclosure.locator('[data-disclosure-label]');if(await toggle.count())await toggle.filter({hasText:'Tutup detail'}).waitFor();
      assert(await p.evaluate(()=>document.documentElement.scrollWidth<=innerWidth+1),slug+' expanded overflow');
      await p.screenshot({path:path.join(dir,slug+'-expanded.png'),fullPage:true});
      await disclosure.locator('summary').first().focus();await p.keyboard.press('Enter');if(await toggle.count())await toggle.filter({hasText:'Lihat detail'}).waitFor();
     }
    }
    if(phase==='after'&&name==='demo.siswa.a'&&['rooms','plan'].includes(label)){
     const title=p.locator(label==='rooms'?'.course-card h2':'.topic-row .row-title').first();const original=await title.innerHTML();await title.evaluate(e=>e.textContent='Judul pembelajaran panjang untuk pemeriksaan pembungkusan teks '+ 'KataSangatPanjang'.repeat(10));assert(await p.evaluate(()=>document.documentElement.scrollWidth<=innerWidth+1),'long title overflow');await p.screenshot({path:path.join(dir,slug+'-long-title-fixture.png'),fullPage:true});await title.evaluate((e,html)=>e.innerHTML=html,original);
    }
   }
  }await context.close();
 }
 assert.deepEqual(result.errors,[]);assert.deepEqual(result.failed,[]);
 fs.writeFileSync(path.join(dir,'results.json'),JSON.stringify(result,null,2));console.log(JSON.stringify({phase,views:result.views.length,errors:result.errors,failed:result.failed}));
 }finally{await browser.close();}
}
run().catch(e=>{console.error(e);process.exitCode=1;});
