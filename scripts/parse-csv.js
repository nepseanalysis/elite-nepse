function parseCSV(text) {
  const rows = [];
  const pattern = /(?:^|,)(?:"((?:[^"]|"")*)"|([^",]*))/g;
  // Financial report rows are one record per line. Quoted fields may contain commas.
  for (const line of text.replace(/^\uFEFF/, '').trim().split(/\r?\n/)) {
    if (!line.trim()) continue;
    const cells = [];
    let offset = 0;
    for (const match of line.matchAll(pattern)) {
      if (match.index !== offset) throw Error('Invalid CSV quoting.');
      cells.push(match[1] === undefined ? match[2] : match[1].replaceAll('""','"'));
      offset += match[0].length;
    }
    if (offset !== line.length) throw Error('Invalid CSV row.');
    rows.push(cells);
  }
  return rows;
}
