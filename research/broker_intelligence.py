import csv
from decimal import Decimal
from collections import defaultdict
from datetime import date

def aggregate(files, sessions, confirmed_complete=False, approved_ids=None, coverage=None):
    if len(sessions)!=3 or sorted(set(sessions))!=list(sessions):
        raise ValueError("Require three distinct ordered trading sessions")
    if set(files)!=set(sessions) or not confirmed_complete:
        raise ValueError("Three consecutive completed sessions must be independently validated")
    seen={}
    excluded=set(); identity_unchecked=set(); turnover=Decimal(0); excluded_turnover=Decimal(0); total_quantity=0; excluded_quantity=0; unchecked_turnover=Decimal(0)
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
            raw_id=r.get('security_id')
            sid=int(raw_id) if raw_id and raw_id.isascii() and raw_id.isdigit() else None
            value=(day,symbol,buyer,seller,q,price,amount,raw_id)
            if contract in seen:
                if seen[contract]!=value: raise ValueError("Conflicting contract")
                continue
            seen[contract]=value
            turnover+=amount; total_quantity+=q
            if 'security_id' in r and (sid is None or sid==2827 or not approved_ids or approved_ids.get(sid)!=symbol):
                excluded.add(contract); excluded_turnover+=amount; excluded_quantity+=q
                continue
            if 'security_id' not in r:
                identity_unchecked.add(contract); unchecked_turnover+=amount
            a=totals[symbol,buyer];a[0]+=q;a[2]+=amount
            a=totals[symbol,seller];a[1]+=q;a[3]+=amount
            days[symbol,buyer][day]+=q
            days[symbol,seller][day]-=q
        if not count: raise ValueError("Empty trading session")
    complete=not excluded and not identity_unchecked
    if coverage is not None:
        coverage.update(total_quantity=total_quantity,excluded_quantity=excluded_quantity,identity_unchecked_turnover=str(unchecked_turnover),total_contracts=len(seen),excluded_contracts=len(excluded),identity_unchecked_contracts=len(identity_unchecked),total_turnover=str(turnover),excluded_turnover=str(excluded_turnover),excluded_turnover_fraction=str(excluded_turnover/turnover) if turnover else None,identity_complete=complete)
    return [dict(identity_complete=complete,symbol=s,broker=b,buy_quantity=v[0],sell_quantity=v[1],net_quantity=v[0]-v[1],net_amount=str(v[2]-v[3]),average_buy_price=str(v[2]/v[0]) if v[0] else None,average_sell_price=str(v[3]/v[1]) if v[1] else None,positive_days=sum(z>0 for z in days[s,b].values()),negative_days=sum(z<0 for z in days[s,b].values())) for (s,b),v in sorted(totals.items())]

def signal(flow, closes):
    # Only use completed stock closes through the final floorsheet session.
    if flow.get('identity_complete') is not True:
        return None
    if len(closes)<21 or any(not isinstance(v,(int,float)) or not 0<v<float("inf") for v in closes):
        return None
    current=sum(closes[-20:])/20
    prior=sum(closes[-21:-1])/20
    if flow["net_quantity"]>0 and flow["positive_days"]==3 and closes[-1]>current and current>prior:
        return "BUY_CANDIDATE"
    if flow["net_quantity"]<0 and flow["negative_days"]==3 and closes[-1]<current and current<prior:
        return "SELL_CANDIDATE"
    return None

def rank_flows(flows):
    """Rank net share activity per symbol, never infer ownership."""
    if not flows or any(f.get("identity_complete") is not True for f in flows):
        return []
    groups=defaultdict(list)
    seen=set()
    for f in flows:
        key=(f["symbol"],f["broker"])
        if key in seen:
            raise ValueError("Duplicate broker flow")
        seen.add(key)
        if f["net_quantity"] != f["buy_quantity"]-f["sell_quantity"]:
            raise ValueError("Inconsistent net quantity")
        groups[f["symbol"]].append(f)
    ranked=[]
    for symbol, rows in sorted(groups.items()):
        if sum(f["net_quantity"] for f in rows)!=0:
            raise ValueError("Unbalanced broker flows")
        for direction, sign in (("accumulation",1),("distribution",-1)):
            selected=sorted((f for f in rows if sign*f["net_quantity"]>0),
                            key=lambda f:(-sign*f["net_quantity"],int(f["broker"])))
            for rank, f in enumerate(selected,1):
                ranked.append(dict(f,direction=direction,rank=rank))
    return ranked
