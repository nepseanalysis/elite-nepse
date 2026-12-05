import json
from broker_intelligence import rank_flows
from pathlib import Path
market=json.loads(Path("full-market-report.json").read_text())
broker=json.loads(Path("broker-flow-report.json").read_text())
assert market["as_of"]==broker["sessions"][-1]
assert market["officially_verified"] is False and not market["published_signals"]
assert len(market["research"])==market["universe"]
rankings=rank_flows(broker["flows"])
coverage=broker.get("coverage")
ranking_status="available" if rankings else "withheld: incomplete identity coverage or no net activity"
Path("research/scanner-dashboard.json").write_text(json.dumps(dict(market=market,brokers=broker["flows"],broker_rankings=rankings,broker_ranking_status=ranking_status,broker_sessions=broker["sessions"],broker_coverage=coverage),separators=(",",":"),allow_nan=False))
