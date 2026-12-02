"""Research-only technical and broker feature fusion; never issues orders."""
from v12_smart_money import screen
from v12_market_regime import classify
from v12_technical_features import indicators
def evaluate(rows, flows, benchmark=None):
    # True here permits feature calculation only, not source verification.
    features=screen(rows,flows,verified=True)
    regime=classify(benchmark or [])
    candidate=features.get("research_candidate","NONE")
    if regime["regime"]=="UNKNOWN":
        candidate="NONE"
    elif candidate=="BUY_RESEARCH" and regime["regime"]!="BULLISH":
        candidate="NONE"
    technical=indicators(rows)
    if technical is None:
        candidate="NONE"
    elif candidate=="BUY_RESEARCH" and not (50<=technical["rsi14"]<=70 and technical["macd_histogram"]>0 and technical["close"]<=technical["bollinger_upper"]):
        candidate="NONE"
    elif candidate=="SELL_RESEARCH" and not (technical["rsi14"]<50 and technical["macd_histogram"]<0):
        candidate="NONE"
    return {"technical":technical,"verified":False,"status":"NO TRADE","research_candidate":candidate,
            "features":features,"market_regime":regime,
            "note":"Experimental trend, volume and broker pressure filter; no independent validation."}
