/* Browser acceptance with existing Chromium and Node's built-in WebSocket. No installs. */
const fs=require('node:fs'),os=require('node:os'),path=require('node:path'),{spawn,execFileSync}=require('node:child_process');
const root=path.resolve(__dirname,'..'),out=path.join(process.env.TINIX_BROWSER_OUTPUT_DIR || path.join(root,'outputs'),'canonical_browser'),base='http://127.0.0.1:8088';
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
(async()=>{try {
 let pages;for(let n=0;n<60;n++){try{pages=await(await fetch(`http://127.0.0.1:${port}/json/list`)).json();break;}catch{await sleep(100);}}
 ws=new WebSocket(pages.find(p=>p.type==='page').webSocketDebuggerUrl);await new Promise((r,j)=>{ws.onopen=r;ws.onerror=j;});ws.onmessage=e=>{const m=JSON.parse(e.data);if(m.method==='Runtime.exceptionThrown')errors.push(m.params.exceptionDetails.text);if(m.id&&pending.has(m.id)){const p=pending.get(m.id);clearTimeout(p.timer);pending.delete(m.id);m.error?p.reject(Error(m.error.message)):p.resolve(m.result);}};
 await send('Runtime.enable');await send('Page.enable');await send('Emulation.setDeviceMetricsOverride',{width:1440,height:1000,deviceScaleFactor:1,mobile:false});await go(base);
 await wait("document.querySelector('#jobRepresentativeOnly') && document.querySelectorAll('#jobList .job-card').length>0");
 const label=await evaluate("document.querySelector('#jobRepresentativeOnly').parentElement.textContent");if(!label.includes('Chỉ tin đại diện (478.693)'))throw Error('Missing representative label');
 const scopeNote=await evaluate("document.querySelector('.canonical-filter-note')?.textContent||''");if(!scopeNote.includes('Áp dụng cho kho tin tham khảo'))throw Error('Missing scope note');
 await evaluate("window.__canonicalRequests=[];window.__originalFetch=window.fetch;window.fetch=(u,o)=>{if(String(u).startsWith('/api/jobs?'))window.__canonicalRequests.push(String(u));return window.__originalFetch(u,o)};document.querySelector('#jobRepresentativeOnly').click()");
 await wait("window.__canonicalRequests.some(x=>new URL(x,location.origin).searchParams.get('representative_only')==='true') && !document.querySelector('#jobList .skeleton')");
 await wait("(async()=>{const u=window.__canonicalRequests.at(-1);const p=new URL(u,location.origin).searchParams;if(p.get('source')!=='all')return false;const d=await(await window.__originalFetch(u)).json();return d.items.filter(x=>x.source==='historical').every(x=>x.is_auto_canonical)&&JSON.stringify([...document.querySelectorAll('#jobList .job-card')].map(x=>String(x.dataset.jobId)))===JSON.stringify(d.items.map(x=>String(x.id)))})()");
 await screenshot('representative_desktop');
 await send('Emulation.setDeviceMetricsOverride',{width:390,height:844,deviceScaleFactor:1,mobile:true});
 const geometry=await evaluate("({viewport:innerWidth,content:document.documentElement.scrollWidth})");if(geometry.content>geometry.viewport+1)throw Error('Mobile overflow');await screenshot('representative_mobile');
 await send('Emulation.setDeviceMetricsOverride',{width:1440,height:1000,deviceScaleFactor:1,mobile:false});
 await evaluate("document.querySelector('#jobRepresentativeOnly').click()");
 await wait("new URL(window.__canonicalRequests.at(-1),location.origin).searchParams.get('representative_only')===null");
 await evaluate("const s=document.querySelector('#jobSource');s.value='published';s.dispatchEvent(new Event('change',{bubbles:true}));");
 await wait("document.querySelector('#jobSource')?.value==='published' && document.querySelector('#jobRepresentativeOnly')?.disabled===true && !document.querySelector('#jobEducation')");
 const pubReq=await evaluate("window.__canonicalRequests.filter(x=>new URL(x,location.origin).searchParams.get('source')==='published').at(-1)");
 if(!pubReq||new URL(pubReq,'http://127.0.0.1:8088').searchParams.has('representative_only'))throw Error('Published request must omit representative_only');
 if(errors.length)throw Error(JSON.stringify(errors));fs.writeFileSync(path.join(out,'browser_checks.json'),JSON.stringify({label,scopeNote,filter_request:true,ids_and_flags_match:true,published_disables_rep:true,reset:true,mobile:geometry,js_errors:errors},null,2));console.log('BROWSER_CANONICAL_PASS');
 }finally{ws?.close();chrome.kill();setTimeout(()=>fs.rmSync(profile,{recursive:true,force:true}),500).unref();}
})().catch(e=>{console.error(e.stack);process.exitCode=1;});
