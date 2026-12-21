const assert = require('node:assert/strict');
const {readFileSync} = require('node:fs');
const {chromium} = require('playwright');
const snapshot = JSON.parse(readFileSync('data/sector-fundamentals.json', 'utf8'));

async function checkPage(page) {
  const errors = [];
  page.on('pageerror', error => errors.push(error.message));
  await page.goto('http://127.0.0.1:8765/index.html');
  assert.match(await page.title(), /NEPSE Fundamental Analysis V12\.0/);
  const sectors = page.locator('#rank-sector');
  await page.waitForFunction(() => !document.getElementById('rank-sector').disabled);
  assert.equal(await sectors.locator('option').count(), 12);

  for (const [sector, companies] of Object.entries(snapshot.sectors)) {
    await sectors.selectOption(sector);
    const ranks = await page.locator('#sector-rankings tr').evaluateAll(rows =>
      rows.map(row => [...row.cells].map(cell => cell.innerText)));
    assert.equal(ranks.length, Math.min(10, companies.length), sector);
    for (const [index, [rank, company, score]] of ranks.entries()) {
      assert.equal(rank, String(index + 1));
      assert.ok(companies.some(({name,symbol}) => company === name + '\n' + symbol));
      if (index) assert.ok(Number(score) <= Number(ranks[index - 1][2]), sector);
    }
  }

  await page.getByRole('link', {name:'Open Sector Market Research'}).click();
  await page.waitForURL('**/market-research.html');
  assert.match(await page.title(), /Sector Market Research/);
  await page.waitForFunction(() => !document.getElementById('market-sector').disabled);
  const market = page.locator('#market-view');
  for (const [mode, heading] of [['performance','Close change'], ['active','Turnover (NPR)'],
    ['swing','5-session return'], ['pressure','Close in range']]) {
    await market.selectOption(mode);
    assert.match(await page.locator('#market-head').innerText(), new RegExp(heading.replace(/[()]/g, '.')));
  }
  await market.selectOption('broker');
  const sample = 'date,contract_no,stock_symbol,buyer,seller,quantity,amount\n' +
    '2026-12-09,20261209001,NABIL,58,41,10,2000\n' +
    '2026-12-09,20261209002,NABIL,41,58,5,1200\n';
  await page.locator('#market-floorsheet').setInputFiles({
    name:'floorsheet.csv', mimeType:'text/csv', buffer:Buffer.from(sample),
  });
  await page.waitForFunction(() => !document.getElementById('market-broker').disabled);
  await page.locator('#market-broker').selectOption('58');
  assert.match(await page.locator('#market-rows').innerText(), /NABIL.*2,000\.00.*1,200\.00.*800\.00/s);
  assert.match(await page.locator('#market-status').innerText(), /Uploaded research/);

  await page.getByRole('link', {name:'Back to Fundamentals'}).click();
  await page.waitForURL('**/index.html');
  const today = new Date().toISOString().slice(0, 10);
  const csv = 'symbol,sector,report_date,source,price,eps,bvps,roe,growth,dividend_yield\n' +
    'TEST,bank,' + today + ',"Annual, report",120,20,60,15%,12,6\n';
  await page.locator('#fundFile').setInputFiles({
    name: 'reports.csv', mimeType: 'text/csv', buffer: Buffer.from(csv),
  });
  await page.locator('#rows').getByText('TEST / bank', {exact:true}).waitFor();
  assert.match(await page.locator('#rows').innerText(), /6\.00\s+2\.00/);

  await page.getByText('Enter a company manually').click();
  const company = {symbol:'MANUAL', sector:'bank', report_date:today, source:'Report', price:'100', eps:'-5', bvps:'50'};
  for (const [name,value] of Object.entries(company)) {
    await page.locator('#company input[name="' + name + '"]').fill(value);
  }
  await page.getByRole('button', {name:'Add company'}).click();
  await page.locator('#search').fill('MANUAL');
  assert.match(await page.locator('#rows').innerText(), /MANUAL.*-5\.00.*Insufficient data/s);
  assert.ok(await page.evaluate(() => document.documentElement.scrollWidth <= innerWidth));
  assert.deepEqual(errors, []);
}

(async () => {
  const browser = await chromium.launch();
  try {
    for (const viewport of [{width:1440,height:900}, {width:375,height:844}]) {
      const page = await browser.newPage({viewport});
      await checkPage(page);
      await page.close();
      console.log('Fundamentals browser checks passed at', viewport.width, 'px.');
    }
  } finally {
    await browser.close();
  }
})().catch(error => { console.error(error); process.exitCode = 1; });
