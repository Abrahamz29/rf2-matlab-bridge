/* One source-gated 98f150 invocation; read only, bounded prepared segment oracle. */
const cfg=CONFIG,base=ptr(cfg.base),runtime=ptr(cfg.runtime),hooks=[];
const TABLE=base.add(0x1645b50),PROFILE=runtime.add(0x1080),HEADER=runtime.add(0xdf8);
let owner=null,frame=null,stack=null,selected=false,finished=false,inputCopies=null,segments=null,mapping=null;
function stop(){for(const h of hooks)h.detach();}
function fail(error){if(finished)return;finished=true;send({kind:'failure',error:String(error)});stop();}
function bounded(p,n){if(n<=0||n>25000||p.compare(ptr('0x10000'))<0||
 p.add(n).compare(ptr('0x800000000000'))>=0)throw Error('Pointer/byte bound');}
function bytes(p,n){bounded(p,n);return new Uint8Array(p.readByteArray(n));}
function firstChanged(a,b){if(a.length!==b.length)throw Error('Byte count changed');
 for(let i=0;i<a.length;i++)if(a[i]!==b[i])return i;return -1;}
function emit(phase,items,extra={}){let total=0;const ranges=[],chunks=[];
 for(const [p,n,label] of items){const b=bytes(p,n);ranges.push({address:p.toString(),size:n,offset:total,label});
  chunks.push(b);total+=n;}
 if(total>25000)throw Error('Phase budget');const data=new Uint8Array(total);let offset=0;
 for(const c of chunks){data.set(c,offset);offset+=c.length;}
 send({kind:'snapshot',phase,runtime:runtime.toString(),thread:owner,frame:frame.toString(),stack:stack.toString(),
       total_bytes:total,ranges,...extra},data.buffer);
 return chunks;
}
function matching(context,thread){return !finished&&selected&&thread===owner&&context.rdi.equals(runtime);}
// Only the authorized loaded code variant may be instrumented.
for(const sig of cfg.signatures){const b=bytes(base.add(sig.rva),sig.hex.length/2);
 const hex=Array.from(b,x=>x.toString(16).padStart(2,'0')).join('');
 if(hex!==sig.hex)throw Error('Code signature mismatch '+sig.rva);}
hooks.push(Interceptor.attach(base.add(0x98f150),{
 onEnter(args){this.selected=false;if(finished||!args[0].equals(runtime))return;
  if(owner!==null){fail('Nested matching invocation');return;}
  owner=this.threadId;selected=true;this.selected=true;},
 onLeave(){if(this.selected&&!finished)fail('Matching invocation returned without complete segment capture');}
}));
hooks.push(Interceptor.attach(base.add(0x98f4a6),{onEnter(){
 if(!matching(this.context,this.threadId))return;
 try{if(frame!==null)throw Error('Duplicate predicted-frame hook');
  stack=this.context.rbp;frame=stack.add(0x2b8);
  const p=HEADER.readPointer(),m=HEADER.add(8).readPointer();bounded(p,504*48);bounded(m,504*2);
  if(!p.and(ptr(7)).isNull()||!m.and(ptr(1)).isNull())throw Error('Segment/map alignment');
  const seen=new Set();for(let i=0;i<504;i++){const value=m.add(i*2).readU16();
   if(value>=504||seen.has(value))throw Error('e00 is not complete permutation');seen.add(value);}
  segments=p;mapping=m;
  const items=[[PROFILE,112,'seven Runtime52 float32 profiles'],
   [frame.add(0x40),24,'predicted frame position'],
   [frame.add(0x90),72,'predicted frame orientation'],
   [runtime.add(0x710),8,'runtime710 depth'],
   [stack.add(0x5350),8,'fifth argument'],
   [TABLE,3456,'72 angle pairs in 432-double table'],
   [HEADER,16,'df8 and e00 pointers'],[m,1008,'e00 uint16 permutation']];
  inputCopies=emit('producer_input',items);
 }catch(e){fail(e);}
}}));
hooks.push(Interceptor.attach(base.add(0x9904a5),{onEnter(){
 if(!matching(this.context,this.threadId))return;
 try{if(frame===null||!this.context.rbp.equals(stack)||inputCopies===null)throw Error('Frame/invocation mismatch');
  const now=[[PROFILE,112],[frame.add(0x40),24],[frame.add(0x90),72],
   [runtime.add(0x710),8],[stack.add(0x5350),8],[TABLE,3456],[HEADER,16],[mapping,1008]];
  const names=['seven Runtime52 float32 profiles','predicted frame position',
   'predicted frame orientation','runtime710 depth','fifth-argument stack slot',
   '72 angle pairs in 432-double table','df8 and e00 pointers','e00 uint16 permutation'];
  let stackReuse=-1;
  for(let i=0;i<now.length;i++){
   const difference=firstChanged(bytes(now[i][0],now[i][1]),inputCopies[i]);
   // 98fbca deliberately reuses RBP+5350 as a profile-6 scratch double.
   // The original fifth arg was read at 98f4a6 and preserved in input.bin.
   if(i===4){stackReuse=difference;continue;}
   if(difference>=0)throw Error('Producer input changed: '+names[i]+' byte '+difference);
  }
  if(!HEADER.readPointer().equals(segments)||!HEADER.add(8).readPointer().equals(mapping))throw Error('Pointer identity changed');
  emit('producer_output',[[segments,504*48,'504 six-double df8 segments'],
                          [HEADER,16,'df8 and e00 pointers']],
       {fifth_argument_stack_reused:stackReuse>=0,first_reused_byte:stackReuse});
  finished=true;send({kind:'complete',runtime:runtime.toString(),thread:owner,
                      frame:frame.toString(),stack:stack.toString()});stop();
 }catch(e){fail(e);}
}}));
send({kind:'armed',runtime:runtime.toString()});
