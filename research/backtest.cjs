function backtest(rows, fee=0.005) {
 if (!Number.isFinite(fee)||fee<0||fee>=1) throw Error("Invalid fee");
 const x=rows.map(r=>r.ltp), n=x.length;
 if(n<51 || rows.some((r,i)=>!Number.isFinite(r.open)||r.open<=0||!Number.isFinite(r.ltp)||r.ltp<=0||(i&&r.date<=rows[i-1].date))) throw Error("Invalid history");
 const avg=a=>a.reduce((s,v)=>s+v,0)/a.length;
 const sma=p=>x.map((v,i)=>i<p-1?null:avg(x.slice(i-p+1,i+1)));
 const ema=(a,p)=>{let e=avg(a.slice(0,p)),out=Array(p-1).fill(null);out.push(e);for(const v of a.slice(p)){e+=(v-e)*2/(p+1);out.push(e)}return out};
 const s20=sma(20),s50=sma(50),e12=ema(x,12),e26=ema(x,26),mac=x.map((v,i)=>i<25?null:e12[i]-e26[i]),sig=Array(25).fill(null).concat(ema(mac.slice(25),9));
 const rsi=Array(n).fill(null), d=x.slice(1).map((v,i)=>v-x[i]);let g=avg(d.slice(0,14).map(v=>Math.max(v,0))),l=avg(d.slice(0,14).map(v=>Math.max(-v,0)));
 for(let i=14;i<n;i++){if(i>14){g=(g*13+Math.max(d[i-1],0))/14;l=(l*13+Math.max(-d[i-1],0))/14}rsi[i]=l===0?(g===0?50:100):100-100/(1+g/l)}
 const sd=x.map((v,i)=>i<19?null:Math.sqrt(avg(x.slice(i-19,i+1).map(z=>(z-s20[i])**2))));
 const rules={
 RSI:(i,held)=>held?(rsi[i]>=70?0:1):(rsi[i-1]<30&&rsi[i]>=30?1:0),
 MACD:(i,held)=>held?(mac[i]<sig[i]?0:1):(mac[i-1]<=sig[i-1]&&mac[i]>sig[i]?1:0),
 SMA:(i,held)=>held?(s20[i]<s50[i]?0:1):(s20[i-1]<=s50[i-1]&&s20[i]>s50[i]?1:0),
 Bollinger:(i,held)=>held?(x[i]>=s20[i]?0:1):(x[i-1]<s20[i-1]-2*sd[i-1]&&x[i]>=s20[i]-2*sd[i]?1:0),
 Hold:()=>1};
 return Object.entries(rules).map(([name,rule])=>{let cash=1,units=0,entry=0,peak=1,dd=0,trades=0,wins=0,ledger=[];
 for(let i=50;i<n;i++){const r=rows[i],target=rule(i-1,units>0);if(target&&!units){entry=cash;units=cash*(1-fee)/r.open;cash=0;ledger.push({side:"buy",signal:rows[i-1].date,date:r.date,price:r.open})}else if(!target&&units){cash=units*r.open*(1-fee);units=0;trades++;if(cash>entry)wins++;ledger.push({side:"sell",signal:rows[i-1].date,date:r.date,price:r.open})}const equity=cash+units*r.ltp*(1-fee);peak=Math.max(peak,equity);dd=Math.max(dd,1-equity/peak)}
 return {name,returnPct:100*(cash+units*x[n-1]*(1-fee)-1),drawdownPct:100*dd,trades,winRate:trades?100*wins/trades:null,openPosition:units>0,ledger};});
}
if(typeof module!=="undefined")module.exports=backtest;
if(typeof require!=="undefined"&&require.main===module){const fs=require("fs");console.log(JSON.stringify(backtest(JSON.parse(fs.readFileSync("research/benchmark_nepse.json","utf8")).rows),null,2))}
