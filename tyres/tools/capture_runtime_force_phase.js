/* One exact-runtime invocation; bounded reads only, no target calls/writes. */
const cfg=CONFIG;
let armed=true,listener;
function snapshot(phase) {
 const r=ptr(cfg.runtime),chunks=[];let budget=0;
 function take(p,n,label){p=ptr(p);if(p.compare(ptr('0x10000'))<0||p.compare(ptr('0x7fffffffffff'))>=0||n<=0||n>4000000||budget+n>1000000)throw Error('Read budget/pointer');const bytes=p.readByteArray(n);chunks.push({address:p.toString(),size:n,label:label,bytes:bytes});budget+=n;return p;}
 take(r,0x1408,'runtime');
 const count=r.add(0x700).readU32(),active=r.add(0xd68).readU32();
 if(count!==504||active>504)throw Error('Contact allocation gate');
 const pool=r.add(0x708).readPointer(),vector=r.add(0xd70).readPointer();
 take(pool,504*0x108,'whole contact pool');if(active)take(vector,active*8,'active list');
 const materials=r.add(0x1248).readPointer();take(materials,9*0x1cf8,'nine materials');
 const cap=r.add(0xdd0).readU16(),n=r.add(0xdd2).readU16(),allocation=r.add(0xdd8).readPointer(),cache=r.add(0xde0).readPointer();
 if(cap<1||cap>512||n>cap||!cache.equals(allocation.add(cap*2)))throw Error('Cache allocation gate');
 take(allocation,cap*2,'cache permutation');take(cache,cap*0x60,'bounded cache allocation');
 const seen=new Set();
 for(let i=0;i<cap;i++){const index=allocation.add(i*2).readU16();if(index>=cap||seen.has(index))throw Error('Cache permutation');seen.add(index);if(i>=n)continue;const c=cache.add(index*0x60),terrain=c.add(8).readPointer();take(terrain,0x5c,'named terrain descriptor extent');for(const o of [0x18,0x20,0x28])take(c.add(o).readPointer(),4,'vertex RGBA');}
 const combined=new Uint8Array(budget);let offset=0;
 const ranges=chunks.map(c=>{combined.set(new Uint8Array(c.bytes),offset);const row={address:c.address,size:c.size,label:c.label,offset:offset};offset+=c.size;return row;});
 send({kind:'snapshot',phase:phase,invocation:1,runtime:r.toString(),ranges:ranges,total_bytes:budget},combined.buffer);
}
listener=Interceptor.attach(ptr(cfg.entry),{
 onEnter(args){this.selected=false;if(!armed||!args[0].equals(ptr(cfg.runtime)))return;armed=false;this.selected=true;try{snapshot('989870_enter');}catch(e){this.selected=false;send({kind:'failure',error:String(e)});listener.detach();}},
 onLeave(retval){if(!this.selected)return;try{snapshot('989870_leave');send({kind:'complete'});}catch(e){send({kind:'failure',error:String(e)});}finally{listener.detach();}}
});
send({kind:'armed',runtime:cfg.runtime,entry:cfg.entry});
