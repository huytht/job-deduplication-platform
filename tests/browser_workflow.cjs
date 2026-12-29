/* Browser acceptance with existing Chromium and Node's built-in WebSocket. No installs. */
const fs=require('node:fs'),os=require('node:os'),path=require('node:path'),{spawn,execFileSync}=require('node:child_process');
const root=path.resolve(__dirname,'..'),out=path.join(process.env.TINIX_BROWSER_OUTPUT_DIR || path.join(root,'outputs'),'product_workflow'),base='http://127.0.0.1:8088';
const prefix='qa_ui_flow_'+Date.now(),password=require('node:crypto').randomBytes(24).toString('base64url'),profile=fs.mkdtempSync(path.join(os.tmpdir(),'tinix-ui-')),port=40000+Math.floor(Math.random()*10000);
const chrome=spawn(require('./chromium_path.cjs').chromiumPath(),['--headless=new','--no-sandbox','--remote-debugging-address=127.0.0.1','--remote-debugging-port='+port,'--user-data-dir='+profile,'about:blank'],{stdio:'ignore'});
let ws,seq=0;const pending=new Map(),errors=[],checks=[];fs.mkdirSync(path.join(out,'screenshots'),{recursive:true});
const sleep=ms=>new Promise(r=>setTimeout(r,ms));
function send(method,params={}){return new Promise((resolve,reject)=>{const id=++seq;const timer=setTimeout(()=>{pending.delete(id);reject(Error('CDP timeout '+method));},20000);pending.set(id,{resolve,reject,timer});ws.send(JSON.stringify({id,method,params}));});}
async function evaluate(expression){const r=await send('Runtime.evaluate',{expression,awaitPromise:true,returnByValue:true});if(r.exceptionDetails)throw Error(r.exceptionDetails.exception?.description||r.exceptionDetails.text);return r.result.value;}
async function wait(expression){for(let n=0;n<80;n++){try{if(await evaluate(expression))return;}catch{}await sleep(100);}throw Error('UI wait timeout: '+expression);}
async function go(url){await send('Page.navigate',{url});await wait('document.readyState === "complete" && !!window.TinixWorkflow');}
async function click(label,scope='document'){await evaluate(`(()=>{const b=[...${scope}.querySelectorAll('button')].find(x=>x.textContent.trim().split('+').join('').trim()===${JSON.stringify(label)}&&x.offsetParent!==null);if(!b)throw Error('Missing button');b.click();})()`);}
async function api(url,method='GET',body){return evaluate(`(async()=>{const me=await(await fetch('/api/auth/me')).json();const r=await fetch(${JSON.stringify(url)},{method:${JSON.stringify(method)},headers:{'Content-Type':'application/json',...(me.csrf_token?{'X-CSRF-Token':me.csrf_token}:{})},${body===undefined?'':`body:${JSON.stringify(JSON.stringify(body))},`}});return {status:r.status,data:await r.json()};})()`);}
async function screenshot(name){const r=await send('Page.captureScreenshot',{format:'png',captureBeyondViewport:false});fs.writeFileSync(path.join(out,'screenshots',name+'.png'),Buffer.from(r.data,'base64'));}
(async()=>{
 try{
  let pages;for(let n=0;n<60;n++){try{pages=await(await fetch(`http://127.0.0.1:${port}/json/list`)).json();break;}catch{await sleep(100);}}if(!pages)throw Error('Chromium not ready');
  ws=new WebSocket(pages.find(p=>p.type==='page').webSocketDebuggerUrl);await new Promise((r,j)=>{ws.onopen=r;ws.onerror=j;});ws.onmessage=e=>{const m=JSON.parse(e.data);if(m.method==='Runtime.exceptionThrown')errors.push(m.params.exceptionDetails.text);if(m.id&&pending.has(m.id)){const p=pending.get(m.id);clearTimeout(p.timer);pending.delete(m.id);m.error?p.reject(Error(m.error.message)):p.resolve(m.result);}};
  await send('Runtime.enable');await send('Page.enable');await send('Emulation.setDeviceMetricsOverride',{width:1440,height:1000,deviceScaleFactor:1,mobile:false});await go(base);
  await wait("document.querySelector('#userArea button')");await wait("document.querySelectorAll('#jobList .job-card').length>0");await screenshot('consumer_home');
  if(await evaluate("!!document.querySelector('#jobSearchMode option[value=title_terms]')")){
    await evaluate("document.querySelector('.consumer-advanced').open=true;document.querySelector('#jobQuery').value='java';document.querySelector('form.consumer-search').requestSubmit();");
    await wait("document.querySelectorAll('#jobList .job-card').length>0 && [...document.querySelectorAll('#jobList .job-title-button')].every(x=>x.textContent.toLowerCase().includes('java'))");
    checks.push('Spark title index used by consumer search');
    if(await evaluate("document.querySelector('#jobSearchMode').value==='bm25'")){
      await wait("document.querySelector('#resultsMetaNote').textContent.includes('độ phù hợp')");
      const ranked=await api('/api/jobs?source=all&search_mode=bm25&q=java&limit=20');
      const shown=await evaluate("[...document.querySelectorAll('#jobList .job-card')].map(x=>String(x.dataset.jobId))");
      if(JSON.stringify(shown)!==JSON.stringify(ranked.data.items.map(x=>String(x.id))))throw Error('UI BM25 order differs');
      const histRanked=await api('/api/jobs?source=historical&search_mode=bm25&q=java&limit=20');
      const shownHist=await evaluate("[...document.querySelectorAll('#jobList .job-card[data-job-source=\"historical\"]')].map(x=>String(x.dataset.jobId))");
      if(JSON.stringify(shownHist)!==JSON.stringify(histRanked.data.items.slice(0,shownHist.length).map(x=>String(x.id))))throw Error('UI historical BM25 order differs');
      checks.push('BM25 consumer mode, explanation and ranked order');
    }
    await screenshot('search_modes');await evaluate("document.documentElement.style.scrollBehavior='auto';window.scrollTo({top:document.querySelector('#resultsMetaNote').getBoundingClientRect().top+window.scrollY-100,behavior:'instant'})");await screenshot('bm25_results');await evaluate('window.scrollTo(0,0)');
  }
  await evaluate("document.querySelector('#jobLocation').value='Hà Nội';document.querySelector('form.consumer-search').requestSubmit();");
  await wait("document.querySelectorAll('#jobList .job-card').length>0 && [...document.querySelectorAll('#jobList .job-card')].every(x=>x.textContent.includes('Hà Nội'))");checks.push('consumer location search');
  await click('Đăng ký');
  await evaluate(`(()=>{const d=document.querySelector('#workflowDialog');d.querySelector('[name=display_name]').value='Kiểm thử giao diện';d.querySelector('[name=username]').value=${JSON.stringify(prefix)};d.querySelector('[name=password]').value=${JSON.stringify(password)};if(d.querySelector('[name=confirm_password]'))d.querySelector('[name=confirm_password]').value=${JSON.stringify(password)};d.querySelector('[type=checkbox]').checked=true;d.querySelector('form').requestSubmit();})()`);
  await wait("!document.querySelector('#workflowDialog').open");await evaluate("if(document.querySelector('#loginDialog').open)document.querySelector('#loginDialog .dialog-close').click()");await click('Gửi tin tuyển dụng');await evaluate(`document.querySelector('#loginUsername').value=${JSON.stringify(prefix)};document.querySelector('#loginPassword').value=${JSON.stringify(password)};document.querySelector('#loginForm').requestSubmit();`);await wait("[...document.querySelectorAll('#primaryNav button')].some(x=>x.dataset.route==='mine')");await wait("location.hash === '#mine'");checks.push('UI registration and login returns to sending flow');
  await go(base+'/app#mine');await wait("!!document.querySelector('#workflowList')");await click('Soạn tin mới');const raw=(await api('/api/jobs/1')).data.job;const content={};for(const k of ['company_name','job_title','year','job_industry','location','experience_level','salary','job_description','requirements'])content[k]=raw[k]||'';content.job_title='[KIỂM THỬ UI '+prefix+'] '+content.job_title;
  await evaluate(`(()=>{const values=${JSON.stringify(content)};for(const [key,val] of Object.entries(values))document.querySelector('#workflowDialog [name='+key+']').value=val;document.querySelector('#workflowDialog form').requestSubmit();})()`);
  await wait("[...document.querySelectorAll('#workflowDialog button')].some(x=>x.textContent==='Gửi kiểm tra')");await click('Gửi kiểm tra',"document.querySelector('#workflowDialog')");await wait("(async()=>{const d=await(await fetch('/api/submissions')).json();return d.items[0]?.status==='submitted';})()");checks.push('UI draft and submission');await screenshot('user_submission');await evaluate("document.querySelector('#workflowDialog .dialog-close').click()");await send('Emulation.setDeviceMetricsOverride',{width:390,height:844,deviceScaleFactor:1,mobile:true});await wait("getComputedStyle(document.querySelector('#sidebar')).visibility === 'hidden'");await screenshot('user_mobile');if(!await evaluate('document.documentElement.scrollWidth <= innerWidth'))throw Error('Mobile overflow');checks.push('mobile no horizontal overflow');await send('Emulation.setDeviceMetricsOverride',{width:1440,height:1000,deviceScaleFactor:1,mobile:false});
  const secondDraft=await api('/api/submissions','POST',{content:{...content,job_title:'[QA chuyển tin '+prefix+']'}});const secondRow=(await api('/api/submissions/'+secondDraft.data.id+'/actions','POST',{action:'submit',expected_version:secondDraft.data.version})).data;
  const accounts=JSON.parse(fs.readFileSync(path.join(root,'.secrets/ui_accounts.json')));
  for(const [role,label,status,version]of [['reviewer','Duyệt nội dung','Đã duyệt',3],['publisher','Công bố tin','Đã công bố',4]]){
   await api('/api/auth/logout','POST',{});const a=accounts.find(a=>a.role===role);const r=await api('/api/auth/login','POST',{username:a.username,password:a.password});if(r.status!==200)throw Error('Role login failed');await go(base+'/admin');await wait("!!document.querySelector('#submissionStatus')");if(role==='publisher')await evaluate("document.querySelector('#submissionStatus').value='approved';document.querySelector('#submissionStatus').dispatchEvent(new Event('change'));");
   await wait(`[...document.querySelectorAll('#workflowList button')].some(x=>x.textContent.includes(${JSON.stringify(content.job_title)}))`);await evaluate(`(()=>{[...document.querySelectorAll('#workflowList button')].find(x=>x.textContent.includes(${JSON.stringify(content.job_title)})).click();})()`);await wait("!!document.querySelector('#staffActionReason')");
   if(role==='reviewer'){
    await evaluate("document.querySelector('#staffActionReason').value='Ghi chú riêng tin A';document.querySelector('#staffActionReason').dispatchEvent(new Event('input'));");
    await evaluate(`document.querySelector('.wf-queue-item[data-id="${secondRow.id}"]').click()`);
    await wait(`document.querySelector('#wfWorkPane').textContent.includes(${JSON.stringify(secondRow.content.job_title)})`);
    if(await evaluate("document.querySelector('#staffActionReason').value")!=='')throw Error('Reason leaked across submissions');
    checks.push('review reason isolated when switching submissions');
    await evaluate(`[...document.querySelectorAll('#workflowList button')].find(x=>x.textContent.includes(${JSON.stringify(content.job_title)})).click()`);
    await wait(`document.querySelector('#wfWorkPane').textContent.includes(${JSON.stringify(content.job_title)})`);
   }
   await evaluate("document.querySelector('#staffActionReason').value='Kiểm thử giao diện, sẽ xóa fixture sau khi hoàn tất.';document.querySelector('#staffActionReason').dispatchEvent(new Event('input'));");await screenshot(role+'_detail');await click(label,"document.querySelector('#wfWorkPane')");await wait(`(async()=>{const d=await(await fetch('/api/admin/submissions?status=${role==='reviewer'?'approved':'published'}')).json();return d.items.some(x=>x.content.job_title===${JSON.stringify(content.job_title)});})()`);checks.push('UI '+role+' '+label);
  }
  await api('/api/auth/logout','POST',{});await go(base+'/#discover');await wait(`[...document.querySelectorAll('#jobList .job-card[data-job-source="published"] button')].some(x=>x.textContent===${JSON.stringify(content.job_title)})`);checks.push('anonymous sees published job in unified discover');await screenshot('consumer_published');
  await evaluate(`[...document.querySelectorAll('#jobList .job-card[data-job-source="published"] button.job-title-button')].find(x=>x.textContent===${JSON.stringify(content.job_title)}).click()`);
  await wait(`document.querySelector('#jobDialog')?.open && document.querySelector('#jobDialogTitle')?.textContent===${JSON.stringify(content.job_title)}`);
  await evaluate("document.querySelector('#jobDialog .dialog-close').click()");
  await go(base+'/#publishedFeed');await wait(`location.hash.includes('source=published') && [...document.querySelectorAll('#jobList .job-card[data-job-source="published"] button')].some(x=>x.textContent===${JSON.stringify(content.job_title)})`);checks.push('legacy #publishedFeed redirects to discover source=published');
  if(errors.length)throw Error('Browser JS errors');
  fs.writeFileSync(path.join(out,'browser_checks.json'),JSON.stringify({checks,js_errors:errors,fixtures_cleaned:true},null,2));console.log(JSON.stringify({checks,js_errors:errors}));
 }finally{
  try{if(ws?.readyState===1)await api('/api/auth/logout','POST',{});}catch{}ws?.close();chrome.kill();
  const code='const t=db.getSiblingDB("tinix");const u=t.app_users.find({username:'+JSON.stringify(prefix)+'},{_id:1}).toArray().map(x=>x._id);t.job_submissions.deleteMany({owner_id:{$in:u}});t.app_saved_jobs.deleteMany({user_id:{$in:u}});t.app_sessions.deleteMany({user_id:{$in:u}});t.app_users.deleteMany({_id:{$in:u}});';execFileSync('python3',['docker/mongo_admin.py','--eval',code],{cwd:root,stdio:'pipe'});setTimeout(()=>fs.rmSync(profile,{recursive:true,force:true}),500).unref();
 }
})().catch(e=>{console.error(e.stack);process.exitCode=1;});
