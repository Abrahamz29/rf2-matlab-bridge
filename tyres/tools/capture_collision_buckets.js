/* One source-gated collision invocation, first nonempty terrain row only. */
const cfg=CONFIG,base=ptr(cfg.base),runtime=ptr(cfg.runtime),hooks=[];
let owner=null,frame=null,origin=null,originAddress=null,row=0,seenRows=0,selected=null,finished=false;
const diagnostics={entry_matches:0,origin_hits:0,origin_matches:0,input_hits:0,input_matches:0,output_hits:0,output_matches:0,rows:[]};
function stop(){for(const h of hooks)h.detach();}
function failure(e){finished=true;send({kind:'failure',error:String(e),diagnostics});stop();}
function matching(context,thread,name){
 diagnostics[name+'_hits']++;
 const ok=!finished&&owner!==null&&thread===owner&&context.rdi.equals(runtime);
 if(ok)diagnostics[name+'_matches']++;
 return ok;
}
function valid(p,n){if(n<=0||n>40000||p.compare(ptr('0x10000'))<0||p.add(n).compare(ptr('0x800000000000'))>=0)throw Error('Read bounds');}
function capture(name,entries,info){let offset=0;const chunks=[];
 for(const e of entries){valid(e.p,e.n);const bytes=e.bytes||e.p.readByteArray(e.n);chunks.push({address:e.p.toString(),size:e.n,offset,label:e.label,bytes});offset+=e.n;}
 if(offset>40000)throw Error('Row byte budget');const data=new Uint8Array(offset);
 for(const c of chunks)data.set(new Uint8Array(c.bytes),c.offset);
 send({kind:'snapshot',phase:name,runtime:runtime.toString(),thread:owner,frame:frame.toString(),row,
       ...info,total_bytes:offset,ranges:chunks.map(({bytes,...c})=>c)},data.buffer);
}
// Verify exact loaded instruction bytes before installing any hook.
for(const s of cfg.signatures){const got=new Uint8Array(base.add(s.rva).readByteArray(s.hex.length/2));
 const hex=Array.from(got,x=>x.toString(16).padStart(2,'0')).join('');if(hex!==s.hex)throw Error('Code signature mismatch at '+s.rva);}
hooks.push(Interceptor.attach(base.add(0x98f150),{
 onEnter(args){this.selected=false;if(finished||!args[0].equals(runtime))return;if(owner!==null){failure('Nested collision invocation');return;}owner=this.threadId;this.selected=true;diagnostics.entry_matches++;},
 onLeave(){if(this.selected&&!finished)failure('No complete nonempty row in matching invocation');}
}));
hooks.push(Interceptor.attach(base.add(0x9907c9),{onEnter(){
 if(!matching(this.context,this.threadId,'origin'))return;
 try{if(selected)throw Error('Unfinished row');if(++seenRows>6)throw Error('Terrain row ceiling');
  if(frame!==null&&!frame.equals(this.context.rbp))throw Error('Frame changed');frame=this.context.rbp;
  originAddress=this.context.rax.sub(0x138);row=this.context.r14.toUInt32();
  if(row>35||row%7||!originAddress.equals(frame.add(0x420+row*24)))throw Error('Terrain row source address');
  valid(originAddress,8);origin=originAddress.readByteArray(8);
 }catch(e){failure(e);}
}}));
hooks.push(Interceptor.attach(base.add(0x9908c4),{onEnter(){
 if(!matching(this.context,this.threadId,'input'))return;
 try{if(frame===null||!this.context.rbp.equals(frame)||origin===null)throw Error('Missing row origin');
  const start=frame.add(0x1b20),end=this.context.rax;
  if(end.compare(start)<0||end.sub(start).compare(ptr(504*4))>0)throw Error('Sample list bounds');
  const bytes=end.sub(start).toUInt32();if(bytes%4)throw Error('Sample list alignment');const n=bytes/4;
  if(diagnostics.rows.length>=6)throw Error('Input row telemetry ceiling');diagnostics.rows.push({row,sample_count:n});
  if(n===0)return;
  const segments=runtime.add(0xdf8).readPointer(),mapping=runtime.add(0xe00).readPointer();
  if(!segments.and(ptr(7)).isNull()||!mapping.and(ptr(1)).isNull())throw Error('Array alignment');valid(mapping,1008);
  const permitted=new Set();for(let i=0;i<504;i++)permitted.add(mapping.add(i*2).readU16());
  const ids=[];for(let i=0;i<n;i++){const id=start.add(i*4).readU32();if(!permitted.has(id))throw Error('Uninitialized segment index');ids.push(id);}
  const entries=[{p:originAddress,n:8,label:'native row origin',bytes:origin},{p:start,n:bytes,label:'aaac90 sample indices'},
   {p:runtime.add(0x728),n:8,label:'inverse row spacing'},{p:runtime.add(0xdf8),n:16,label:'segment and mapping pointers'},
   {p:mapping,n:1008,label:'504 segment mapping'}];
  for(const id of new Set(ids))entries.push({p:segments.add(id*48),n:48,label:'referenced six-double segment'});
  selected={n,start,segments,mapping};capture('bucket_input',entries,{sample_count:n,origin_address:originAddress.toString(),segment_pointer:segments.toString(),mapping_pointer:mapping.toString()});
 }catch(e){failure(e);}
}}));
hooks.push(Interceptor.attach(base.add(0x990a66),{onEnter(){
 if(!matching(this.context,this.threadId,'output')||!selected)return;
 try{if(!this.context.rbp.equals(frame))throw Error('Frame changed');
  if(!runtime.add(0xdf8).readPointer().equals(selected.segments)||!runtime.add(0xe00).readPointer().equals(selected.mapping))throw Error('Array identity changed');
  const entries=[{p:frame,n:48,label:'six bucket starts'},{p:frame.add(0x50),n:48,label:'six bucket ends'}];
  for(let j=0;j<6;j++){
   const start=frame.add(j*8).readPointer(),end=frame.add(0x50+j*8).readPointer(),expected=selected.start.add((j+1)*selected.n*4);
   if(!start.equals(expected)||end.compare(start)<0||end.sub(start).compare(ptr(selected.n*4))>0)throw Error('Bucket slab bounds');
   const length=end.sub(start).toUInt32();if(length%4)throw Error('Bucket end alignment');if(length)entries.push({p:start,n:length,label:'ordered bucket '+j});
  }
  capture('bucket_output',entries,{sample_count:selected.n});finished=true;send({kind:'complete'});stop();
 }catch(e){failure(e);}
}}));
send({kind:'armed',runtime:runtime.toString()});
