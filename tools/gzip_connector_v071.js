"use strict";
// Dependency-free streaming gzip decoder for connector base64 responses.
// Node CLI uses native zlib instead. No external dependencies.
function decode64(s){
 const table=new Int16Array(128).fill(-1), abc="ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz0123456789+/";
 for(let i=0;i<64;i++)table[abc.charCodeAt(i)]=i;
 const out=new Uint8Array(Math.floor(s.length*3/4));let n=0,v=0,b=0,padding=false;
 for(let i=0;i<s.length;i++){const c=s.charCodeAt(i);if(c===9||c===10||c===13||c===32)continue;if(c===61){padding=true;continue;}if(padding||c>=128||table[c]<0)throw Error("bad base64");v=(v<<6)|table[c];b+=6;if(b>=8){b-=8;out[n++]=(v>>>b)&255;}}
 if(b>=6)throw Error("truncated base64");return out.subarray(0,n);
}
function gunzip(bytes,consume){
 const n=bytes.length;if(n<18||bytes[0]!==31||bytes[1]!==139||bytes[2]!==8)throw Error("bad gzip");
 const flags=bytes[3];if(flags&224)throw Error("unsupported gzip flags");let pos=10;
 if(flags&4){const len=bytes[pos]|bytes[pos+1]<<8;pos+=2+len;}
 if(flags&8){while(pos<n&&bytes[pos++]);}
 if(flags&16){while(pos<n&&bytes[pos++]);}
 if(flags&2)pos+=2;
 if(pos>=n-8)throw Error("missing deflate payload");
 let bits=0,nb=0;
 function fill(k){while(nb<k){if(pos>=n)throw Error("truncated bitstream");bits|=bytes[pos++]<<nb;nb+=8;}}
 function read(k){if(k===0)return 0;fill(k);const x=bits&((1<<k)-1);bits>>>=k;nb-=k;return x;}
 function huff(lens){
  const max=Math.max(...lens);if(max===0)return null;if(max>15)throw Error("invalid Huffman tree");
  const count=new Uint16Array(max+1),next=new Uint16Array(max+1),table=new Int32Array(1<<max).fill(-1);
  for(const k of lens)if(k)count[k]++;
  let c=0;for(let k=1;k<=max;k++){c=(c+count[k-1])<<1;next[k]=c;if(c+count[k]>(1<<k))throw Error("oversubscribed Huffman tree");}
  for(let i=0;i<lens.length;i++){const k=lens[i];if(!k)continue;let x=next[k]++,r=0;for(let j=0;j<k;j++){r=(r<<1)|(x&1);x>>>=1;}for(let z=r;z<table.length;z+=1<<k)table[z]=(i<<4)|k;}
  return {max,table};
 }
 function sym(h){if(!h)throw Error("missing Huffman tree");fill(h.max);const v=h.table[bits&((1<<h.max)-1)];if(v<0)throw Error("bad Huffman symbol");const k=v&15;bits>>>=k;nb-=k;return v>>>4;}
 const fixedL=huff(Array.from({length:288},(_,i)=>i<144?8:i<256?9:i<280?7:8)),fixedD=huff(Array(32).fill(5));
 const lb=[3,4,5,6,7,8,9,10,11,13,15,17,19,23,27,31,35,43,51,59,67,83,99,115,131,163,195,227,258],le=[0,0,0,0,0,0,0,0,1,1,1,1,2,2,2,2,3,3,3,3,4,4,4,4,5,5,5,5,0];
 const db=[1,2,3,4,5,7,9,13,17,25,33,49,65,97,129,193,257,385,513,769,1025,1537,2049,3073,4097,6145,8193,12289,16385,24577],de=[0,0,0,0,1,1,2,2,3,3,4,4,5,5,6,6,7,7,8,8,9,9,10,10,11,11,12,12,13,13];
 const order=[16,17,18,0,8,7,9,6,10,5,11,4,12,3,13,2,14,1,15];
 const ring=new Uint8Array(32768),chunk=new Uint8Array(32768),crcTable=new Uint32Array(256);
 for(let i=0;i<256;i++){let c=i;for(let j=0;j<8;j++)c=c&1?(c>>>1)^0xedb88320:c>>>1;crcTable[i]=c;}
 let size=0,used=0,crc=0xffffffff;
 function put(x){ring[size&32767]=x;size++;if(size>2000000000)throw Error("output limit");crc=(crc>>>8)^crcTable[(crc^x)&255];chunk[used++]=x;if(used===chunk.length){consume(chunk);used=0;}}
 let last;
 do{last=read(1);const type=read(2);
  if(type===0){read(nb%8);const len=read(16),inv=read(16);if((len^inv)!==65535)throw Error("invalid stored block");for(let i=0;i<len;i++)put(read(8));continue;}
  let l,d;
  if(type===1){l=fixedL;d=fixedD;}
  else if(type===2){const nl=read(5)+257,nd=read(5)+1,nc=read(4)+4,cl=Array(19).fill(0);for(let i=0;i<nc;i++)cl[order[i]]=read(3);const ch=huff(cl),all=[];while(all.length<nl+nd){const v=sym(ch);if(v<16)all.push(v);else{let repeat,value;if(v===16){if(!all.length)throw Error("invalid repeat");repeat=read(2)+3;value=all[all.length-1];}else if(v===17){repeat=read(3)+3;value=0;}else{repeat=read(7)+11;value=0;}for(let j=0;j<repeat;j++)all.push(value);if(all.length>nl+nd)throw Error("excess lengths");}}l=huff(all.slice(0,nl));d=huff(all.slice(nl));}
  else throw Error("invalid block type");
  for(;;){const x=sym(l);if(x<256)put(x);else if(x===256)break;else{const k=x-257;if(k>=lb.length)throw Error("bad length");const len=lb[k]+read(le[k]),j=sym(d);if(j>=db.length)throw Error("bad distance");const dist=db[j]+read(de[j]);if(dist>size)throw Error("distance past start");for(let i=0;i<len;i++)put(ring[(size-dist)&32767]);}}
 }while(!last);
 if(used)consume(chunk.subarray(0,used));
 const u32=i=>(bytes[i]|bytes[i+1]<<8|bytes[i+2]<<16|bytes[i+3]<<24)>>>0;
 if(((crc^0xffffffff)>>>0)!==u32(n-8)||(size>>>0)!==u32(n-4))throw Error("gzip CRC32 or ISIZE mismatch");
 // The Huffman lookup may prefetch footer bytes; ensure the compressed end is exactly at footer.
 const end=pos-Math.floor(nb/8);if(end!==n-8)throw Error("unexpected gzip member layout");
 return {bytes:n,uncompressed:size,crc32:u32(n-8).toString(16).padStart(8,"0")};
}
function lines(bytes,callback){
 let rest="";
 const info=gunzip(bytes,chunk=>{const s=rest+String.fromCharCode(...chunk),a=s.split("\n");rest=a.pop();for(const line of a)callback(line.endsWith("\r")?line.slice(0,-1):line);});
 if(rest)callback(rest.endsWith("\r")?rest.slice(0,-1):rest);return info;
}
module.exports={decode64,gunzip,lines};
