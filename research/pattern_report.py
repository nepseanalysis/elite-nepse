import json, math, statistics
from pathlib import Path
from datetime import datetime, timezone
ROOT=Path(__file__).resolve().parent
def build():
    snap=json.loads((ROOT/'technical-snapshot.json').read_text())
    charts=[]
    for s in snap['stocks']:
        if not s.get('chart_available'): continue
        d=json.loads((ROOT/'charts'/ (s['symbol']+'.json')).read_text())
        if d['as_of']!=snap['as_of'] or d['symbol']!=s['symbol']: raise ValueError('Chart mismatch')
        charts.append((s,d['bars']))
    dates=sorted({b['date'] for s,a in charts for b in a})
    cutoff=dates[int(len(dates)*.7)]
    groups={}; sectors={}; eligible={}; folds={}; events={}; boundaries=[dates[int(len(dates)*f)] for f in (.4,.55,.7,.85)]+['9999-12-31']
    def summary(v):
        n=len(v); net=[x[1] for x in v]; sd=statistics.stdev(net) if n>1 else None
        return dict(n=n,mean_return=statistics.mean(x[0] for x in v) if n else None,mean_net_long=statistics.mean(net) if n else None,net_sd=sd,mean_over_sd=statistics.mean(net)/sd if sd else None,cost_sensitivity={str(c):statistics.mean(100*((1+x[1]/100)*1.005/.995*(1-c)/(1+c)-1) for x in v) if n else None for c in (0,.0025,.005,.01)})
    for s,a in charts:
        local={}
        for k in ('baseline','doji','bullish','bearish'):
            v={'train':[],'holdout':[]}; last=-1
            for i in range(1,len(a)-5):
                p,b=a[i-1],a[i]
                match=k=='baseline' or k=='doji' and b['high']>b['low'] and abs(b['close']-b['open'])<=.1*(b['high']-b['low']) or k=='bullish' and p['close']<p['open'] and b['close']>b['open'] and b['open']<=p['close'] and b['close']>=p['open'] or k=='bearish' and p['close']>p['open'] and b['close']<b['open'] and b['open']>=p['close'] and b['close']<=p['open']
                if not match or i<=last: continue
                part='train' if a[i+5]['date']<cutoff else 'holdout' if b['date']>=cutoff else None
                if part is None: continue
                entry=a[i+1]['open']; exit=a[i+5]['close']
                if min(entry,exit,b['close'])<=0: continue
                v[part].append((100*(exit/b['close']-1),100*(exit*.995/(entry*1.005)-1)))
                last=i+5
                events.setdefault(k,[]).append((b['date'],a[i+5]['date'],v[part][-1]))
                for j in range(4):
                    if boundaries[j]<=b['date'] and a[i+5]['date']<boundaries[j+1]:
                        folds.setdefault(str(j),{}).setdefault(k,[]).append(v[part][-1])
            local[k]=v
            eligible[k]=eligible.get(k,0)+int(len(v['train'])>=30 and len(v['holdout'])>=20)
            for dest in (groups,sectors.setdefault(s.get('sector') or 'Unknown',{})):
                g=dest.setdefault(k,{'train':[],'holdout':[]})
                for p in v:g[p].extend(v[p])
    def aggregate(g):return {k:{p:summary(v) for p,v in parts.items()} for k,parts in g.items()}
    out=aggregate(groups)
    for k in out:out[k]['eligible_stocks']=eligible[k]
    sector_results={k:aggregate(v) for k,v in sectors.items()}
    for sector in sector_results.values():
        for k,v in sector.items():
            for part in ('train','holdout'):
                x=v[part]['mean_net_long']; y=sector['baseline'][part]['mean_net_long']; v[part]['excess_net_vs_sector']=x-y if x is not None and y is not None else None
    walk=[]
    for j in range(4):
        start,end=boundaries[j:j+2]
        train={k:summary([v for d,e,v in rows if e<start]) for k,rows in events.items()}
        test={k:summary([v for d,e,v in rows if d>=start and e<end]) for k,rows in events.items()}
        baseline=train.get('baseline',{}).get('mean_net_long')
        candidates=[k for k in ('doji','bullish') if train.get(k,{}).get('n',0)>=30 and baseline is not None and train[k]['mean_net_long']>max(0,baseline)]
        chosen=max(candidates,key=lambda k:train[k]['mean_net_long'],default=None)
        walk.append(dict(start=start,end_exclusive=end,train=train,test=test,selected=chosen,selected_test=test.get(chosen) if chosen else None,minimum_test=20))
    # Dependence across stocks and dates invalidates naive independent-event p-values.
    # Fail closed until a calendar-block inference procedure is validated.
    inference=dict(status='withheld',reason='Cross-stock dependence, serial dependence and multiple comparisons require validated calendar-block inference',family_size=3*len(sector_results)+3,alpha=.05,adjustment='Holm required before qualification',qualified=[])
    return dict(inference=inference,walk_forward=walk,walk_forward_windows=[dict(start=boundaries[j],end_exclusive=boundaries[j+1],groups={k:summary(v) for k,v in folds.get(str(j),{}).items()}) for j in range(4)],as_of=snap['as_of'],generated_at=datetime.now(timezone.utc).isoformat(),cutoff=cutoff,stocks=len(charts),candles=sum(len(a) for s,a in charts),signals=[],groups=out,sectors=sector_results,cost_per_side=.005,minimum_per_stock={'train':30,'holdout':20},method='common calendar; non-overlapping per stock and pattern')
if __name__=='__main__':
    (ROOT/'pattern-audit.json').write_text(json.dumps(build(),allow_nan=False,indent=2))
