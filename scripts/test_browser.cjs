const { chromium }=require('playwright');
const assert=require('node:assert/strict');
const {readFile}=require('node:fs/promises');
(async()=>{
 const browser=await chromium.launch({headless:true});
 try{
 for(const viewport of [{width:1440,height:900},{width:390,height:844}]){
 const page=await browser.newPage({viewport,isMobile:viewport.width<500,hasTouch:viewport.width<500});
 const errors=[];page.on('pageerror',e=>errors.push(e.message));
 await page.route('**/docs/api/latest.json', route => route.abort());
 await page.goto('http://127.0.0.1:8765/index.html',{waitUntil:'domcontentloaded'});
 await page.waitForFunction(()=>document.querySelector('#lastUpdate').textContent.includes('Saved snapshot'));
 assert.match(await page.locator('#lastUpdate').textContent(),/external feed unavailable.*\d{4}-\d{2}-\d{2}/);
 assert.ok(await page.locator('#stockTable tr').count()>0);
 assert.equal(await page.evaluate(()=>window.v12SnapshotAudit.verified),false);
 await page.waitForFunction(()=>document.querySelector('#eodStatus').textContent.includes('OFFLINE'));
 await page.unroute('**/docs/api/latest.json');
 const groups={
  market:['market'], detail:['detail','wave'], brokers:['brokers','favourite','smart','corner'],
  signals:['signals'], fundamental:['fundamental','evidence'], news:['news'],
  portfolio:['portfolio'], performance:['performance','tools']
 };
 const modules=page.locator('#v12Modules button');
 assert.deepEqual(await modules.evaluateAll(buttons=>buttons.map(button=>button.dataset.module)),Object.keys(groups));
 async function openTab(module, tab=module){
  const button=page.locator('#v12Modules [data-module="'+module+'"]');
  await button.click();
  if(tab!==module)await page.locator('#v12Tools [data-tab="'+tab+'"]').click();
  assert.equal(await button.getAttribute('aria-current'),'page');
  assert.equal(await page.locator('#tab-'+tab).evaluate(panel=>panel.classList.contains('hidden')),false,tab);
 }
 await page.waitForFunction(()=>document.querySelector('#overviewIndexDate').textContent.includes('Third-party archive'));
 assert.match(await page.locator('#overviewIndex').textContent(),/[0-9]/);
 await page.waitForFunction(()=>document.querySelector('#overviewBreadth').textContent.includes(' down'));
 assert.match(await page.locator('#overviewBreadthDate').textContent(),/unchanged/);
 for(const [module,tabs] of Object.entries(groups))for(const tab of tabs)await openTab(module,tab);
 await openTab('signals');
 assert.match(await page.locator('#tab-signals').textContent(),/Trading signals are disabled/);
 assert.equal(await page.getByRole('button',{name:'Generate Signals'}).count(),0);
 await openTab('market');
 await page.getByRole('button',{name:'Upload Floorsheet CSV'}).click();
 assert.equal(await page.locator('#manualFloorsheetFiles').evaluate(input=>document.activeElement===input),true);
 async function downloadText(name,filename){
  const [download]=await Promise.all([
   page.waitForEvent('download'),
   page.getByRole('button',{name}).click(),
  ]);
  assert.equal(download.suggestedFilename(),filename);
  return readFile(await download.path(),'utf8');
 }
 assert.equal(await downloadText('Download CSV template','nepse-floorsheet-template.csv'),
  'date,contract_no,stock_symbol,buyer,seller,quantity,rate,amount\r\n');
 const csvHeader='date,contract_no,stock_symbol,buyer,seller,quantity,rate,amount\n';
 const row1='2026-12-02,2026120201,TEST,41,16,2,100.05,200.10\n';
 const row2='2026-12-02,2026120202,OTHER,16,16,1,15.50,15.50\n';
 const upload=page.locator('#manualFloorsheetFiles');
 const submit=page.getByRole('button',{name:'Analyse files'});
 const uploadCsv=(name,rows)=>({name,mimeType:'text/csv',buffer:Buffer.from(csvHeader+rows)});
 await upload.setInputFiles(uploadCsv('valid.csv',row1+row2));
 await submit.click();
 await page.waitForFunction(()=>document.querySelector('#manualFloorsheetStatus').textContent.includes('2 contracts'));
 assert.match(await page.locator('#manualFloorsheetRows').textContent(),/215\.60/);
 const broker=page.locator('#manualFloorsheetBroker');
 const buyShares=page.getByRole('columnheader',{name:'Buy shares',exact:true});
 assert.equal(await buyShares.isVisible(),false);
 await broker.selectOption('16');
 assert.equal(await buyShares.isVisible(),true);
 assert.deepEqual(await page.locator('#manualFloorsheetRows td').allTextContents(),
  ['2026-12-02','2','3','215.60','1','3','-2']);
 await broker.selectOption('41');
 assert.deepEqual(await page.locator('#manualFloorsheetRows td').allTextContents(),
  ['2026-12-02','1','2','200.10','2','0','2']);
 await page.locator('#manualFloorsheetSymbol').selectOption('OTHER');
 assert.deepEqual(await page.locator('#manualFloorsheetRows td').allTextContents(),
  ['2026-12-02','—','—','—','—','—','—']);
 await page.locator('#manualFloorsheetSymbol').selectOption('TEST');
 assert.match(await page.locator('#manualFloorsheetRows').textContent(),/200\.10/);
 assert.equal(await downloadText('Download analysis CSV','nepse-floorsheet-analysis.csv'),
  'date,stock_symbol,contract_count,quantity,turnover_npr,verification_status,broker_id,buy_quantity,sell_quantity,net_quantity\r\n' +
  '2026-12-02,TEST,1,2,200.10,uploaded_rows_unverified,41,2,0,2\r\n');
 await broker.selectOption('');
 assert.equal(await buyShares.isVisible(),false);
 await upload.setInputFiles([uploadCsv('first.csv',row1),uploadCsv('duplicate.csv',row1)]);
 await submit.click();
 await page.waitForFunction(()=>document.querySelector('#manualFloorsheetStatus').textContent.includes('Duplicate contract'));
 assert.equal(await page.locator('#manualFloorsheetResults').isVisible(),false);
 await upload.setInputFiles(uploadCsv('wrong-amount.csv',row1.replace('200.10','200.00')));
 await submit.click();
 await page.waitForFunction(()=>document.querySelector('#manualFloorsheetStatus').textContent.includes('Invalid trade'));
 assert.equal(await page.locator('#manualFloorsheetResults').isVisible(),false);
 await openTab('detail');
 const toggles=page.locator('#v11Toggles');
 const before=await toggles.evaluate(x=>x.hidden);
 await page.locator('#chartIndicators').click();
 assert.notEqual(await toggles.evaluate(x=>x.hidden),before);
 assert.ok(await page.locator('#v11Canvas').isVisible());
 // Functional acceptance with explicitly synthetic fixtures.
 await openTab('performance','tools');
 const form=page.locator('#v12PlanForm');
 for(const [name,value] of Object.entries({capital:'100000',entry:'500',stop:'480',risk:'1',fee:'0'}))await form.locator('[name="'+name+'"]').fill(value);
 await form.locator('[name="target"]').selectOption('5');
 await form.locator('button[type="submit"]').click();
 const result=page.locator('#v12PlanResult');
 assert.match(await result.textContent(),/Shares: 50.*Target: NPR 525.00.*Estimated loss: NPR 1000.00.*1250.00/);
 await form.locator('[name="fee"]').fill('1');
 assert.equal(await result.textContent(),'');
 await form.locator('button[type="submit"]').click();
 assert.match(await result.textContent(),/Shares: 33.*Capital used: NPR 16665.00.*Estimated loss: NPR 983.40.*486.75/);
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
 await openTab('portfolio');
 await page.locator('#pfSymbol').fill('V12TESTUNKNOWN');
 await page.locator('#pfQty').fill('10');
 await page.locator('#pfCost').fill('500');
 await page.locator('#tab-portfolio button').filter({hasText:'Add'}).click();
 assert.match(await page.locator('#portfolioTable').textContent(),/Price unavailable/);
 assert.match(await page.locator('#portfolioTable tfoot').textContent(),/Unavailable/);
 await page.route('**/docs/api/latest.json', route => route.abort());
 await page.reload({waitUntil:'domcontentloaded'});
 await openTab('portfolio');
 await page.locator('#portfolioTable').getByText('V12TESTUNKNOWN',{exact:true}).waitFor();
 assert.match(await page.locator('#portfolioTable').textContent(),/Price unavailable/);
 await page.unroute('**/docs/api/latest.json');
 await page.locator('#portfolioTable tr').filter({hasText:'V12TESTUNKNOWN'}).getByRole('button',{name:'Remove'}).click();
 assert.match(await page.locator('#portfolioTable').textContent(),/No holdings yet/);
 await openTab('detail');
 const range=page.locator('#v11Range');
 await range.selectOption('120');
 await page.locator('#v12ZoomIn').click();
 assert.equal(await range.inputValue(),'60');
 await page.locator('#v12ZoomOut').click();
 assert.equal(await range.inputValue(),'120');
 console.log('Portfolio persistence, missing price safety and zoom controls passed',viewport);
 await page.locator('#v12Language').selectOption('ne');
 assert.equal(await page.locator('html').getAttribute('lang'),'ne');
 assert.equal(await page.locator('nav [data-tab="market"]').textContent(),'बजार अवलोकन');
 assert.equal(await page.locator('#v12Modules [data-module="market"]').textContent(),'बजार अवलोकन');
 await page.reload({waitUntil:'domcontentloaded'});
 assert.equal(await page.locator('#v12Language').inputValue(),'ne');
 await page.locator('#v12Language').selectOption('en');
 assert.equal(await page.locator('#v12Modules [data-module="market"]').textContent(),'Market Overview');
 const news=await page.evaluate(()=>{const item=(n,title='NEPSE market',url='https://example.com/'+n)=>({title,url,date:new Date(Date.now()-n*86400000).toISOString()});const rows=[item(1),item(29),item(31),item(364),item(366),item(-1),item(2,'Nifty India'),item(3,'NEPSE','http://example.com/3'),item(1)];return [nepalNews(rows).length,nepalNews(rows,30).length]});
 assert.deepEqual(news,[4,2]);
 console.log('Language persistence and news age filters passed',viewport);
 assert.deepEqual(errors,[],'Uncaught browser errors');
 console.log('Browser navigation and chart controls passed',viewport);
 await page.close();
 }
 }finally{await browser.close()}
})().catch(e=>{console.error(e);process.exitCode=1});
