/* Browser acceptance with existing Chromium and Node's built-in WebSocket. No installs. */
const fs=require('node:fs'),os=require('node:os'),path=require('node:path'),{spawn,execFileSync}=require('node:child_process');
const root=path.resolve(__dirname,'..'),out=path.join(process.env.TINIX_BROWSER_OUTPUT_DIR || path.join(root,'outputs'),'product_industry_groups'),base='http://127.0.0.1:8088';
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
 await wait("document.querySelector('#jobIndustry')?.options.length>2");
 const options=await evaluate("[...document.querySelector('#jobIndustry').options].filter(o=>o.textContent.toLocaleLowerCase('vi').includes('it phần mềm')).map(o=>({value:o.value,text:o.textContent}))");
 if(options.length!==1||!options[0].text.includes('7.367'))throw Error(JSON.stringify(options));
 await evaluate("(()=>{const s=document.querySelector('#jobIndustry');s.value='IT phần mềm';s.dispatchEvent(new Event('change',{bubbles:true}));})()");
 await wait("document.querySelectorAll('#jobList .job-card').length>0");
 await evaluate("document.querySelector('#jobIndustry').closest('.cselect').querySelector('button').click()");
 await screenshot('industry_group_desktop');
 if(errors.length)throw Error(JSON.stringify(errors));fs.writeFileSync(path.join(out,'browser_checks.json'),JSON.stringify({industry_options:options,js_errors:errors},null,2));console.log('BROWSER_INDUSTRY_PASS');
 }finally{ws?.close();chrome.kill();setTimeout(()=>fs.rmSync(profile,{recursive:true,force:true}),500).unref();}
})().catch(e=>{console.error(e.stack);process.exitCode=1;});
