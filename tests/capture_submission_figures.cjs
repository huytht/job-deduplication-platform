/* Browser acceptance with existing Chromium and Node's built-in WebSocket. No installs. */
const fs=require('node:fs'),os=require('node:os'),path=require('node:path'),{spawn,execFileSync}=require('node:child_process');
const root=path.resolve(__dirname,'..'),out=path.join(root,'outputs/submission_review'),base='http://127.0.0.1:8088';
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
async function openPage(url) {
 await send('Page.navigate',{url:'about:blank'});await sleep(100);
 await send('Page.navigate',{url});await wait('document.readyState === "complete" && !!window.TinixWorkflow && !!window.TinixDashboard');
}
async function shot(name, selector){
 let params={format:'png',captureBeyondViewport:true,clip:await evaluate('({x:0,y:scrollY,width:innerWidth,height:innerHeight,scale:1})')};
 if(selector){const rect=await evaluate(`(()=>{const e=document.querySelector(${JSON.stringify(selector)});const r=e.getBoundingClientRect();return {x:r.left+scrollX,y:r.top+scrollY,width:r.width,height:Math.min(r.height,1050),scale:1};})()`);params.clip=rect;}
 const r=await send('Page.captureScreenshot',params);fs.writeFileSync(path.join(root,'outputs/report_figures',name+'.png'),Buffer.from(r.data,'base64'));
}
(async()=>{try {
 let pages;for(let n=0;n<60;n++){try{pages=await(await fetch(`http://127.0.0.1:${port}/json/list`)).json();break;}catch{await sleep(100);}}
 ws=new WebSocket(pages.find(p=>p.type==='page').webSocketDebuggerUrl);await new Promise((r,j)=>{ws.onopen=r;ws.onerror=j;});ws.onmessage=e=>{const m=JSON.parse(e.data);if(m.method==='Runtime.exceptionThrown')errors.push(m.params.exceptionDetails.text);if(m.id&&pending.has(m.id)){const p=pending.get(m.id);clearTimeout(p.timer);pending.delete(m.id);m.error?p.reject(Error(m.error.message)):p.resolve(m.result);}};
 await send('Runtime.enable');await send('Page.enable');await send('Emulation.setDeviceMetricsOverride',{width:1366,height:960,deviceScaleFactor:1,mobile:false});
 await openPage(base);await wait("document.querySelectorAll('#jobList .job-card').length>0 && !!document.querySelector('#jobSalary')");await shot('ui_discovery_final');await evaluate("document.querySelector('#jobQuery').value='java';document.querySelector('#consumerSearchForm').requestSubmit()");await wait("document.querySelectorAll('#jobList .job-card').length>0");await shot('ui_bm25_final');
 await openPage(base+'/#insights');await wait("!!document.querySelector('#insightsIndustryCard') && !!document.querySelector('#insightsSalaryCard')");await sleep(300);await shot('ui_insights_final');await shot('ui_industry_chart_final','#insightsIndustryCard');await shot('ui_salary_chart_final','#insightsSalaryCard');await shot('ui_experience_chart_final','#insightsExperienceCard');checks.push('public insights rendered from live API');
 let r=await api('/api/auth/login','POST',{demo_role:'reviewer'});if(r.status!==200)throw Error('Demo reviewer login failed');await openPage(base+'/#review');await wait("document.querySelector('#reviewQueue .pair-row')");await evaluate("document.querySelector('#reviewQueue .pair-row').click()");await wait("document.querySelector('#reviewDetail .review-detail-heading')");await shot('ui_review_final','#reviewDetail');await api('/api/auth/logout','POST',{});checks.push('review queue and pair from real source, no decisions written');
 await api('/api/auth/login','POST',{demo_role:'viewer'});await openPage(base+'/app#overview');await wait("!!document.querySelector('#overviewPage') && !document.querySelector('#overviewPage .skeleton')");await sleep(200);await shot('ui_personal_empty_final');await api('/api/auth/logout','POST',{});
 if(errors.length)throw Error(JSON.stringify(errors));fs.writeFileSync(path.join(out,'screenshots.json'),JSON.stringify({checks,js_errors:errors,source:'live Chromium DOM; no data mocking or visual alteration',private_overview:'fresh demo account; empty state'},null,2));console.log('REPORT_SCREENSHOTS_PASS');
 }finally{try{if(ws?.readyState===1)await api('/api/auth/logout','POST',{});}catch{}ws?.close();chrome.kill();setTimeout(()=>fs.rmSync(profile,{recursive:true,force:true}),500).unref();}
})().catch(e=>{console.error(e.stack);process.exitCode=1;});
