/* Optional late-candidate admission snapshots. No scan or full pool dump. */
function admissionSnapshot(phase,ids){
 const count=runtime.add(0x700).readU32(),pool=runtime.add(0x708).readPointer();
 const active=runtime.add(0xd68).readU32(),list=runtime.add(0xd70).readPointer();
 if(count!==504||active>504||pool.compare(ptr('0x10000'))<0||
    pool.add(504*0x108).compare(ptr('0x800000000000'))>=0||pool.and(ptr(7)).toUInt32()||
    (active&&list.and(ptr(7)).toUInt32()))throw Error('Admission allocation bound');
 if(ids.length>504||new Set(ids).size!==ids.length||ids.some(x=>!Number.isInteger(x)||x<0||x>=504))throw Error('Candidate ID bound');
 const total=28+active*8+ids.length*52;if(total>33000)throw Error('Admission byte budget');
 const raw=new Uint8Array(total),header=[[runtime.add(0x700),4],[runtime.add(0x708),8],
   [runtime.add(0xd68),4],[runtime.add(0xd70),8]];let offset=0;
 for(const [p,n] of header){raw.set(new Uint8Array(read(p,n)),offset);offset+=n;}
 new DataView(raw.buffer).setUint32(offset,ids.length,true);offset+=4;
 if(active){raw.set(new Uint8Array(read(list,active*8)),offset);offset+=active*8;}
 const seen=new Set();for(let j=0;j<active;j++){
  const p=list.add(j*8).readPointer();if(p.compare(pool)<0||p.sub(pool).compare(ptr(504*0x108))>=0||p.sub(pool).toUInt32()%0x108)throw Error('Active pool membership');
  const id=p.sub(pool).toUInt32()/0x108;if(seen.has(id))throw Error('Duplicate active contact');seen.add(id);
 }
 for(const id of ids){const contact=pool.add(id*0x108),index=contact.add(0x60).readS16();
  if(index< -1||index>=active||index>=0&&!list.add(index*8).readPointer().equals(contact))throw Error('Candidate active index');
  new DataView(raw.buffer).setUint16(offset,id,true);offset+=2;
  raw.set(new Uint8Array(read(contact.add(0x60),2)),offset);offset+=2;
  raw.set(new Uint8Array(read(contact.add(0xc0),48)),offset);offset+=48;
 }
 if(offset!==total)throw Error('Admission payload size');
 return {metadata:{kind:'snapshot',phase,runtime:runtime.toString(),thread:owner,frame:frame.toString(),
   ...pending.info,total_bytes:total,active_count:active,candidate_ids:ids},raw:raw.buffer};
}
function admissionIds(begin,count){const ids=[],seen=new Set();
 for(let j=0;j<count;j++){const id=begin.add(j*64).readU32();if(id>=504)throw Error('Output pool ID bound');
  if(!seen.has(id)){seen.add(id);ids.push(id);}}
 return ids;
}
hooks.push(Interceptor.attach(base.add(0x99127d),{onEnter(){
 if(finished||!pending||!pending.admission||this.threadId!==owner)return;
 try{if(!this.context.rdi.equals(runtime)||!this.context.rbp.equals(frame)||this.context.r14.toUInt32()!==pending.info.ordinal)throw Error('Admission return identity');
  const a=runtime.add(0xdb8).readPointer(),b=runtime.add(0xdc0).readPointer(),s=pending.admission;
  if(!a.equals(s.begin)||!b.equals(s.end))throw Error('Candidate vector changed');
  const post=admissionSnapshot('admission_post',s.ids),pair=[pending.input,pending.output,s.pre,post],n=s.count;
  pending=null;if(n){finish(pair,'nonempty_triangle');return;}
  emptyCount++;if(firstEmpty===null)firstEmpty=pair;
 }catch(e){fail(e);}
}}));
