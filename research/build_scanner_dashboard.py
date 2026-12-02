import json
from pathlib import Path
market=json.loads(Path("full-market-report.json").read_text())
broker=json.loads(Path("broker-flow-report.json").read_text())
assert market["as_of"]==broker["sessions"][-1]
assert market["officially_verified"] is False and not market["published_signals"]
assert len(market["research"])==market["universe"]
Path("research/scanner-dashboard.json").write_text(json.dumps(dict(market=market,brokers=broker["flows"]),separators=(",",":"),allow_nan=False))
