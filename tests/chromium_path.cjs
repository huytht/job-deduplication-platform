const fs=require('node:fs'),os=require('node:os'),path=require('node:path');
function chromiumPath(){
 const specified=process.env.TINIX_CHROMIUM_PATH||process.env.CHROMIUM_PATH;
 if(specified){if(!fs.existsSync(specified))throw Error('Configured Chromium executable is missing');return specified;}
 const candidates=['/usr/bin/chromium','/usr/bin/chromium-browser','/usr/bin/google-chrome'];
 const cache=path.join(os.homedir(),'.cache','ms-playwright');
 if(fs.existsSync(cache))for(const folder of fs.readdirSync(cache).sort().reverse())if(folder.startsWith('chromium-'))for(const sub of ['chrome-linux64/chrome','chrome-linux/chrome'])candidates.push(path.join(cache,folder,sub));
 const found=candidates.find(x=>fs.existsSync(x));if(!found)throw Error('Set TINIX_CHROMIUM_PATH to an installed Chromium executable.');return found;
}
module.exports={chromiumPath};
