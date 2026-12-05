const fs=require('node:fs'),assert=require('node:assert/strict');
const html=fs.readFileSync('index.html','utf8');
const start=html.indexOf('function sma(a,n)'),end=html.indexOf('let pointerY',start);
assert.ok(start>=0&&end>start);
const calc=new Function('valid',html.slice(start,end)+';return calc')(Number.isFinite);
const flat=calc(Array.from({length:220},()=>({c:100,v:1000}))),up=calc(Array.from({length:220},(_,i)=>({c:i+1,v:1000}))),down=calc(Array.from({length:220},(_,i)=>({c:220-i,v:1000})));
const checks=["flat RSI","rising RSI","falling RSI","SMA20","EMA20","MACD","MACD signal","Bollinger flat","Bollinger rising","SMA200 warmup","RSI warmup","volume mean"];
const results=[flat.rsi[14]===50,up.rsi[14]===100,down.rsi[14]===0,up.SMA20[19]===10.5,up.EMA20[19]===10.5,Math.abs(up.mac[25]-7)<1e-10,Math.abs(up.sig[33]-7)<1e-10,flat.upper[19]===100&&flat.lower[19]===100,Math.abs(up.upper[19]-(10.5+2*Math.sqrt(33.25)))<1e-10,Number.isNaN(up.SMA200[198])&&up.SMA200[199]===100.5,Number.isNaN(up.rsi[13]),up.vol[19]===1000];
checks.forEach((name,i)=>{assert.ok(results[i],name);console.log('PASS '+name)});
