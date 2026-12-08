"use strict";
// Replay one source file, carrying full equity and previous-day state across chunks.
function replay(eng,gz,encoded,meta,carry,from,to){
 const bytes=gz.decode64(encoded);if(bytes.length!==meta.compressed_bytes)throw Error("compressed size mismatch");
 let current=null,ticks=[],prev=carry?.prev||null,count=0,header=false,last=carry?.last||-Infinity;
 const audit={},states=carry?.states||eng.init();
 function finish(){
  if(!ticks.length)return;
  const x=eng.day(current,ticks);
  audit[current]={ticks:ticks.length,minutes:x.bars.size,crossed:x.crossed,timestampTies:x.ties,largestGapMs:x.largestGapMs,high:x.high,first:new Date(ticks[0].t).toISOString(),last:new Date(ticks[ticks.length-1].t).toISOString()};
  if([1,2,3,4,5].includes(new Date(current+"T00:00:00Z").getUTCDay())){
   if(current>=from&&current<=to)eng.apply(states,x,prev);
   prev={d:x.d,bars:{size:x.bars.size},high:x.high,crossed:x.crossed};
  }ticks=[];
 }
 const integrity=gz.lines(bytes,line=>{
  if(!header){if(line!=="timestamp,ask,bid,ask_volume,bid_volume")throw Error("bad header");header=true;return;}
  const x=eng.parse(line);if(x.t<last)throw Error("out-of-order");
  const d=line.slice(0,10);if(d<meta.date_from||d>=meta.date_to_exclusive)throw Error("date out of range");
  if(d!==current){finish();current=d;}
  ticks.push(x);count++;last=x.t;
 });finish();
 if(count!==meta.rows)throw Error("row count mismatch");
 return {state:"NO_OPERAR",period:[from,to],file:{name:meta.file,rows:count,integrity},audit,checkpoint:{prev,last,states},results:eng.summary(states)};
}
module.exports={replay};