const { chromium }=require('playwright');
const assert=require('node:assert/strict');
(async()=>{
 const browser=await chromium.launch({headless:true});
 try{
 for(const viewport of [{width:1440,height:900},{width:390,height:844}]){
 const page=await browser.newPage({viewport,isMobile:viewport.width<500,hasTouch:viewport.width<500});
 const errors=[];page.on('pageerror',e=>errors.push(e.message));
 await page.goto('http://127.0.0.1:8765/index.html',{waitUntil:'domcontentloaded'});
 const tabs=await page.locator('nav .tab').evaluateAll(xs=>xs.map(x=>x.dataset.tab));
 assert.equal(tabs.length,14);
 for(const tab of tabs){
 if(viewport.width<500)await page.locator('#v12NavSelect').selectOption(tab);
 else await page.locator('nav .tab[data-tab="'+tab+'"]').click();
 assert.equal(await page.locator('#tab-'+tab).evaluate(x=>x.classList.contains('hidden')),false,tab);
 }
 if(viewport.width<500)await page.locator('#v12NavSelect').selectOption('detail');
 else await page.locator('nav .tab[data-tab="detail"]').click();
 const toggles=page.locator('#v11Toggles');
 const before=await toggles.evaluate(x=>x.hidden);
 await page.locator('#chartIndicators').click();
 assert.notEqual(await toggles.evaluate(x=>x.hidden),before);
 assert.ok(await page.locator('#v11Canvas').isVisible());
 assert.deepEqual(errors,[],'Uncaught browser errors');
 console.log('Browser navigation and chart controls passed',viewport);
 await page.close();
 }
 }finally{await browser.close()}
})().catch(e=>{console.error(e);process.exitCode=1});
