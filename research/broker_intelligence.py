import csv
from decimal import Decimal
from collections import defaultdict
from datetime import date

def aggregate(files, sessions, confirmed_complete=False):
    if len(sessions)!=3 or sorted(set(sessions))!=list(sessions):
        raise ValueError("Require three distinct ordered trading sessions")
    if set(files)!=set(sessions) or not confirmed_complete:
        raise ValueError("Three consecutive completed sessions must be independently validated")
    seen={}
    totals=defaultdict(lambda: [0,0,Decimal(0),Decimal(0)])
    days=defaultdict(lambda: defaultdict(int))
    for day in sessions:
        date.fromisoformat(day)
        count=0
        for r in csv.DictReader(files[day]):
            count+=1
            if r["date"]!=day: raise ValueError("Date mismatch")
            symbol=r["stock_symbol"].strip().upper()
            buyer,seller=r["buyer"].strip(),r["seller"].strip()
            q=int(r["quantity"].replace(",",""))
            price=Decimal(r["rate"].replace(",",""))
            amount=Decimal(r["amount"].replace(",",""))
            contract=r["contract_no"].strip()
            if not contract.isascii() or not contract.isdigit() or len(contract)<=8 or not contract.startswith(day.replace("-","")):
                raise ValueError("Contract date mismatch")
            if not symbol or not contract or not buyer.isdigit() or not seller.isdigit() or int(buyer)<=0 or int(seller)<=0 or q<=0 or not price.is_finite() or price<=0 or not amount.is_finite() or amount<=0 or abs(q*price-amount)>Decimal("0.01"):
                raise ValueError("Invalid transaction")
            value=(day,symbol,buyer,seller,q,price,amount)
            if contract in seen:
                if seen[contract]!=value: raise ValueError("Conflicting contract")
                continue
            seen[contract]=value
            a=totals[symbol,buyer];a[0]+=q;a[2]+=amount
            a=totals[symbol,seller];a[1]+=q;a[3]+=amount
            days[symbol,buyer][day]+=q
            days[symbol,seller][day]-=q
        if not count: raise ValueError("Empty trading session")
    return [dict(symbol=s,broker=b,buy_quantity=v[0],sell_quantity=v[1],net_quantity=v[0]-v[1],net_amount=str(v[2]-v[3]),average_buy_price=str(v[2]/v[0]) if v[0] else None,average_sell_price=str(v[3]/v[1]) if v[1] else None,positive_days=sum(z>0 for z in days[s,b].values()),negative_days=sum(z<0 for z in days[s,b].values())) for (s,b),v in sorted(totals.items())]

def signal(flow, closes):
    # Only use completed stock closes through the final floorsheet session.
    if len(closes)<21 or any(not isinstance(v,(int,float)) or not 0<v<float("inf") for v in closes):
        return None
    current=sum(closes[-20:])/20
    prior=sum(closes[-21:-1])/20
    if flow["net_quantity"]>0 and flow["positive_days"]==3 and closes[-1]>current and current>prior:
        return "BUY_CANDIDATE"
    if flow["net_quantity"]<0 and flow["negative_days"]==3 and closes[-1]<current and current<prior:
        return "SELL_CANDIDATE"
    return None
