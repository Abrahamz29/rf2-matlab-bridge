/* First nonempty aab010 result, or explicit all-empty observation. */
const cfg=CONFIG,base=ptr(cfg.base),runtime=ptr(cfg.runtime),hooks=[];
let owner=null,frame=null,pending=null,firstEmpty=null,finished=false,emptyCount=0;
function stop(){for(const h of hooks)h.detach();}
function fail(e){finished=true;send({kind:'failure',error:String(e)});stop();}
function read(p,n){if(n<=0||n>33000||p.compare(ptr('0x10000'))<0||p.add(n).compare(ptr('0x800000000000'))>=0)throw Error('Read bound');return p.readByteArray(n);}
function packet(phase,entries,info){let total=0;const rows=[];
 for(const [p,n,label] of entries){const bytes=read(p,n);rows.push({address:p.toString(),offset:total,size:n,label,bytes});total+=n;}
 if(total>33000)throw Error('Snapshot ceiling');const raw=new Uint8Array(total);for(const x of rows)raw.set(new Uint8Array(x.bytes),x.offset);
 return {metadata:{kind:'snapshot',phase,runtime:runtime.toString(),thread:owner,frame:frame?frame.toString():null,...info,total_bytes:total,ranges:rows.map(({bytes,...x})=>x)},raw:raw.buffer};
}
function finish(pair,result){for(const p of pair)send(p.metadata,p.raw);finished=true;send({kind:'complete',result,empty_triangles:emptyCount});stop();}
for(const s of cfg.signatures){const raw=new Uint8Array(read(base.add(s.rva),s.hex.length/2));if(Array.from(raw,x=>x.toString(16).padStart(2,'0')).join('')!==s.hex)throw Error('Code signature mismatch');}
hooks.push(Interceptor.attach(base.add(0x98f150),{
 onEnter(args){this.chosen=false;if(finished||!args[0].equals(runtime))return;if(owner!==null){fail('Nested invocation');return;}owner=this.threadId;this.chosen=true;},
 onLeave(){if(!this.chosen||finished)return;try{
  if(pending)throw Error('Missing producer return');
  if(firstEmpty){finish(firstEmpty,'all_observed_triangles_empty');return;}
  const a=runtime.add(0xda0).readPointer(),b=runtime.add(0xda8).readPointer();if(!a.equals(b))throw Error('Nonempty triangle list without matching producer hook');
  const p=packet('empty_list',[[runtime.add(0xda0),16,'empty triangle begin/end']],{});finish([p],'empty_triangle_list');
 }catch(e){fail(e);}}
}));
hooks.push(Interceptor.attach(base.add(0x99117c),{onEnter(){
 if(finished||owner===null||this.threadId!==owner||!this.context.rdi.equals(runtime))return;
 try{
  if(pending)throw Error('Unmatched producer');if(frame!==null&&!frame.equals(this.context.rbp))throw Error('Frame identity');frame=this.context.rbp;
  if(!this.context.rcx.equals(runtime.add(0xde8))||!this.context.rsp.add(0x20).readPointer().equals(runtime.add(0xdb8)))throw Error('Producer argument identity');
  const begin=runtime.add(0xda0).readPointer(),end=runtime.add(0xda8).readPointer(),ordinal=this.context.r14.toUInt32();
  if(end.compare(begin)<0||end.sub(begin).compare(ptr(512*8))>0)throw Error('Triangle list bound');const length=end.sub(begin).toUInt32();
  if(length%8||ordinal>=length/8||ordinal!==emptyCount)throw Error('Triangle ordinal/order');
  const primitive=this.context.rsi;if(!begin.add(ordinal*8).readPointer().equals(primitive))throw Error('Primitive membership');
  const positions=[this.context.rdx,this.context.r8,this.context.r9];
  const vertices=this.context.r15.add(0x98).readPointer();
  read(primitive,12);for(let j=0;j<3;j++)if(!positions[j].equals(vertices.add(primitive.add(j*4).readU32()*64+24)))throw Error('Vertex address derivation');
  const info={ordinal,primitive:primitive.toString(),positions:positions.map(p=>p.toString())};
  const entries=[[runtime.add(0xda0),16,'triangle begin/end'],[begin.add(ordinal*8),8,'selected triangle pointer'],[primitive,12,'three vertex indices'],[this.context.r15.add(0x98),8,'vertex allocation pointer']];
  for(const p of positions)entries.push([p,24,'native vertex position']);
  pending={info,input:packet('triangle_input',entries,info),listBegin:begin,listEnd:end};
  if(cfg.accepted_leaves)pending.leaves=beginLeaves();
 }catch(e){fail(e);}
}}));
hooks.push(Interceptor.attach(base.add(0x991181),{onEnter(){
 if(finished||!pending||this.threadId!==owner||!this.context.rdi.equals(runtime))return;
 try{
  if(!this.context.rbp.equals(frame)||!this.context.rsi.equals(ptr(pending.info.primitive)))throw Error('Producer return identity');
  if(!runtime.add(0xda0).readPointer().equals(pending.listBegin)||!runtime.add(0xda8).readPointer().equals(pending.listEnd))throw Error('Triangle list changed');
  const begin=runtime.add(0xdb8).readPointer(),end=runtime.add(0xdc0).readPointer();
  if(end.compare(begin)<0||end.sub(begin).compare(ptr(504*64))>0)throw Error('Output count bound');const size=end.sub(begin).toUInt32();
  if(size%64||!begin.and(ptr(7)).isNull()||runtime.add(0x700).readU32()!==504)throw Error('Output layout/pool gate');
  const entries=[[runtime.add(0xdb8),16,'candidate begin/end'],[runtime.add(0x700),4,'pool count']];if(size)entries.push([begin,size,'candidate records']);
  const output=packet('triangle_output',entries,{...pending.info,record_count:size/64});
  if(cfg.admission){const ids=admissionIds(begin,size/64),pre=admissionSnapshot('admission_pre',ids);
   pending.output=output;pending.admission={begin,end,count:size/64,ids,pre};return;}
  const pair=[pending.input];
  if(cfg.accepted_leaves)pair.push(finishLeaves(size/64));
  pair.push(output);pending=null;
  if(size){finish(pair,'nonempty_triangle');return;}emptyCount++;if(firstEmpty===null)firstEmpty=pair;
 }catch(e){fail(e);}
}}));
send({kind:'armed',runtime:runtime.toString()});
