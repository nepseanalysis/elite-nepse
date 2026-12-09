"""Cross-check recovered contracts against ShareHub with curl for research review."""

import argparse
import csv
import json
import re
import subprocess
from collections import defaultdict
from datetime import date
from decimal import Decimal
from pathlib import Path
from urllib.parse import urlencode

SOURCE = "https://sharehubnepal.com/live/api/v2/floorsheet"
TRADE_FIELDS = {
    "buyer": "buyerMemberId",
    "seller": "sellerMemberId",
    "quantity": "contractQuantity",
    "rate": "contractRate",
    "amount_npr": "contractAmount",
}


def fetch_contracts(day, symbol, max_pages):
    contracts = {}
    total = None
    for page in range(1, max_pages + 1):
        query = urlencode(dict(date=day, symbol=symbol, Size=50, page=page))
        response = subprocess.check_output([
            "curl", "--fail", "--silent", "--show-error", "--max-time", "20",
            "-H", "Accept: application/json", f"{SOURCE}?{query}",
        ])
        payload = json.loads(response, parse_float=Decimal)
        if payload["success"] is not True:
            raise ValueError(f"ShareHub request failed for {day} {symbol}")
        batch = payload["data"]
        if total is None:
            total = batch["totalItems"]
        if batch["pageIndex"] != page or batch["totalItems"] != total:
            raise ValueError(f"Inconsistent pagination for {day} {symbol}")
        for row in batch["content"]:
            key = str(row["contractId"])
            if (row["symbol"] != symbol or row["businessDate"][:10] != day
                    or key in contracts or not key.startswith(day.replace("-", ""))):
                raise ValueError(f"Unexpected contract {key} for {day} {symbol}")
            contracts[key] = row
        if batch["hasNext"] is False:
            if len(contracts) != total:
                raise ValueError(f"Incomplete rows for {day} {symbol}")
            return contracts
    raise ValueError(f"Page limit reached for {day} {symbol}")


def cross_check(rows, candidates, max_pages):
    groups = defaultdict(list)
    seen = set()
    for row in rows:
        day, key = row["date"], row["contract_no"]
        if (date.fromisoformat(day).isoformat() != day or not key.isascii()
                or not key.isdigit() or not key.startswith(day.replace("-", "")) or key in seen):
            raise ValueError(f"Invalid or duplicate contract {key}")
        seen.add(key)
        symbol = candidates.get(row["security_id"])
        if symbol is None:
            raise ValueError(f"Missing candidate symbol for ID {row['security_id']}")
        groups[day, symbol].append(row)

    matches = []
    for (day, symbol), group in sorted(groups.items()):
        contracts = fetch_contracts(day, symbol, max_pages)
        for row in group:
            key = row["contract_no"]
            if key not in contracts:
                raise ValueError(f"ShareHub has no matching contract {key} for {day} {symbol}")
            trade = contracts[key]
            for local, remote in TRADE_FIELDS.items():
                if Decimal(row[local]) != Decimal(trade[remote]):
                    raise ValueError(f"Contract {key} differs in {local}")
            matches.append({
                **row,
                "sharehub_symbol": trade["symbol"],
                "sharehub_trade_time": trade["tradeTime"],
                "sharehub_source": SOURCE,
            })
    return matches


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("input", type=Path, help="CSV with recovered contracts and numeric security IDs")
    parser.add_argument("output", type=Path, help="New CSV with matching ShareHub symbols")
    parser.add_argument("--symbol", action="append", required=True, metavar="ID=SYMBOL")
    parser.add_argument("--max-pages", type=int, default=10, help="Maximum pages per date and symbol")
    args = parser.parse_args()
    candidates = {}
    for item in args.symbol:
        id_, _, symbol = item.partition("=")
        if not re.fullmatch(r"[0-9]+", id_) or not re.fullmatch(r"[A-Z0-9/_-]{1,24}", symbol) or id_ in candidates:
            parser.error(f"Invalid or duplicate symbol candidate: {item}")
        candidates[id_] = symbol
    if args.max_pages < 1:
        parser.error("--max-pages must be positive")
    if args.output.exists():
        parser.error(f"Output already exists: {args.output}")
    with args.input.open(newline="", encoding="utf-8-sig") as file:
        rows = list(csv.DictReader(file))
    if not rows:
        parser.error("Input CSV contains no contracts")
    matches = cross_check(rows, candidates, args.max_pages)
    with args.output.open("x", newline="", encoding="utf-8") as file:
        writer = csv.DictWriter(file, fieldnames=list(matches[0]))
        writer.writeheader()
        writer.writerows(matches)
    print(f"Matched {len(matches)} contracts against ShareHub for research review.")


if __name__ == "__main__":
    main()
