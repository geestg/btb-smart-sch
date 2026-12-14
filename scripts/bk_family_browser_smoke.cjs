// BK acceptance with one Guru BK and one directly linked Orang Tua. Local synthetic data only.
const fs=require('node:fs'),path=require('node:path'),assert=require('node:assert/strict'),crypto=require('node:crypto');
const {chromium}=require(process.env.PLAYWRIGHT_MODULE_PATH||'playwright');
async function run(){
 const root=path.resolve(__dirname,'..'),dir=path.join(root,'tmp/acceptance/bk-direct/browser');fs.mkdirSync(dir,{recursive:true});
 const checkpoint=path.join(dir,'workflow.json'),state=fs.existsSync(checkpoint)?JSON.parse(fs.readFileSync(checkpoint)):{};
 const save=()=>fs.writeFileSync(checkpoint,JSON.stringify(state,null,2));
 const inspect=process.argv.includes('--inspect-existing'),base='http://127.0.0.1:8000';
 const password=fs.readFileSync(path.join(root,'.env.demo'),'utf8').trim().replace(/^DEMO_PASSWORD=/,'');
 const browser=await chromium.launch({headless:true,executablePath:process.env.BROWSER_EXECUTABLE});
 const report={browser:browser.version(),layouts:[],denials:[],errors:[],resources:[]};
 async function account(username,active=true){const ctx=await browser.newContext({viewport:{width:1440,height:1000},reducedMotion:'reduce'}),p=await ctx.newPage();
  p.on('pageerror',e=>report.errors.push(e.message));p.on('requestfailed',r=>{if(r.failure()?.errorText!=='net::ERR_ABORTED')report.resources.push(r.url());});
  await p.goto(base+'/masuk/');await p.getByLabel('Nama pengguna',{exact:true}).fill(username);await p.getByLabel('Kata sandi',{exact:true}).fill(password);await p.getByRole('button',{name:'Masuk ke portal'}).click();await p.waitForLoadState('load');
  if(active)await p.waitForURL('**/portal/');else {assert(new URL(p.url()).pathname==='/masuk/');assert.equal((await ctx.request.get(base+'/portal/',{maxRedirects:0})).status(),302);report.denials.push('inactive '+username);}
  return {ctx,p};}
 async function layout(p,name){for(const width of [360,768,1440]){await p.setViewportSize({width,height:1000});await p.locator('body').click({position:{x:1,y:1}});assert(await p.evaluate(()=>document.documentElement.scrollWidth<=innerWidth+1),name+' overflow');await p.screenshot({path:path.join(dir,`${name}-${width}.png`),fullPage:true});
   await p.keyboard.press('Tab');assert(await p.locator(':focus').evaluate(e=>e.matches(':focus-visible')&&parseFloat(getComputedStyle(e).outlineWidth)>=2),name+' keyboard');report.layouts.push({name,width});}
  await p.evaluate(()=>document.documentElement.style.zoom='2');assert(await p.evaluate(()=>document.documentElement.scrollWidth<=innerWidth+1),name+' zoom200');await p.evaluate(()=>document.documentElement.style.zoom='');}
 async function form(p,url,fields={},capture=false){await p.goto(base+url);for(const [name,value]of Object.entries(fields)){const f=p.locator(`[name="${name}"]`);if(await f.evaluate(e=>e.tagName)==='SELECT')await f.selectOption(value);else await f.fill(value);}
  if(await p.locator('[name=reason]').count())await p.locator('[name=reason]').fill('CONTOH uji alur satu Guru BK dan satu Orang Tua');
  const data=capture?await p.locator('main form').evaluate(e=>Object.fromEntries(new FormData(e))):null;
  await p.locator('main button[type=submit]').click();await p.waitForLoadState('load');assert.equal(await p.locator('main .errorlist').count(),0,await p.locator('main').innerText());return data;}
 async function deny(a,url,status=404){assert.equal((await a.ctx.request.get(base+url,{maxRedirects:0})).status(),status,url);report.denials.push(url);}
 try{
  const bk=await account('demo.bk'),parent=await account('demo.orangtua');
  await parent.p.goto(base+'/bk/');let text=await parent.p.locator('main').innerText();
  for(const word of ['Skor anak','Siswa Sintetis A','DEMO Kelas A','Kotak masuk BK'])assert(text.includes(word),word);
  for(const word of ['Pilih anak','Anak terhubung','Wali pengganti','Pendampingan sesuai mandat'])assert(!text.includes(word),word);
  await layout(parent.p,'parent-home');
  await deny(parent,'/bk/anak/2/');await deny(parent,'/bk/laporan/3/');await deny(parent,'/bk/siswa/1/konseling/');
  if(!state.oldSha){const bytes=await(await parent.ctx.request.get(base+'/bk/kotak-masuk/2/pdf/')).body();state.oldSha=crypto.createHash('sha256').update(bytes).digest('hex');save();}
  assert.equal(crypto.createHash('sha256').update(await(await parent.ctx.request.get(base+'/bk/kotak-masuk/2/pdf/')).body()).digest('hex'),state.oldSha);
  for(const [name,url]of [['topics','/bk/tata-tertib/'],['topic-hp','/bk/tata-tertib/hp/'],['topic-search','/bk/tata-tertib/?q=handphone'],['relations','/bk/relasi-wali/'],['relation-form','/bk/relasi-wali/baru/']]){assert.equal((await bk.p.goto(base+url)).status(),200);await layout(bk.p,name);}
  await bk.p.goto(base+'/bk/relasi-wali/baru/');assert.equal(await bk.p.locator('[name=is_primary], [name=is_fallback], [name=relationship]').count(),0);
  if(!inspect&&!state.complete){
   if(!state.case){await bk.p.goto(base+'/bk/laporan/baru/');await bk.p.locator('[name=student]').selectOption({label:'Siswa Sintetis A'});await bk.p.locator('[name=rule]').selectOption(await bk.p.locator('[name=rule] option').filter({hasText:'C-30 ·'}).getAttribute('value'));await bk.p.locator('[name=title]').fill('DEMO BK langsung '+Date.now().toString(36));await bk.p.locator('[name=occurred_on]').fill(new Intl.DateTimeFormat('en-CA',{timeZone:'Asia/Jakarta',year:'numeric',month:'2-digit',day:'2-digit'}).format(new Date()));await bk.p.locator('[name=location]').fill('Lokasi sintetis');await bk.p.locator('[name=narrative]').fill('INTERNAL SINTETIS; bukan ringkasan Orang Tua');await bk.p.locator('[name=reason]').fill('CONTOH uji satu akun BK');await bk.p.getByRole('button',{name:'Simpan draf',exact:true}).click();await bk.p.waitForURL(/\/bk\/laporan\/\d+\/$/);state.case=new URL(bk.p.url()).pathname;save();}
   await bk.p.goto(base+state.case);if(await bk.p.getByRole('link',{name:'Ajukan laporan',exact:true}).count())await form(bk.p,state.case+'tindakan/submit/');
   await bk.p.goto(base+state.case);if(await bk.p.getByRole('link',{name:'Verifikasi kejadian',exact:true}).count())await form(bk.p,state.case+'tindakan/verify/');
   if(!state.published){await form(bk.p,state.case+'publikasi-wali/',{summary:'Skor sintetis disetujui Guru BK untuk Orang Tua',follow_up:'Pertemuan pembinaan contoh; tindak lanjut ditinjau petugas',decision_summary:'Tidak ada sanksi otomatis'});state.published=true;save();}
   await bk.p.goto(base+state.case);assert((await bk.p.locator('main').innerText()).includes('Total internal sah: 95'));await layout(bk.p,'verified-case');
   if(!state.review){await bk.p.goto(base+'/bk/peninjauan/');state.review=await bk.p.locator('main h2 a').first().getAttribute('href');save();}
   if(!state.resolved){await layout(bk.p,'manual-review');await form(bk.p,state.review,{choice:'special',resolution:'CONTOH: total 90 ke 95 berada pada rentang yang tidak ditetapkan. Petugas memilih undangan pembinaan manual, tanpa keputusan skorsing/pengeluaran otomatis.'});state.resolved=true;save();}
   if(!state.letter){await bk.p.goto(base+'/bk/surat/');state.letter=await bk.p.getByRole('link',{name:'Undangan tindak lanjut khusus',exact:true}).first().getAttribute('href');save();}
   if(!state.authorized){await bk.p.goto(base+state.letter+'authorize/');await layout(bk.p,'authorize');state.number='CONTOH-BK-LANGSUNG-'+Date.now().toString(36);state.subject='CONTOH pembinaan langsung '+Date.now().toString(36);save();
    state.authorization=await form(bk.p,state.letter+'authorize/',{number:state.number,subject:state.subject,letter_date:new Date().toISOString().slice(0,10),scheduled_at:new Date(Date.now()+3*86400000).toISOString().slice(0,16),place:'Ruang BK sintetis',signer_name:'Guru BK Sintetis',signer_position:'Pejabat contoh'},true);assert((await bk.p.locator('main').innerText()).includes('Terkirim'));state.authorized=true;save();}
   const retry=await bk.ctx.request.post(base+state.letter+'authorize/',{form:state.authorization,headers:{Referer:base+state.letter+'authorize/'},maxRedirects:0});assert.equal(retry.status(),302);
   await form(bk.p,state.letter+'retry/');
   await parent.p.goto(base+'/bk/');assert((await parent.p.locator('main').innerText()).includes('95 poin'));state.delivery=await parent.p.getByRole('link',{name:state.subject,exact:true}).getAttribute('href');save();
   await parent.p.goto(base+state.delivery);await layout(parent.p,'letter-unread');const read=parent.p.getByRole('button',{name:'Tandai sudah dibaca'});if(await read.count()){await read.click();await parent.p.waitForLoadState('load');}
   state.complete=true;delete state.authorization;save();
  }
  assert(state.delivery,'Run the full workflow before inspection');
  for(const [actor,name,url]of [[parent,'parent-final','/bk/'],[parent,'inbox','/bk/kotak-masuk/'],[parent,'letter-read',state.delivery],[bk,'staff-letter',state.letter]]){await actor.p.goto(base+url);await layout(actor.p,name);}
  const pdf=await(await parent.ctx.request.get(base+state.delivery+'pdf/')).body();assert.equal(pdf.subarray(0,5).toString(),'%PDF-');const sha=crypto.createHash('sha256').update(pdf).digest('hex');if(state.sha)assert.equal(sha,state.sha);state.sha=sha;save();fs.writeFileSync(path.join(dir,'surat-contoh.pdf'),pdf);
  assert.equal((await bk.ctx.request.get(base+'/bk/relasi-wali/')).status(),200);
  for(const username of ['demo.wali','demo.wali.lain','demo.bk.penyetuju'])await account(username,false);
  assert.deepEqual(report.errors,[]);assert.deepEqual(report.resources,[]);
  fs.writeFileSync(path.join(dir,inspect?'inspection-results.json':'browser-results.json'),JSON.stringify(report,null,2));console.log(JSON.stringify({success:true,inspect,screenshots:report.layouts.length,denials:report.denials.length,pdfSha:state.sha}));
 }finally{await browser.close();}
}
run().catch(e=>{console.error(e);process.exitCode=1;});
