"""Research-only technical and broker feature fusion; never issues orders."""
from v12_smart_money import screen
from v12_market_regime import classify
def evaluate(rows, flows, benchmark=None):
    # True here permits feature calculation only, not source verification.
    features=screen(rows,flows,verified=True)
    regime=classify(benchmark or [])
    candidate=features.get("research_candidate","NONE")
    if regime["regime"]=="UNKNOWN":
        candidate="NONE"
    elif candidate=="BUY_RESEARCH" and regime["regime"]!="BULLISH":
        candidate="NONE"
    return {"verified":False,"status":"NO TRADE","research_candidate":candidate,
            "features":features,"market_regime":regime,
            "note":"Experimental trend, volume and broker pressure filter; no independent validation."}
