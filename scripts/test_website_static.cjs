const fs = require('node:fs');
const assert = require('node:assert/strict');
const html = fs.readFileSync('index.html', 'utf8');
const scripts = [...html.matchAll(/<script\b([^>]*)>([\s\S]*?)<\/script>/gi)];
assert.ok(scripts.length > 0);
for (const [,attributes,inline] of scripts) {
  const path = attributes.match(/\bsrc="([^"]+)"/)?.[1];
  new Function(path ? fs.readFileSync(path, 'utf8') : inline);
}
const ids = [...html.matchAll(/\bid="([^"]+)"/g)].map(match => match[1]);
assert.equal(new Set(ids).size, ids.length, 'Duplicate HTML IDs');
for (const id of ['rank-sector', 'rank-status', 'sector-rankings', 'fundFile', 'company', 'rows']) {
  assert.ok(ids.includes(id), 'Missing ' + id);
}
const {sectors, quarter, fiscal_year} = JSON.parse(fs.readFileSync('data/sector-fundamentals.json', 'utf8'));
assert.ok(Number.isInteger(quarter) && quarter >= 1 && quarter <= 4);
assert.match(fiscal_year, /^\d{3}\/\d{3}$/);
assert.equal(Object.keys(sectors).length, 12);
for (const companies of Object.values(sectors)) {
  assert.ok(companies.length);
  assert.equal(new Set(companies.map(row => row.symbol)).size, companies.length);
  for (const {symbol,name,eps,profit_m} of companies) {
    assert.ok(symbol && name && Number.isFinite(eps) && Number.isFinite(profit_m));
  }
}
console.log('Fundamental Analysis HTML and all 12 sector snapshots passed.');
