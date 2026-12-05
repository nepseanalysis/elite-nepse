"""Research-only long trade planner. All costs are caller-supplied assumptions."""
from decimal import Decimal, ROUND_FLOOR
def plan(capital, risk_pct, entry, stop, target_pct, buy_fee_pct=0, sell_fee_pct=0, tax_pct=0, fixed_sell_fee=0, slippage_pct=0):
    D=lambda x:Decimal(str(x))
    capital,risk_pct,entry,stop,target_pct,buy_fee_pct,sell_fee_pct,tax_pct,fixed_sell_fee,slippage_pct=map(D,(capital,risk_pct,entry,stop,target_pct,buy_fee_pct,sell_fee_pct,tax_pct,fixed_sell_fee,slippage_pct))
    vals=(capital,risk_pct,entry,stop,target_pct,buy_fee_pct,sell_fee_pct,tax_pct,fixed_sell_fee,slippage_pct)
    if not all(x.is_finite() for x in vals) or not (capital>0 and 0<risk_pct<=100 and entry>stop>0 and target_pct>0 and fixed_sell_fee>=0 and all(0<=x<100 for x in (buy_fee_pct,sell_fee_pct,tax_pct,slippage_pct))):
        raise ValueError("Invalid trade assumptions")
    buy=entry*(1+slippage_pct/100)*(1+buy_fee_pct/100)
    def proceeds(price):
        return price*(1-slippage_pct/100)*(1-sell_fee_pct/100)
    loss=buy-proceeds(stop)
    budget=capital*risk_pct/100
    q=max(0,int(min(capital/buy,(budget-fixed_sell_fee)/loss).to_integral_value(rounding=ROUND_FLOOR)))
    target=entry*(1+target_pct/100)
    gross=q*(proceeds(target)-buy)-fixed_sell_fee if q else Decimal(0)
    profit=gross-max(Decimal(0),gross)*tax_pct/100
    downside=q*loss+fixed_sell_fee if q else Decimal(0)
    return {"status":"RESEARCH_ONLY","quantity":q,"entry":str(entry),"stop":str(stop),"target":str(target),"capital_used":str(q*buy),"estimated_loss":str(downside),"estimated_profit":str(profit),"reward_risk":str(profit/downside) if downside else None,"warning":"Stops are not guaranteed; gaps, liquidity and actual fees may increase losses. No live signal."}
if __name__=="__main__":
    r=plan(100000,1,500,480,5)
    assert r["quantity"]==50 and Decimal(r["estimated_loss"])==1000
    assert Decimal(r["estimated_profit"])==1250
    assert plan(100,1,500,480,5)["quantity"]==0
    print("Basic tests passed")
