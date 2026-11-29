/* Optional extension: accepted leaf inputs only, no tree walking. */
function beginLeaves(){
 const header=read(runtime.add(0xde8),40),root=runtime.add(0xde8).readPointer();
 const nodes=runtime.add(0xdf0).readU32(),segments=runtime.add(0xdf8).readPointer(),map=runtime.add(0xe08).readPointer();
 if(nodes<1||nodes>2048||root.and(ptr(7)).toUInt32()||segments.and(ptr(7)).toUInt32()||map.and(ptr(1)).toUInt32())throw Error('Leaf container bounds');
 return {header,root,nodes,segments,map,rows:[],helperFrame:null};
}
function finishLeaves(count){
 const s=pending.leaves;if(s.rows.length!==count)throw Error('Partial accepted leaves');
 const now=new Uint8Array(read(runtime.add(0xde8),40)),old=new Uint8Array(s.header);
 if(now.some((x,i)=>x!==old[i]))throw Error('Leaf header changed');
 const raw=new Uint8Array(40+82*count);raw.set(old);s.rows.forEach((r,i)=>raw.set(r.bytes,40+82*i));
 return {metadata:{kind:'snapshot',phase:'accepted_leaves',runtime:runtime.toString(),thread:owner,frame:frame.toString(),...pending.info,
 total_bytes:raw.length,record_count:count,helper_frame:s.helperFrame?s.helperFrame.toString():null,
 rows:s.rows.map(({bytes,...r})=>r),ranges:[]},raw:raw.buffer};
}
hooks.push(Interceptor.attach(base.add(0xaab7d5),{onEnter(){
 if(finished||!pending||this.threadId!==owner)return;
 try{
 const c=this.context,s=pending.leaves;
 if(!c.r11.equals(runtime.add(0xde8))||!c.rsi.equals(runtime.add(0xdb8)))throw Error('Leaf owner');
 if(s.helperFrame!==null&&!s.helperFrame.equals(c.rbp))throw Error('Leaf helper frame');s.helperFrame=c.rbp;
 if(!c.r12.equals(ptr(pending.info.positions[0]))||!c.r9.equals(ptr(pending.info.positions[1]))||!c.r10.equals(ptr(pending.info.positions[2])))throw Error('Leaf triangle identity');
 if(s.rows.length>=504||c.r13.compare(s.root)<0||c.r13.sub(s.root).compare(ptr(s.nodes*32))>=0||c.r13.sub(s.root).toUInt32()%32)throw Error('Leaf node membership');
 const leaf=read(c.r13,32),n=c.r13.add(24).readU32(),start=c.r13.add(28).readU32(),j=c.r15.toUInt32(),index=start+j;
 if(n<1||n>504||start+n>504||j>=n||!c.r14.equals(s.segments.add(index*48)))throw Error('Leaf segment bound');
 const segment=read(c.r14,48),idAddress=s.map.add(index*2),id=read(idAddress,2);
 if(idAddress.readU16()>=504)throw Error('Pool ID bound');
 for(let k=0;k<6;k++)if(!Number.isFinite(c.r14.add(k*8).readDouble()))throw Error('Nonfinite endpoint');
 const b=runtime.add(0xdb8).readPointer(),e=runtime.add(0xdc0).readPointer();
 if(!e.equals(b.add((s.rows.length+1)*64)))throw Error('Leaf output order');
 const bytes=new Uint8Array(82);bytes.set(new Uint8Array(leaf));bytes.set(new Uint8Array(segment),32);bytes.set(new Uint8Array(id),80);
 s.rows.push({leaf:c.r13.toString(),segment:c.r14.toString(),id_address:idAddress.toString(),local_ordinal:j,index,bytes});
 }catch(e){fail(e);}
}}));
