"use strict";
// Offline research only. No broker or order API.
const M=60000,D=86400000, H=60*M, START=10000;
const VARIANTS=[["S01-00",0,false],["S01-02",2,false],["S03-02",2,true]], COSTS=[0,.5,1,2];
const date=t=>new Date(t).toISOString().slice(0,10), base=d=>Date.parse(d+"T00:00:00Z");
function weekday(d){const w=new Date(base(d)).getUTCDay();return w!==0&&w!==6;}
function previous(d){let t=base(d)-D;while(!weekday(date(t)))t-=D;return date(t);}
function dates(a,b){const r=[];for(let t=base(a);t<=base(b);t+=D){const d=date(t);if(weekday(d))r.push(d);}return r;}
function parse(line){
 const p=line.split(",");
 if(p.length!==5||p.some(x=>x.trim()==="")||!/^\d{4}-\d\d-\d\d \d\d:\d\d:\d\d\.\d{3}$/.test(p[0]))throw Error("bad CSV row");
 const t=Date.parse(p[0].replace(" ","T")+"Z"), [ask,bid,av,bv]=p.slice(1).map(Number);
 if(!Number.isFinite(t)||new Date(t).toISOString().replace("T"," ").replace("Z","")!==p[0]||
 ![ask,bid,av,bv].every(Number.isFinite)||ask<=0||bid<=0||av<0||bv<0)throw Error("bad tick");
 return {t,ask,bid,mid:(ask+bid)/2,crossed:ask<bid};
}
function day(d,ticks){
 const bars=new Map();let crossed=0, ties=0, largestGapMs=0, last=-Infinity, high=-Infinity;
 for(const x of ticks){
  if(date(x.t)!==d||x.t<last)throw Error("out-of-order tick");
  if(x.t===last)ties++;if(Number.isFinite(last))largestGapMs=Math.max(largestGapMs,x.t-last);last=x.t;
  if(x.crossed)crossed++;
  const k=Math.floor((x.t-base(d))/M);
  let b=bars.get(k);
  if(!b){b={first:x.mid,h:x.mid,l:x.mid,c:x.mid,n:0};bars.set(k,b);}
  b.h=Math.max(b.h,x.mid);b.l=Math.min(b.l,x.mid);b.c=x.mid;b.n++;high=Math.max(high,x.mid);
 }
 return {d,ticks,bars,high,crossed,ties,largestGapMs};
}
function signal(cur,prev,hour,filter){
 if(!cur||!prev||prev.d!==previous(cur.d)||prev.bars.size<1000||cur.crossed||prev.crossed)return {reason:"invalid_or_missing_day"};
 const k0=hour*60,kend=k0+960;
 for(let k=k0;k<=kend;k++)if(!cur.bars.has(k))return {reason:"missing_required_minute"};
 const threshold=prev.high,t0=base(cur.d)+k0*M,end=t0+9*H;
 if(cur.bars.get(k0).first>=threshold)return {reason:"already_above"};
 let low=Infinity,pv=0,v=0,closed=null,lastMinute=-1, nextBar=0, windowGapMs=0,lastTick=null;
 const keys=[...cur.bars.keys()];
 // Only completed minutes are consumed, even when crossing occurs late within a minute.
 for(let i=0;i<cur.ticks.length;i++){
  const x=cur.ticks[i];if(x.t>=end)break;
  const k=Math.floor((x.t-base(cur.d))/M);
  if(k!==lastMinute){
   while(nextBar<keys.length&&keys[nextBar]<k){
    const j=keys[nextBar++],b=cur.bars.get(j);low=Math.min(low,b.l);pv+=(b.h+b.l+b.c)/3*b.n;v+=b.n;closed={k:j,c:b.c};
   }lastMinute=k;
  }
  if(x.t<t0)continue;
  if(lastTick!==null)windowGapMs=Math.max(windowGapMs,x.t-lastTick);lastTick=x.t;
  if(x.mid<threshold)continue;
  if(!closed||closed.k!==k-1||!Number.isFinite(low))return {reason:"no_preentry_minimum"};
  if(filter&&(!(v>0)||!(closed.c>pv/v)))return {reason:"vwap_reject"};
  if(!(x.ask>low))return {reason:"invalid_stop"};
  const stop=low, deadline=x.t+7*H;
  let j=i, why="time", maxBid=-Infinity;
  for(;j<cur.ticks.length;j++){
   const y=cur.ticks[j];
   if(j>i)windowGapMs=Math.max(windowGapMs,y.t-cur.ticks[j-1].t);
   if(y.t>=deadline){why="time";break;}
   if(y.bid<=stop){why="stop";break;}
   maxBid=Math.max(maxBid,y.bid);
  }
  if(j===cur.ticks.length)return {reason:"missing_exit_tick"};
  return {reason:why,entry:x,exit:cur.ticks[j],i,j,stop,threshold,sameTimestamp:x.t===cur.ticks[j].t,windowGapMs};
 }
 return {reason:"no_breakout"};
}
function init(){return VARIANTS.flatMap(([name,hour,filter])=>COSTS.map(extra=>({name,hour,filter,extra,equity:START,peak:START,dd:0,gain:0,loss:0,wins:0,reasons:{},trades:[]})));}
function apply(states,cur,prev){
 for(let i=0;i<states.length;i+=COSTS.length){
  const first=states[i], s=signal(cur,prev,first.hour,first.filter);
  for(const a of states.slice(i,i+COSTS.length)){
   a.reasons[s.reason]=(a.reasons[s.reason]||0)+1;
   if(!s.entry)continue;
   const before=a.equity, half=a.extra/2, buy=s.entry.ask+half, stopFill=s.stop-half;
   const risk=buy-stopFill;
   const q=Math.min(before*.005/risk,before/buy);
   if(!(q>0)||q*buy>before+1e-8)throw Error("invalid position");
   const value=bid=>before+q*(bid-half-buy);
   const mark=z=>{a.peak=Math.max(a.peak,z);a.dd=Math.max(a.dd,(a.peak-z)/a.peak);};
   for(let j=s.i;j<=s.j;j++)mark(value(cur.ticks[j].bid));
   a.equity=value(s.exit.bid);const pnl=a.equity-before;
   if(pnl>0){a.gain+=pnl;a.wins++;}else a.loss-=pnl;
   a.trades.push({d:cur.d,entryUTC:new Date(s.entry.t).toISOString(),exitUTC:new Date(s.exit.t).toISOString(),threshold:s.threshold,stop:s.stop,entry:buy,exit:s.exit.bid-half,entrySpread:s.entry.ask-s.entry.bid,exitSpread:s.exit.ask-s.exit.bid,qty:q,notional:q*buy,pnl,equity:a.equity,riskFraction:q*risk/before,lossFraction:Math.max(0,-pnl/before),sameTimestamp:s.sameTimestamp,windowGapMs:s.windowGapMs,reason:s.reason});
  }
 }
}
function summary(states){
 return states.map(a=>({name:a.name,extraCostPerOz:a.extra,operations:a.trades.length,returnPct:100*(a.equity/START-1),drawdownPct:100*a.dd,winRate:a.trades.length?a.wins/a.trades.length:null,pf:a.loss?a.gain/a.loss:null,reasons:a.reasons,
 spread:a.trades.length?{entryMean:a.trades.reduce((z,t)=>z+t.entrySpread,0)/a.trades.length,exitMean:a.trades.reduce((z,t)=>z+t.exitSpread,0)/a.trades.length}:null,trades:a.trades}));
}
function selftest(){
 const a="2026-10-05",p="2026-10-02",t0=base(a),t=(time,mid,spread=.2)=>({t:time,ask:mid+spread/2,bid:mid-spread/2,mid,crossed:false});
 const prev=day(p,Array.from({length:1100},(_,i)=>t(base(p)+i*M,100)));
 const normal=()=>Array.from({length:1081},(_,i)=>t(t0+i*M,99));
 const eq=(x,y)=>{if(x!==y)throw Error("test: "+x+" != "+y);};
 const near=(x,y)=>{if(Math.abs(x-y)>1e-8)throw Error("near: "+x+" != "+y);};
 eq(previous(a),p);eq(signal(day(a,normal()),prev,2,false).reason,"no_breakout");
 let ticks=normal();ticks[121]=t(t0+121*M,101);for(let i=122;i<ticks.length;i++)ticks[i]=t(t0+i*M,99.5);
 let cur=day(a,ticks), s=signal(cur,prev,2,false);eq(s.reason,"time");eq(s.exit.t,s.entry.t+7*H);near(s.entry.ask,101.1);eq(s.stop,99);
 // Same-minute stop after entry; no OHLC order ambiguity.
 ticks.splice(122,0,t(t0+121*M+100,98));cur=day(a,ticks);s=signal(cur,prev,2,false);eq(s.reason,"stop");near(s.exit.bid,97.9);eq(s.sameTimestamp,false);
 let states=init();apply(states,cur,prev);let r=summary(states).find(z=>z.name==="S01-02"&&z.extraCostPerOz===.5);eq(r.operations,1);if(!(r.returnPct<0&&r.trades[0].notional<=START&&r.trades[0].riskFraction<=.005+1e-10))throw Error("risk");
 ticks=normal();ticks[0]=t(t0,110);ticks[121]=t(t0+121*M,101);eq(signal(day(a,ticks),prev,2,true).reason,"vwap_reject");
 ticks=normal();ticks.splice(150,1);eq(signal(day(a,ticks),prev,2,false).reason,"missing_required_minute");
 ticks=normal();ticks[0].crossed=true;eq(signal(day(a,ticks),prev,2,false).reason,"invalid_or_missing_day");
 eq(parse("2026-10-05 00:00:00.001,101,100,0.1,0.2").mid,100.5);
 eq(parse("2026-10-05 00:00:00.001,99,100,0.1,0.2").crossed,true);
 let fail=false;try{parse("2026-10-05 00:00:00.001,101,100,,0.2");}catch{fail=true;}eq(fail,true);
 return "10 scenario groups passed";
}
async function cli(){
 const fs=require("node:fs"), zlib=require("node:zlib"), rl=require("node:readline"), crypto=require("node:crypto");
 const args=process.argv.slice(2);
 if(args[0]==="--selftest"){console.log(selftest());return;}
 const [from,to,...paths]=args;
 if(!paths.length||!from||!to||!Number.isFinite(base(from))||!Number.isFinite(base(to))||date(base(from))!==from||date(base(to))!==to||from>to)throw Error("Usage: node validacion_ticks_v071.js YYYY-MM-DD YYYY-MM-DD week1.csv.gz [week2.csv.gz ...] (ordered, nonoverlapping, includes previous weekday)");
 const states=init(), audit={}, files=[];let current=null,ticks=[],prev=null,last=-Infinity;
 const finish=()=>{
  if(current===null||!ticks.length)return;
  const x=day(current,ticks);
  audit[current]={ticks:ticks.length,minutes:x.bars.size,crossed:x.crossed,timestampTies:x.ties,largestGapMs:x.largestGapMs,first:new Date(ticks[0].t).toISOString(),last:new Date(ticks[ticks.length-1].t).toISOString()};
  if(weekday(current)){
   if(current>=from&&current<=to)apply(states,x,prev);
   prev={d:x.d,bars:{size:x.bars.size},high:x.high,crossed:x.crossed};
  }ticks=[];
 };
 for(const path of paths){
  const hash=crypto.createHash("sha256");
  for await(const buf of fs.createReadStream(path))hash.update(buf);
  const input=fs.createReadStream(path), stream=path.endsWith(".gz")?input.pipe(zlib.createGunzip()):input;
  input.on("error",e=>stream.destroy(e));
  let n=0,header=false,first=null,end=null;
  for await(const line of rl.createInterface({input:stream,crlfDelay:Infinity})){
   if(!header){if(line!=="timestamp,ask,bid,ask_volume,bid_volume")throw Error("bad header "+path);header=true;continue;}
   const x=parse(line);if(x.t<last)throw Error("files not chronological");
   const d=date(x.t);if(d!==current){finish();current=d;}
   if(d>=previous(from)&&d<=to)ticks.push(x);
   // Ignore out-of-range days without calling finish on empty arrays.
   if(first===null)first=x.t;end=x.t;last=x.t;n++;
  }
  if(!header||!n)throw Error("empty file "+path);
  files.push({path,sha256:hash.digest("hex"),rows:n,first:new Date(first).toISOString(),last:new Date(end).toISOString()});
 }
 finish();
 const missing=dates(from,to).filter(d=>!audit[d]);
 for(const a of states)if(missing.length)a.reasons.missing_file_day=missing.length;
 console.log(JSON.stringify({state:"NO_OPERAR",type:"reconstructed_tick_replay",period:[from,to],files,audit,missing,results:summary(states)},null,2));
}
if(typeof module!=="undefined"){
 module.exports={parse,day,signal,init,apply,summary,selftest,cli};
 if(require.main===module)cli().catch(e=>{console.error(e);process.exitCode=1;});
}
