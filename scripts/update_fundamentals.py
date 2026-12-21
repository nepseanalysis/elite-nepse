"""Build the sector financial snapshot from Nepse Alpha's comparison page."""
import argparse
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime
from html.parser import HTMLParser
import json
import math
from pathlib import Path
import subprocess
from urllib.parse import quote, urlencode

SOURCE = "https://nepsealpha.com/financials-comparision"
API = "https://nepsealpha.com/financials-screener/ajax"
OUTPUT = Path("data/sector-fundamentals.json")
SECTORS = (
    "Commercial Banks", "Development Banks", "Finance", "Hotels", "Hydro Power",
    "Investment", "Life Insurance", "Manufacturing And Processing", "Microfinance",
    "Non Life Insurance", "Others", "Tradings",
)


class ComparisonPage(HTMLParser):
    def __init__(self):
        super().__init__()
        self.props = None

    def handle_starttag(self, tag, attributes):
        payload = dict(attributes).get("data-page")
        if payload:
            self.props = json.loads(payload)["props"]


def get(url):
    return subprocess.check_output([
        "curl", "--fail", "--silent", "--show-error", "--location", "--max-time", "25",
        "--retry", "2", "--retry-delay", "2", "-H", "Accept: application/json, text/html",
        "-H", "X-Requested-With: XMLHttpRequest", url,
    ], text=True)


def fetch_pair(sector, symbols, fiscal_year, quarter):
    a, b = symbols[0], symbols[-1]
    query = urlencode({
        "sector": sector, "symbol_a": a, "symbol_b": b,
        "quarter_a": quarter, "quarter_b": quarter,
        "fiscal_year_a": fiscal_year, "fiscal_year_b": fiscal_year,
    }, quote_via=quote)
    result = json.loads(get(f"{API}?{query}"))["comparision"]
    return [result[key] for key in "ab"[:len(symbols)]]


def normalize_report(symbol, name, rows, fiscal_year, quarter):
    fields = {}
    for row in rows:
        value = row["value"]
        if (row["symbol"] == symbol and row["fiscal_year_value"] == fiscal_year
                and row["quarter"] == quarter and type(value) in (float, int)
                and math.isfinite(value)):
            fields[row["particulars"]] = value
    assets, equity = fields.get("TotalAssets"), fields.get("TotalEquity")
    profit, eps = fields.get("NetProfit"), fields.get("EPS")
    if assets is None or assets <= 0 or equity is None or profit is None or eps is None:
        return None
    reserves = next((fields[key] for key in ("Reserves", "ReserveAndSurplus", "ReservesAndSurplus")
                     if key in fields), None)
    distributable, capital = fields.get("DistributableProfit"), fields.get("PaidUpCapital")
    return {
        "symbol": symbol, "name": name, "reserves_m": None if reserves is None else reserves / 1000,
        "reserve_ratio": None if reserves is None else 100 * reserves / assets,
        "dividend_capacity": 100 * distributable / capital if distributable is not None and capital and capital > 0 else None,
        "profit_m": profit / 1000, "roa": 100 * profit / assets, "eps": eps,
        "equity_ratio": 100 * equity / assets,
        "roe": 100 * fields["ROE"] if "ROE" in fields else None,
    }


def build_snapshot(reports, fiscal_year, quarter):
    sectors = {}
    for sector in SECTORS:
        companies = []
        for symbol, item in reports[sector].items():
            company = normalize_report(symbol, item["name"], item["report"], fiscal_year, quarter)
            if company is not None:
                companies.append(company)
        if not companies:
            raise ValueError(f"No usable financial reports for {sector}")
        sectors[sector] = sorted(companies, key=lambda company: company["symbol"])
    return {
        "source": SOURCE, "fiscal_year": f"{fiscal_year // 1000:03d}/{fiscal_year % 1000:03d}",
        "quarter": quarter, "sectors": sectors,
    }


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--fiscal-year", type=int)
    parser.add_argument("--quarter", type=int, choices=range(1, 5))
    args = parser.parse_args()
    if (args.fiscal_year is None) != (args.quarter is None):
        parser.error("provide the fiscal year and quarter together")

    page = ComparisonPage()
    page.feed(get(SOURCE))
    if args.fiscal_year is not None:
        fiscal_year, quarter = args.fiscal_year, args.quarter
    else:
        # Use the latest quarter both benchmark reporters have filed.
        periods = ((year["fiscal_year_value"], q)
                   for year in sorted(page.props["allFiscalYear"], key=lambda row: row["fiscal_year_value"], reverse=True)
                   for q in (4, 3, 2, 1))
        for fiscal_year, quarter in periods:
            samples = fetch_pair("Commercial Banks", ("NABIL", "NBL"), fiscal_year, quarter)
            if all(normalize_report(symbol, symbol, rows, fiscal_year, quarter)
                   for symbol, rows in zip(("NABIL", "NBL"), samples, strict=True)):
                break
        else:
            raise ValueError("No comparable reporting quarter found")

    groups = {sector: {} for sector in SECTORS}
    for company in page.props["sectorsArray"]:
        sector = company["sector"]
        if sector in groups:
            groups[sector][company["symbol"]] = company["full_name"]
    jobs = [(sector, symbols[i:i + 2]) for sector, names in groups.items()
            for symbols in [list(names)] for i in range(0, len(symbols), 2)]
    reports = {sector: {} for sector in SECTORS}
    with ThreadPoolExecutor(max_workers=4) as pool:
        futures = [pool.submit(fetch_pair, sector, symbols, fiscal_year, quarter)
                   for sector, symbols in jobs]
        for (sector, symbols), future in zip(jobs, futures, strict=True):
            for symbol, report in zip(symbols, future.result(), strict=True):
                reports[sector][symbol] = {"name": groups[sector][symbol], "report": report}

    snapshot = build_snapshot(reports, fiscal_year, quarter)
    if OUTPUT.exists():
        previous = json.loads(OUTPUT.read_text())
        if {k:v for k,v in previous.items() if k != "updated_at"} == snapshot:
            return
        if (snapshot["fiscal_year"], snapshot["quarter"]) < (previous["fiscal_year"], previous["quarter"]):
            raise ValueError("Refusing to replace the snapshot with older reports")
    snapshot["updated_at"] = datetime.now().astimezone().isoformat(timespec="seconds")
    temp = OUTPUT.with_suffix(".tmp")
    temp.write_text(json.dumps(snapshot, ensure_ascii=False, allow_nan=False, separators=(",", ":")) + "\n")
    temp.replace(OUTPUT)


if __name__ == "__main__":
    main()
