// v0.7 research only. No broker, network or order API.
"use strict";
const MIN=60000, DAY=1440*MIN;
const START="2026-10-05", END="2026-10-30", WARMUP="2026-10-02";
const VARIANTS=[["S01-00",0,false],["S01-02",120,false],["S03-02",120,true]];
const COSTS=[0.5,1,2];
const date=t=>new Date(t).toISOString().slice(0,10);
const start=d=>Date.parse(d+"T00:00:00Z");
function weekdays(a,b){
  const out=[]; for(let t=start(a);t<=start(b);t+=DAY){
    const w=new Date(t).getUTCDay(); if(w>0&&w<6)out.push(date(t));
  }return out;
}
function prevDay(d){let t=start(d)-DAY; while([0,6].includes(new Date(t).getUTCDay()))t-=DAY;return date(t);}
function parse(csv,d){
  const lines=csv.trim().split(/\r?\n/);
  if(lines.shift()!=="timestamp,datetime_utc,open,high,low,close,volume")throw Error("unexpected schema");
  let prev=-Infinity; const bars=[];
  for(const line of lines){
    const [ts,dt,...vals]=line.split(",");
    const t=Number(ts),[o,h,l,c,v]=vals.map(Number);
    if(vals.length!==5||!Number.isSafeInteger(t)||t%MIN||t<=prev||date(t)!==d||
      Date.parse(dt.replace(" ","T")+"Z")!==t||![o,h,l,c,v].every(Number.isFinite)||
      l<=0||h<Math.max(o,c,l)||l>Math.min(o,c)||v<0||vals.some(x=>x.trim()===""))
      throw Error("invalid bar "+d+" "+ts);
    bars.push({t,o,h,l,c,v});prev=t;
  }
  if(!bars.length)throw Error("empty file");
  return bars;
}
function setup(bars,previous,hour){
  if(!bars||!previous||previous.length<1000)return {reason:"missing_or_short_previous_or_current"};
  const base=start(date(bars[0].t)),t0=base+hour*MIN,end=t0+960*MIN;
  const by=new Map(bars.map(x=>[x.t,x]));
  for(let t=t0;t<=end;t+=MIN)if(!by.has(t))return {reason:"missing_required_minute"};
  const threshold=Math.max(...previous.map(b=>b.h));
  if(by.get(t0).o>=threshold)return {reason:"already_above"};
  return {base,t0,by,threshold};
}
function signal(bars,previous,hour,filter){
  const s=setup(bars,previous,hour); if(s.reason)return s;
  let low=Infinity,pv=0,v=0,last=null;
  for(const b of bars){
    if(b.t>=s.t0+540*MIN)break;
    if(b.t>=s.t0&&b.h>=s.threshold){
      if(!last||!Number.isFinite(low))return {reason:"no_preentry_minimum"};
      if(last.t!==b.t-MIN)return {reason:"missing_previous_minute"};
      if(filter&&(!(v>0)||!(last.c>pv/v)))return {reason:"vwap_reject"};
      const entry=Math.max(s.threshold,b.o),stop=low;
      if(!(entry>stop))return {reason:"invalid_stop"};
      const deadline=b.t+420*MIN,marks=[];
      let ambiguous=false;
      for(let t=b.t;t<=deadline;t+=MIN){
        const x=s.by.get(t);
        if(t===deadline)return {entry,stop,exit:x.o,entryTime:b.t,exitTime:t,ambiguous,reason:"time",marks};
        if(x.l<=stop){
          ambiguous=t===b.t;
          const exit=ambiguous?stop:Math.min(stop,x.o);
          // Worst-case intraminute excursion: high before stop is an upper bound.
          marks.push([Math.max(entry,x.h),exit]);
          return {entry,stop,exit,entryTime:b.t,exitTime:t,ambiguous,reason:"stop",marks};
        }
        marks.push([x.h,t===b.t?Math.min(entry,x.l):x.l]);
      }
    }
    low=Math.min(low,b.l);pv+=(b.h+b.l+b.c)/3*b.v;v+=b.v;last=b;
  }
  return {reason:"no_breakout"};
}
function run(files,from=START,to=END){
  if(from<START||to>END||from>to)throw Error('invalid holdout slice');
  const parsed={},audit={};
  for(const d of weekdays(prevDay(from),to)){
    const f=files[d];
    if(!f||!f.csv){audit[d]={status:"missing",error:f?.error||"no file"};continue;}
    try{const b=parse(f.csv,d);parsed[d]=b;audit[d]={status:"ok",rows:b.length,sha:f.sha||null,first:new Date(b[0].t).toISOString(),last:new Date(b[b.length-1].t).toISOString()};}
    catch(e){audit[d]={status:"invalid",sha:f.sha||null,error:String(e)};}
  }
  const results=[];
  for(const [name,hour,filter] of VARIANTS){
    const signals=weekdays(from,to).map(d=>({d,...signal(parsed[d],parsed[prevDay(d)],hour,filter)}));
    for(const cost of COSTS){
      let equity=10000,peak=equity,minEquity=equity,dd=0,wins=0,grossProfit=0,grossLoss=0,amb=0;
      const reasons={},trades=[];
      const mark=x=>{peak=Math.max(peak,x);minEquity=Math.min(minEquity,x);dd=Math.max(dd,(peak-x)/peak);};
      for(const s of signals){
        reasons[s.reason]=(reasons[s.reason]||0)+1;
        if(!("entry" in s))continue;
        const before=equity,q=Math.min(before*.005/(s.entry-s.stop+cost),before/(s.entry+cost));
        if(!(q>0))throw Error("invalid quantity");
        if(q*(s.entry+cost)>before+1e-8)throw Error("leverage");
        const val=p=>before+q*(p-s.entry-cost);
        mark(val(s.entry));
        for(const [hi,lo] of s.marks){mark(val(hi));mark(val(lo));}
        equity=val(s.exit);mark(equity);
        const pnl=equity-before;if(pnl>0){wins++;grossProfit+=pnl;}else grossLoss-=pnl;
        if(s.ambiguous)amb++;
        trades.push({date:s.d,entryUTC:new Date(s.entryTime).toISOString(),exitUTC:new Date(s.exitTime).toISOString(),entry:s.entry,stop:s.stop,exit:s.exit,reason:s.reason,ambiguity:s.ambiguous,qty:q,pnl,equity});
      }
      results.push({name,cost,days:signals.length,operations:trades.length,winRate:trades.length?wins/trades.length:null,pf:grossLoss?grossProfit/grossLoss:null,returnPct:(equity/10000-1)*100,drawdownPct:dd*100,peakEquity:peak,minEquity,grossProfit,grossLoss,wins,ambiguous:amb,reasons,trades});
    }
  }
  return {state:"NO_OPERAR",type:"reconstructed_M1_pilot",period:[from,to],audit,results};
}
function selftest(){
  const d="2026-10-05",base=start(d),b=(i,o,h,l,c,v=1)=>({t:base+i*MIN,o,h,l,c,v});
  const bars=Array.from({length:1081},(_,i)=>b(i,99,99.5,98,99));
  const prev=Array.from({length:1000},(_,i)=>({...b(i,99,100,98,99),t:start("2026-10-02")+i*MIN}));
  const eq=(x,y)=>{if(x!==y)throw Error("test "+x+" != "+y);};
  eq(signal(bars,prev,120,false).reason,"no_breakout");
  bars[121]=b(121,99,101,97,100);
  let s=signal(bars,prev,120,false);eq(s.entry,100);eq(s.stop,98);eq(s.exit,98);eq(s.ambiguous,true);
  bars[121]=b(121,99,101,98.5,100);for(let i=122;i<bars.length;i++)bars[i]=b(i,99,99.5,98.5,99);s=signal(bars,prev,120,false);eq(s.reason,"time");eq(s.exitTime,base+541*MIN);
  // Prior bar closes below a deliberately elevated accumulated VWAP.
  const rejected=bars.map(x=>({...x}));rejected[0]=b(0,105,106,104,105,10000);
  eq(signal(rejected,prev,120,true).reason,"vwap_reject");
  eq(signal(bars.filter((_,i)=>i!==150),prev,120,false).reason,"missing_required_minute");
  eq(signal(bars,prev.slice(0,10),120,false).reason,"missing_or_short_previous_or_current");
  eq(prevDay(d),"2026-10-02");
  const csv="timestamp,datetime_utc,open,high,low,close,volume\n"+base+",2026-10-05 00:00:00,99,100,98,99,1";
  eq(parse(csv,d).length,1);let failed=false;try{parse(csv+"\n"+csv.split("\n")[1],d);}catch{failed=true;}eq(failed,true);
  const a=run({});eq(a.state,"NO_OPERAR");eq(a.results.length,9);eq(a.results[0].operations,0);
  return "9 scenario groups passed";
}
if(typeof module!=="undefined"){
  module.exports={run,selftest,weekdays,prevDay,WARMUP,END};
  if(require.main===module){
    const fs=require("node:fs"),path=require("node:path");
    if(process.argv[2]==="--selftest")console.log(selftest());
    else if(process.argv.length===3){
      const files={};for(const d of weekdays(WARMUP,END)){
        try{files[d]={csv:fs.readFileSync(path.join(process.argv[2],"XAUUSD_1m_"+d+".csv"),"utf8")};}
        catch(e){files[d]={error:String(e)};}
      }console.log(JSON.stringify(run(files),null,2));
    }else{console.error("Usage: node validacion_independiente_v07.js --selftest | <folder of daily CSVs>");process.exitCode=2;}
  }
}
