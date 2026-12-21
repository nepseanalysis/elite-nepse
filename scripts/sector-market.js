(() => {
  const element = id => document.getElementById(id);
  const sector = element('market-sector');
  const view = element('market-view');
  const broker = element('market-broker');
  const file = element('market-floorsheet');
  const status = element('market-status');
  const number = (value, digits = 2) => Number.isFinite(value)
    ? value.toLocaleString('en', {minimumFractionDigits:digits, maximumFractionDigits:digits})
    : '—';
  const percent = value => Number.isFinite(value) ? number(value) + '%' : '—';
  const parseNumber = value => value == null || String(value).trim() === '' ? NaN : Number(value);
  const cash = cents => {
    const abs = cents < 0n ? -cents : cents;
    return (cents < 0n ? '−' : '') + (abs / 100n).toLocaleString('en') + '.' + String(abs % 100n).padStart(2, '0');
  };
  let sectors = {};
  let prices = {};
  let momentum = {};
  let flows = new Map();
  let importedDates = [];
  let importStatus = '';

  async function load(path) {
    const response = await fetch(path, {cache:'no-cache'});
    if (!response.ok) throw Error(path);
    return response.json();
  }

  function dominantDate(rows) {
    const counts = new Map();
    for (const row of rows) {
      if (/^\d{4}-\d{2}-\d{2}$/.test(row?.date)) counts.set(row.date, (counts.get(row.date) ?? 0) + 1);
    }
    return [...counts].sort(([a, countA], [b, countB]) => countB - countA || b.localeCompare(a))[0]?.[0];
  }

  function renderTable(labels, rows) {
    const head = element('market-head');
    const body = element('market-rows');
    head.replaceChildren();
    body.replaceChildren();
    const headers = head.insertRow();
    for (const label of ['Rank', 'Stock', ...labels]) {
      const th = document.createElement('th');
      th.scope = 'col';
      th.textContent = label;
      headers.append(th);
    }
    for (const [index, [company, ...values]] of rows.slice(0, 10).entries()) {
      const tr = body.insertRow();
      tr.insertCell().textContent = index + 1;
      const th = document.createElement('th');
      th.scope = 'row';
      th.textContent = company.name;
      const ticker = document.createElement('small');
      ticker.textContent = company.symbol;
      th.append(ticker);
      tr.append(th);
      for (const value of values) tr.insertCell().textContent = value;
    }
    if (!rows.length) {
      const cell = body.insertRow().insertCell();
      cell.colSpan = labels.length + 2;
      cell.textContent = 'No matching stocks.';
    }
  }

  function render() {
    element('broker-controls').hidden = view.value !== 'broker';
    const companies = sectors[sector.value] ?? [];
    const date = dominantDate(Object.values(prices));
    const historyDate = dominantDate(Object.values(momentum));
    const traded = companies.flatMap(company => {
      const quote = prices[company.symbol];
      if (!date || quote?.date !== date || !(parseNumber(quote.ltp) > 0)) return [];
      return [{company, close:parseNumber(quote.ltp), change:parseNumber(quote.percent_change),
        qty:parseNumber(quote.qty), turnover:parseNumber(quote.turnover),
        high:parseNumber(quote.high), low:parseNumber(quote.low)}];
    });
    const dated = date ? 'Close ' + date : 'Closing prices unavailable';

    switch (view.value) {
      case 'broker': {
        const selected = flows.get(broker.value);
        const rows = companies.flatMap(company => {
          const flow = selected?.get(company.symbol);
          return flow && flow.buy > flow.sell ? [{company, ...flow, net:flow.buy - flow.sell}] : [];
        }).sort((a, b) => a.net === b.net ? a.company.symbol.localeCompare(b.company.symbol) : a.net > b.net ? -1 : 1);
        status.textContent = importStatus || (importedDates.length
          ? importedDates.join(', ') + ' · Uploaded research. Ranked by positive net buy value.'
          : 'Upload a floorsheet CSV to see net buying by broker and sector.');
        renderTable(['Buy value (NPR)', 'Sell value (NPR)', 'Net buy value (NPR)', 'Net shares'],
          rows.map(row => [row.company, cash(row.buy), cash(row.sell), cash(row.net), (row.buyQty - row.sellQty).toLocaleString('en')]));
        break;
      }
      case 'swing': {
        const rows = companies.flatMap(company => {
          const item = momentum[company.symbol];
          return historyDate && item?.date === historyDate && item.change5 > 0 && item.change20 > 0
            ? [{company, ...item}] : [];
        }).sort((a, b) => b.change5 - a.change5 || b.change20 - a.change20 || a.company.symbol.localeCompare(b.company.symbol));
        status.textContent = (historyDate ? 'History through ' + historyDate : 'History unavailable') +
          ' · Positive 5- and 20-session returns. Ranked by 5-session return.';
        renderTable(['5-session return', '20-session return'], rows.map(row => [row.company, percent(row.change5), percent(row.change20)]));
        break;
      }
      case 'pressure': {
        const rows = traded.flatMap(row => {
          const position = (row.close - row.low) / (row.high - row.low);
          return row.change > 0 && row.turnover > 0 && row.high > row.low && position >= 0.75 && position <= 1
            ? [{...row, position}] : [];
        }).sort((a, b) => b.turnover - a.turnover || a.company.symbol.localeCompare(b.company.symbol));
        status.textContent = dated + ' · Positive close change and close in the top quarter of the day’s range. Ranked by turnover; actual trade aggressor is unavailable.';
        renderTable(['Close change', 'Close in range', 'Turnover (NPR)'],
          rows.map(row => [row.company, percent(row.change), percent(row.position * 100), number(row.turnover)]));
        break;
      }
      default: {
        const active = view.value === 'active';
        const rows = traded.filter(row => active ? row.turnover > 0 : Number.isFinite(row.change))
          .sort((a, b) => (active ? b.turnover - a.turnover : b.change - a.change) || a.company.symbol.localeCompare(b.company.symbol));
        const gainers = traded.filter(row => row.change > 0).length;
        const losers = traded.filter(row => row.change < 0).length;
        status.textContent = dated + ' · ' + (active ? 'Ranked by turnover.' : gainers + ' advanced · ' + losers + ' declined · Ranked by daily return.');
        renderTable(['Close (NPR)', 'Close change', 'Shares traded', 'Turnover (NPR)'],
          rows.map(row => [row.company, number(row.close), percent(row.change), number(row.qty, 0), number(row.turnover)]));
      }
    }
  }

  function amountInPaisa(value) {
    const clean = value.replaceAll(',', '').trim();
    if (!/^\d+(?:\.\d{1,2})?$/.test(clean)) throw Error('Invalid trade amount.');
    const [rupees, paisa = ''] = clean.split('.');
    return BigInt(rupees) * 100n + BigInt(paisa.padEnd(2, '0'));
  }

  function ingest(text) {
    const [header, ...rows] = parseCSV(text);
    const columns = header?.map(cell => cell.trim().toLowerCase()) ?? [];
    const names = ['date', 'contract_no', 'stock_symbol', 'buyer', 'seller', 'quantity', 'amount'];
    if (names.some(name => columns.filter(column => column === name).length !== 1) || !rows.length) {
      throw Error('Use a floorsheet CSV with date, contract_no, stock_symbol, buyer, seller, quantity and amount.');
    }
    const positions = names.map(name => columns.indexOf(name));
    const next = new Map();
    const dates = new Set();
    const contracts = new Set();
    for (const [index, cells] of rows.entries()) {
      const [day, contract, rawSymbol, buyer, seller, quantity, amount] =
        positions.map(position => cells[position]?.trim() ?? '');
      const symbol = rawSymbol.toUpperCase();
      const parsedDay = Date.parse(day);
      if (cells.length !== columns.length || !/^\d{4}-\d{2}-\d{2}$/.test(day) ||
          !Number.isFinite(parsedDay) || new Date(parsedDay).toISOString().slice(0, 10) !== day ||
          !/^\d{9,}$/.test(contract) || !contract.startsWith(day.replaceAll('-', '')) ||
          !/^[A-Z0-9._/-]{1,24}$/.test(symbol) || ![buyer, seller, quantity].every(value => /^[1-9]\d*$/.test(value))) {
        throw Error('Invalid trade in CSV record ' + (index + 1) + '.');
      }
      if (contracts.has(contract)) throw Error('Duplicate contract ' + contract + '.');
      contracts.add(contract);
      dates.add(day);
      const value = amountInPaisa(amount);
      if (value <= 0n) throw Error('Trade amount must be positive.');
      for (const [id, side] of [[buyer, 'buy'], [seller, 'sell']]) {
        if (!next.has(id)) next.set(id, new Map());
        const stocks = next.get(id);
        if (!stocks.has(symbol)) stocks.set(symbol, {buy:0n, sell:0n, buyQty:0n, sellQty:0n});
        const flow = stocks.get(symbol);
        flow[side] += value;
        flow[side + 'Qty'] += BigInt(quantity);
      }
    }
    return {next, dates:[...dates].sort()};
  }

  file.addEventListener('change', async () => {
    const selected = file.files[0];
    if (!selected) return;
    file.disabled = true;
    try {
      if (selected.size > 30 * 1024 * 1024) throw Error('Choose a CSV under 30 MiB.');
      const result = ingest(await selected.text());
      flows = result.next;
      importedDates = result.dates;
      broker.replaceChildren(...[...flows.keys()].sort((a, b) => a.length - b.length || a.localeCompare(b)).map(id => new Option(id, id)));
      broker.disabled = false;
      importStatus = '';
    } catch (error) {
      importStatus = error.message + (flows.size ? ' Showing the previous valid upload.' : '');
    } finally {
      file.value = '';
      file.disabled = false;
      render();
    }
  });

  async function start() {
    try {
      const [financials, quotes, history] = await Promise.all([
        load('data/sector-fundamentals.json'),
        load('data/latest.json').catch(() => ({})),
        load('data/market-momentum.json').catch(() => ({})),
      ]);
      sectors = financials.sectors;
      prices = quotes;
      momentum = history;
      sector.replaceChildren(...Object.keys(sectors).map(name => new Option(name, name)));
      sector.disabled = false;
      for (const control of [sector, view, broker]) control.addEventListener('change', render);
      render();
    } catch {
      status.textContent = 'Sector market data could not load.';
    }
  }
  start();
})();
