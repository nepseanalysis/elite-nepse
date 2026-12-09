const {test,expect}=require('@playwright/test');
const bundle=require('../research/scanner-dashboard.json');
for(const viewport of [{width:1440,height:900},{width:390,height:844}]){
 test.describe(viewport.width+'px',()=>{
 test.use({viewport});
 test('navigation, real data, filters, broker evidence',async({page})=>{
  await page.goto('http://127.0.0.1:8765/index.html');
  await page.getByRole('link',{name:'Professional Market Scanner'}).click();
  await expect(page).toHaveURL(/scanner\.html$/);
  await expect(page.locator('#summary')).toContainText(bundle.market.as_of);
  await expect(page.locator('#rows tr')).toHaveCount(bundle.market.universe);
  await expect(page.locator('#status')).toContainText('publication disabled');
  await page.locator('#trend').selectOption('bullish research');
  await expect(page.locator('#rows tr')).toHaveCount(bundle.market.research.filter(r=>r.research_bias==='bullish research').length);
  await page.locator('#min').selectOption('85');
  await expect(page.locator('#rows tr')).toHaveCount(bundle.market.research.filter(r=>r.research_bias==='bullish research'&&r.score>=85).length);
  await page.locator('#trend').selectOption('');
  await page.locator('#min').selectOption('0');
  await page.locator('#sort').selectOption('volume');
  const expected=[...bundle.market.research].sort((a,b)=>(b.technical?.relative_volume??-1)-(a.technical?.relative_volume??-1))[0];
  await expect(page.locator('#rows tr').first().locator('button')).toHaveText(expected.symbol);
  const stock=bundle.market.research.find(r=>r.technical&&bundle.brokers.some(b=>b.symbol===r.symbol&&Number(b.net_amount)>0));
  await page.locator('#search').fill(stock.symbol);
  await page.locator('#rows').getByRole('button',{name:stock.symbol,exact:true}).click();
  await expect(page.locator('#detail h2')).toHaveText(stock.symbol);
  await expect(page.locator('#detail')).toContainText('Verified rankings withheld');
  const buyer=bundle.brokers.filter(b=>b.symbol===stock.symbol&&Number(b.net_amount)>0).sort((a,b)=>Number(b.net_amount)-Number(a.net_amount))[0];
  await expect(page.locator('#detail table').first().locator('tr').nth(1).locator('td').first()).toHaveText(String(buyer.broker));
  await expect(page.locator('#detail')).not.toContainText('undefined');
  expect(await page.evaluate(()=>document.documentElement.scrollWidth<=innerWidth+1)).toBeTruthy();
  await page.locator('#search').fill('NO_SUCH_SYMBOL_123');
  await expect(page.locator('#rows tr')).toHaveCount(0);
  await page.getByRole('link',{name:'NEPSE Intelligence Analysis dashboard'}).click();
  await expect(page).toHaveURL(/index\.html$/);
 });
 for (const mode of ['validated', 'incomplete', 'wrong session', 'duplicate rank']) {
  test('broker ranking display: '+mode, async ({page}) => {
   const symbol = bundle.market.research[0].symbol;
   const [first, second] = bundle.broker_sessions;
   const sessions = [first, second, bundle.market.as_of];
   const rows = [
    {symbol, broker:'41', identity_complete:true, direction:'accumulation', rank:1, net_quantity:30, average_buy_price:'115'},
    {symbol, broker:'16', identity_complete:true, direction:'distribution', rank:1, net_quantity:-20, average_sell_price:'117'},
    {symbol, broker:'20', identity_complete:true, direction:'distribution', rank:2, net_quantity:-10, average_sell_price:'111'}
   ];
   if (mode === 'wrong session') sessions[2] = sessions[1];
   if (mode === 'duplicate rank') rows[2].rank = 1;
   await page.route('**/research/scanner-dashboard.json', route => route.fulfill({json:{
    ...bundle, broker_rankings:rows, broker_ranking_status:'available',
    broker_sessions:sessions, broker_coverage:{identity_complete:mode !== 'incomplete'}
   }}));
   await page.goto('http://127.0.0.1:8765/scanner.html');
   await page.locator('#rows').getByRole('button',{name:symbol,exact:true}).click();
   const detail = page.locator('#detail');
   const ranking = detail.getByRole('heading',{name:/Identity-validated net activity rankings/});
   if (mode === 'validated') {
    await expect(ranking).toBeVisible();
    const table = detail.getByRole('table').first();
    await expect(table.getByRole('row')).toHaveCount(4);
    await expect(table.getByRole('cell',{name:'115',exact:true})).toBeVisible();
    await expect(table.getByRole('cell',{name:'117',exact:true})).toBeVisible();
    await expect(detail).toContainText('Official verification pending');
   } else {
    await expect(ranking).toHaveCount(0);
    await expect(detail).toContainText('Verified rankings withheld');
   }
  });
 }
 for(const mode of ['404','malformed','unsafe'])test('fails closed '+mode,async({page})=>{
  await page.route('**/research/scanner-dashboard.json',route=>route.fulfill(mode==='404'?{status:404,body:''}:mode==='malformed'?{status:200,body:'not json'}:{json:{market:{...bundle.market,officially_verified:true},brokers:[]}}));
  await page.goto('http://127.0.0.1:8765/scanner.html');
  await expect(page.locator('#summary')).toContainText('Scanner unavailable');
  await expect(page.locator('#rows tr')).toHaveCount(0);
 });
 });
}
