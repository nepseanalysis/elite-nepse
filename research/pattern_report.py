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
    groups={}; sectors={}; eligible={}
    def summary(v):
        n=len(v); net=[x[1] for x in v]; sd=statistics.stdev(net) if n>1 else None
        return dict(n=n,mean_return=statistics.mean(x[0] for x in v) if n else None,mean_net_long=statistics.mean(net) if n else None,net_sd=sd,mean_over_sd=statistics.mean(net)/sd if sd else None)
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
            local[k]=v
            eligible[k]=eligible.get(k,0)+int(len(v['train'])>=30 and len(v['holdout'])>=20)
            for dest in (groups,sectors.setdefault(s.get('sector') or 'Unknown',{})):
                g=dest.setdefault(k,{'train':[],'holdout':[]})
                for p in v:g[p].extend(v[p])
    def aggregate(g):return {k:{p:summary(v) for p,v in parts.items()} for k,parts in g.items()}
    out=aggregate(groups)
    for k in out:out[k]['eligible_stocks']=eligible[k]
    return dict(as_of=snap['as_of'],generated_at=datetime.now(timezone.utc).isoformat(),cutoff=cutoff,stocks=len(charts),candles=sum(len(a) for s,a in charts),signals=[],groups=out,sectors={k:aggregate(v) for k,v in sectors.items()},cost_per_side=.005,minimum_per_stock={'train':30,'holdout':20},method='common calendar; non-overlapping per stock and pattern')
if __name__=='__main__':
    (ROOT/'pattern-audit.json').write_text(json.dumps(build(),allow_nan=False,indent=2))
