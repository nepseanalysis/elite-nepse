import json, math, statistics, random
from pathlib import Path
from datetime import datetime, timezone
ROOT=Path(__file__).resolve().parent
def effective_sessions(a,b):
    # Ratio-estimator influence series on the common calendar; Bartlett HAC.
    n=len(a); na=sum(x[1] for x in a); nb=sum(x[1] for x in b)
    if n<20 or not na or not nb: return None
    ma=sum(x[0] for x in a)/na; mb=sum(x[0] for x in b)/nb
    z=[(x[0]-ma*x[1])*n/na-(y[0]-mb*y[1])*n/nb for x,y in zip(a,b)]
    g=sum(x*x for x in z)/n
    if g<=1e-20:return None
    lag=min(10,n-1)
    long=g+2*sum((1-k/(lag+1))*sum(z[i]*z[i-k] for i in range(k,n))/n for k in range(1,lag+1))
    return min(float(n),n*g/long) if long>0 else None

def holm(rows,family):
    running=0.
    for i,row in enumerate(sorted((r for r in rows if r['p'] is not None),key=lambda r:r['p'])):
        running=max(running,min(1.,(family-i)*row['p']));row['holm_p']=running

def bootstrap_indices(n,block,rng):
    ids=[]
    while len(ids)<n:
        j=rng.randrange(n-block+1);ids.extend(range(j,j+block))
    return ids[:n]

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
    daily={}; groups={}; sectors={}; eligible={}; folds={}; events={}; boundaries=[dates[int(len(dates)*f)] for f in (.4,.55,.7,.85)]+['9999-12-31']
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
                if part=='holdout':
                    for scope in ('Market', 'Sector: '+(s.get('sector') or 'Unknown')):
                        cell=daily.setdefault(scope,{}).setdefault(k,{}).setdefault(b['date'],[0.,0])
                        cell[0]+=v[part][-1][1]; cell[1]+=1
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
    # Resample shared contiguous calendar blocks, preserving cross-stock clustering.
    def infer(block):
        rng=random.Random(777+block)
        calendar=[d for d in dates if d>=cutoff]
        reps=1999
        results=[]
        for scope, g in sorted(daily.items()):
            for k in ('doji','bullish','bearish'):
                a=[g.get(k,{}).get(d,[0.,0]) for d in calendar]
                b=[g.get('baseline',{}).get(d,[0.,0]) for d in calendar]
                na=sum(x[1] for x in a); nb=sum(x[1] for x in b)
                effective=sum(any(x[1] for x in a[i:i+block]) and any(x[1] for x in b[i:i+block]) for i in range(0,len(calendar),block))
                row=dict(scope=scope,pattern=k,n=na,baseline_n=nb,effective_blocks=effective,calendar_sessions=len(calendar),block_coverage_only=True,estimated_effective_sessions=effective_sessions(a,b),ci95=None,p=None,holm_p=None)
                if na>=30 and nb>=30 and effective>=8 and len(calendar)>=block:
                    observed=sum(x[0] for x in a)/na-sum(x[0] for x in b)/nb
                    sims=[]
                    for _ in range(reps):
                        ids=bootstrap_indices(len(calendar),block,rng)
                        an=sum(a[i][1] for i in ids); bn=sum(b[i][1] for i in ids)
                        if an and bn:sims.append(sum(a[i][0] for i in ids)/an-sum(b[i][0] for i in ids)/bn)
                    if len(sims)>=.95*reps:
                        sims.sort()
                        row.update(excess=observed,ci95=[sims[int(.025*(len(sims)-1))],sims[int(.975*(len(sims)-1))]],p=(1+sum(abs(x-observed)>=abs(observed) for x in sims))/(1+len(sims)))
                results.append(row)
        family=3*(len(sector_results)+1)
        holm(results,family)
        return dict(status='withheld',reason='Exploratory bootstrap; independent validation and official data verification pending',family_size=family,alpha=.05,adjustment='Holm',block_sessions=block,replicates=reps,minimum_effective_blocks=8,results=results,qualified=[])
    inference=infer(10)
    inference['block_sensitivity']={str(b):infer(b) for b in (5,15,20)}
    return dict(inference=inference,walk_forward=walk,walk_forward_windows=[dict(start=boundaries[j],end_exclusive=boundaries[j+1],groups={k:summary(v) for k,v in folds.get(str(j),{}).items()}) for j in range(4)],as_of=snap['as_of'],generated_at=datetime.now(timezone.utc).isoformat(),cutoff=cutoff,stocks=len(charts),candles=sum(len(a) for s,a in charts),signals=[],groups=out,sectors=sector_results,cost_per_side=.005,minimum_per_stock={'train':30,'holdout':20},method='common calendar; non-overlapping per stock and pattern')
if __name__=='__main__':
    (ROOT/'pattern-audit.json').write_text(json.dumps(build(),allow_nan=False,indent=2))
