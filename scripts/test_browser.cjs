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
 // Functional acceptance with explicitly synthetic fixtures.
 if(viewport.width<500)await page.locator('#v12NavSelect').selectOption('tools');
 else await page.locator('nav .tab[data-tab="tools"]').click();
 const form=page.locator('#v12PlanForm');
 for(const [name,value] of Object.entries({capital:'100000',entry:'500',stop:'480',risk:'1',fee:'0'}))await form.locator('[name="'+name+'"]').fill(value);
 await form.locator('[name="target"]').selectOption('5');
 await form.locator('button[type="submit"]').click();
 const result=page.locator('#v12PlanResult');
 assert.match(await result.textContent(),/Shares: 50.*Target: NPR 525.00.*Estimated loss: NPR 1000.00.*1250.00/);
 await form.locator('[name="stop"]').fill('510');
 await form.locator('button[type="submit"]').click();
 assert.match(await result.textContent(),/Invalid assumptions/);
 const windows={};
 const row={symbol:'TEST',broker:'58',buy_qty:100,sell_qty:20,net_qty:80,net_buy_days:1,net_sell_days:0,net_value_npr:'8000'};
 for(const n of [1,3,5,10,20,60,120,250])windows[n]={dates:Array.from({length:n},(_,i)=>new Date(Date.UTC(2025,0,i+1)).toISOString().slice(0,10)),flows:[row]};
 const file=page.locator('#v12BrokerFile'),status=page.locator('#v12BrokerStatus');
 await file.setInputFiles({name:'synthetic.json',mimeType:'application/json',buffer:Buffer.from(JSON.stringify({windows}))});
 await page.waitForFunction(()=>document.getElementById('v12BrokerStatus').textContent.includes('UNVERIFIED archive'));
 await page.locator('#v12BrokerSymbol').fill('TEST');
 for(const n of Object.keys(windows)){
 await page.locator('#v12BrokerWindow').selectOption(n);
 assert.equal(await page.locator('#v12BrokerRows tr').count(),0);
 assert.match(await page.locator('#v12BrokerQuality').textContent(),/Rankings disabled: independent historical verification/);
 assert.match(await status.textContent(),/NO TRADE/);
 }
 delete windows[250];
 await file.setInputFiles({name:'partial.json',mimeType:'application/json',buffer:Buffer.from(JSON.stringify({windows}))});
 await page.waitForFunction(()=>document.getElementById('v12BrokerStatus').textContent.includes('Requested window unavailable'));
 assert.equal(await page.locator('#v12BrokerRows tr').count(),0);
 windows[1].flows[0].net_qty=999;
 await file.setInputFiles({name:'invalid.json',mimeType:'application/json',buffer:Buffer.from(JSON.stringify({windows}))});
 await page.waitForFunction(()=>document.getElementById('v12BrokerStatus').textContent.includes('Summary rejected'));
 assert.equal(await page.locator('#v12BrokerRows tr').count(),0);
 console.log('Risk planner and eight unverified broker windows blocked as required',viewport);
 // Portfolio persistence and missing quote safety.
 if(viewport.width<500)await page.locator('#v12NavSelect').selectOption('portfolio');
 else await page.locator('nav .tab[data-tab="portfolio"]').click();
 await page.locator('#pfSymbol').fill('V12TESTUNKNOWN');
 await page.locator('#pfQty').fill('10');
 await page.locator('#pfCost').fill('500');
 await page.locator('#tab-portfolio button').filter({hasText:'Add'}).click();
 assert.match(await page.locator('#portfolioTable').textContent(),/Price unavailable/);
 assert.match(await page.locator('#portfolioTable tfoot').textContent(),/Unavailable/);
 await page.route('**/docs/api/latest.json', route => route.abort());
 await page.reload({waitUntil:'domcontentloaded'});
 if(viewport.width<500)await page.locator('#v12NavSelect').selectOption('portfolio');
 else await page.locator('nav .tab[data-tab="portfolio"]').click();
 await page.locator('#portfolioTable').getByText('V12TESTUNKNOWN',{exact:true}).waitFor();
 assert.match(await page.locator('#portfolioTable').textContent(),/Price unavailable/);
 await page.unroute('**/docs/api/latest.json');
 await page.locator('#portfolioTable tr').filter({hasText:'V12TESTUNKNOWN'}).getByRole('button',{name:'Remove'}).click();
 assert.match(await page.locator('#portfolioTable').textContent(),/No holdings yet/);
 if(viewport.width<500)await page.locator('#v12NavSelect').selectOption('detail');
 else await page.locator('nav .tab[data-tab="detail"]').click();
 const range=page.locator('#v11Range');
 await range.selectOption('120');
 await page.locator('#v12ZoomIn').click();
 assert.equal(await range.inputValue(),'60');
 await page.locator('#v12ZoomOut').click();
 assert.equal(await range.inputValue(),'120');
 console.log('Portfolio persistence, missing price safety and zoom controls passed',viewport);
 await page.locator('#v12Language').selectOption('ne');
 assert.equal(await page.locator('html').getAttribute('lang'),'ne');
 assert.equal(await page.locator('nav [data-tab="market"]').textContent(),'बजार');
 assert.equal(await page.locator('#v12NavSelect option[value="market"]').textContent(),'बजार');
 await page.reload({waitUntil:'domcontentloaded'});
 assert.equal(await page.locator('#v12Language').inputValue(),'ne');
 await page.locator('#v12Language').selectOption('en');
 assert.equal(await page.locator('nav [data-tab="market"]').textContent(),'Market');
 const news=await page.evaluate(()=>{const item=(n,title='NEPSE market',url='https://example.com/'+n)=>({title,url,date:new Date(Date.now()-n*86400000).toISOString()});const rows=[item(1),item(29),item(31),item(364),item(366),item(-1),item(2,'Nifty India'),item(3,'NEPSE','http://example.com/3'),item(1)];return [nepalNews(rows).length,nepalNews(rows,30).length]});
 assert.deepEqual(news,[4,2]);
 console.log('Language persistence and news age filters passed',viewport);
 assert.deepEqual(errors,[],'Uncaught browser errors');
 console.log('Browser navigation and chart controls passed',viewport);
 await page.close();
 }
 }finally{await browser.close()}
})().catch(e=>{console.error(e);process.exitCode=1});
