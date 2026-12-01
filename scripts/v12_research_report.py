"""Combine V12 research modules into a single JSON report. No live signal."""
import json, sys
from v12_smart_money import screen
from v12_trade_planner import plan
def report(payload):
    rows=payload.get("prices",[])
    flows=payload.get("broker_flows",{})
    # External input cannot establish independent verification.
    result={"status":"NO TRADE","verified":False,"scanner":screen(rows,flows,verified=False),"trade_plan":None}
    if payload.get("trade_assumptions"):
        try:
            result["trade_plan"]=plan(**payload["trade_assumptions"])
        except (ValueError,TypeError,ArithmeticError) as e:
            result["trade_plan_error"]=str(e)
    result["profit_booking_research"]={"sample_stocks":25,"threshold_pct":5,"events":112,"negative_following_five_sessions":69,"mean_following_return_pct":-0.69376,"note":"Exploratory historical sample; not a forecast or proof of selling behaviour."}
    return result
if __name__=="__main__":
    print(json.dumps(report(json.load(sys.stdin)),indent=2,allow_nan=False))
