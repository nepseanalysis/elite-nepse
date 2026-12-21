"""Summarize the archived technical chart series for the public sector views."""
import json
import math
from pathlib import Path
import sys

charts = Path(sys.argv[1])
output = Path("data/market-momentum.json")
stocks = {}
for path in sorted(charts.glob("*.json")):
    chart = json.loads(path.read_text())
    bars = chart["bars"]
    if len(bars) < 21 or bars[-1]["date"] != chart["as_of"]:
        continue
    recent = bars[-21:]
    if any(not math.isfinite(bar["close"]) or bar["close"] <= 0 for bar in recent):
        continue
    if len({bar["date"] for bar in recent}) != 21:
        continue
    latest = bars[-1]["close"]
    stocks[chart["symbol"]] = {
        "date": chart["as_of"],
        "change5": round(100 * (latest / bars[-6]["close"] - 1), 4),
        "change20": round(100 * (latest / bars[-21]["close"] - 1), 4),
    }
if not stocks:
    raise SystemExit("No chart history available")
if output.exists():
    previous = json.loads(output.read_text())
    if max(row["date"] for row in stocks.values()) < max(row["date"] for row in previous.values()):
        raise SystemExit("Older chart snapshot rejected")
output.write_text(json.dumps(stocks, separators=(",", ":"), allow_nan=False) + "\n")
