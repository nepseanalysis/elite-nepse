(() => {
  const select = document.getElementById('rank-sector');
  const status = document.getElementById('rank-status');
  const body = document.getElementById('sector-rankings');
  const metrics = [
    ['reserve_ratio', 15], ['dividend_capacity', 15], ['roa', 15],
    ['eps', 15], ['roe', 15], ['equity_ratio', 15], ['priceChange', 10],
  ];
  const format = (value, suffix = '') => Number.isFinite(value)
    ? value.toLocaleString('en', {minimumFractionDigits: 2, maximumFractionDigits: 2}) + suffix
    : '—';

  async function read(path) {
    const response = await fetch(path, {cache: 'no-cache'});
    if (!response.ok) throw Error(path + ' returned HTTP ' + response.status);
    return response.json();
  }

  function latestSession(prices) {
    const days = new Map();
    for (const quote of Object.values(prices)) {
      if (/^\d{4}-\d{2}-\d{2}$/.test(quote?.date) && Number(quote.ltp) > 0) {
        days.set(quote.date, (days.get(quote.date) ?? 0) + 1);
      }
    }
    // Isolated updates can precede the market-wide close in the archive.
    return [...days].sort(([a, countA], [b, countB]) => countB - countA || b.localeCompare(a))[0]?.[0];
  }

  function rank(companies, prices, session) {
    const rows = companies.map(company => {
      const quote = prices[company.symbol];
      const change = quote?.percent_change;
      const priceChange = session && quote?.date === session && Number(quote.ltp) > 0 &&
        change !== '' && change != null && Number.isFinite(Number(change)) ? Number(change) : null;
      return {...company, priceChange, score: 0};
    });
    let weightSum = 0;
    for (const [key, weight] of metrics) {
      const peers = rows.filter(row => Number.isFinite(row[key])).sort((a, b) => a[key] - b[key]);
      if (peers.length < 2) continue;
      weightSum += weight;
      for (let first = 0; first < peers.length;) {
        let end = first + 1;
        while (end < peers.length && peers[end][key] === peers[first][key]) end++;
        const percentile = (first + end - 1) / (2 * (peers.length - 1));
        for (let i = first; i < end; i++) peers[i].score += weight * percentile;
        first = end;
      }
    }
    for (const row of rows) row.score = weightSum ? 100 * row.score / weightSum : null;
    return rows.sort((a, b) => b.score - a.score || a.symbol.localeCompare(b.symbol)).slice(0, 10);
  }

  function render(snapshot, prices) {
    const companies = snapshot.sectors[select.value];
    const session = latestSession(prices);
    body.replaceChildren();
    for (const [index, row] of rank(companies, prices, session).entries()) {
      const tr = body.insertRow();
      tr.insertCell().textContent = index + 1;
      const company = document.createElement('th');
      company.scope = 'row';
      company.textContent = row.name;
      const symbol = document.createElement('small');
      symbol.textContent = row.symbol;
      company.append(symbol);
      tr.append(company);
      const cells = [
        format(row.score), format(row.reserves_m), format(row.reserve_ratio, '%'),
        format(row.dividend_capacity, '%'), format(row.profit_m), format(row.eps),
        format(row.roa, '%'), format(row.roe, '%'), format(row.equity_ratio, '%'),
        format(row.priceChange, '%'),
      ];
      for (const text of cells) tr.insertCell().textContent = text;
      if (row.priceChange > 0) tr.lastElementChild.classList.add('positive');
      if (row.priceChange < 0) tr.lastElementChild.classList.add('negative');
    }
    const counts = companies.length >= 10
      ? 'Top 10 of ' + companies.length + ' companies with usable reports'
      : companies.length + ' companies with usable reports';
    status.textContent = counts + ' · Q' + snapshot.quarter + ' FY ' + snapshot.fiscal_year +
      ' · ' + (session ? 'Market close ' + session : 'Closing prices unavailable');
  }

  async function load() {
    try {
      const [snapshot, prices] = await Promise.all([
        read('data/sector-fundamentals.json'),
        read('data/latest.json').catch(() => ({})),
      ]);
      const sectors = Object.keys(snapshot.sectors);
      select.replaceChildren(...sectors.map(name => new Option(name, name)));
      select.disabled = false;
      select.addEventListener('change', () => render(snapshot, prices));
      render(snapshot, prices);
    } catch {
      status.textContent = 'The sector ranking could not load. You can still enter company financials below.';
    }
  }

  load();
})();
