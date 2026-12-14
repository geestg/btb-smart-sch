// Inspect actual HTML/assets/computed styles on the active Docker site.
const fs=require('node:fs'),path=require('node:path'),crypto=require('node:crypto'),assert=require('node:assert/strict');
const {chromium}=require(process.env.PLAYWRIGHT_MODULE_PATH||'playwright');
async function run(){
 const root=path.resolve(__dirname,'..'),before=process.argv.includes('--before'),dir=path.join(root,'tmp/acceptance/lms-student',before?'before':'after');fs.mkdirSync(dir,{recursive:true});
 const browser=await chromium.launch({headless:true,executablePath:process.env.BROWSER_EXECUTABLE}),ctx=await browser.newContext({viewport:{width:1440,height:1000},reducedMotion:'reduce'}),p=await ctx.newPage();
 const base='http://127.0.0.1:8000',room=JSON.parse(fs.readFileSync(path.join(root,'tmp/acceptance/learning/browser/workflow.json'))).room;
 const password=fs.readFileSync(path.join(root,'.env.demo'),'utf8').trim().replace(/^DEMO_PASSWORD=/,'');
 const result={before,assets:[],views:[],errors:[]};p.on('pageerror',e=>result.errors.push(e.message));
 try{
  await p.goto(base+'/masuk/');await p.locator('[name=username]').fill('demo.siswa.a');await p.locator('[name=password]').fill(password);await p.getByRole('button',{name:'Masuk ke portal'}).click();await p.waitForURL('**/portal/');
  for(const [name,url]of [['rooms','/lms/'],['plan',room]]){
   await p.goto(base+url);const css=await p.locator('link[rel=stylesheet],script[src]').evaluateAll(a=>a.map(e=>e.href||e.src));
   for(const href of css){const r=await ctx.request.get(href),bytes=await r.body(),local=fs.readFileSync(path.join(root,'app/static',new URL(href).pathname.replace('/static/','')));assert.equal(r.status(),200);if(!before)assert.equal(new URL(href).searchParams.get('v'),crypto.createHash('sha256').update(bytes).digest('hex').slice(0,16));assert(bytes.equals(local),'Served asset differs from workspace: '+href);result.assets.push({href,status:r.status(),sha:crypto.createHash('sha256').update(bytes).digest('hex'),headers:r.headers()});}
   fs.writeFileSync(path.join(dir,name+'.html'),await p.content());
   for(const width of [360,768,1440]){
    await p.setViewportSize({width,height:1000});await p.locator('body').click({position:{x:1,y:1}});
    const metrics=await p.evaluate(()=>{const row=document.querySelector('.course-cards'),summary=document.querySelector('.topic-row summary'),closed=summary?.querySelector('.when-closed'),open=summary?.querySelector('.when-open');return {width:innerWidth,scroll:document.documentElement.scrollWidth,rowDisplay:row?getComputedStyle(row).display:null,summaryDisplay:summary?getComputedStyle(summary).display:null,closedDisplay:closed?getComputedStyle(closed).display:null,openDisplay:open?getComputedStyle(open).display:null,label:summary?.querySelector('[data-disclosure-label]')?.textContent,styleSheets:[...document.styleSheets].map(s=>s.href)};});
    assert(metrics.scroll<=width+1);result.views.push({name,...metrics});
    if(name==='plan'){assert.equal(metrics.summaryDisplay,'grid');if(before){assert.equal(metrics.openDisplay,'none');assert.notEqual(metrics.closedDisplay,'none');}else{assert.equal(metrics.label,'Lihat detail');assert.equal(await p.locator('.topic-row summary [data-disclosure-label]').count(),2);}}
    await p.screenshot({path:path.join(dir,`${name}-${width}.png`),fullPage:true});
    if(name==='plan'){
     const detail=p.locator('.topic-row').first();await detail.locator('summary').focus();await p.keyboard.press('Enter');
     if(before){assert.equal(await detail.locator('.when-closed').evaluate(e=>getComputedStyle(e).display),'none');assert.notEqual(await detail.locator('.when-open').evaluate(e=>getComputedStyle(e).display),'none');}else{await detail.locator('[data-disclosure-label]').filter({hasText:'Tutup detail'}).waitFor();}
     await p.screenshot({path:path.join(dir,`${name}-${width}-expanded.png`),fullPage:true});await detail.locator('summary').click();
    }
   }
  }
  if(before){
   // Controlled reproduction, not a claim about the user's browser cache.
   const css=fs.readFileSync(path.join(root,'app/static/css/app.css'),'utf8').split('.sr-only {')[0];
   await p.route('**/static/css/app.css*',r=>r.fulfill({status:200,contentType:'text/css',body:css}));await p.goto(base+room);
   result.staleSimulation=await p.locator('.topic-row summary').first().evaluate(e=>({summaryDisplay:getComputedStyle(e).display,closedDisplay:getComputedStyle(e.querySelector('.when-closed')).display,openDisplay:getComputedStyle(e.querySelector('.when-open')).display}));
   await p.screenshot({path:path.join(dir,'stale-css-simulation.png'),fullPage:true});
  }
  assert.deepEqual(result.errors,[]);fs.writeFileSync(path.join(dir,'results.json'),JSON.stringify(result,null,2));console.log(JSON.stringify({before,views:result.views.length,assetsMatch:true,staleSimulation:result.staleSimulation,errors:result.errors}));
 }finally{await browser.close();}
}
run().catch(e=>{console.error(e);process.exitCode=1;});
