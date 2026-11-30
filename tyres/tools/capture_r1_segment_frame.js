/* One source-gated 98f150→ab3790 prediction, read-only and byte-bounded. */
const cfg=CONFIG,base=ptr(cfg.base),runtime=ptr(cfg.runtime),hooks=[];
let phase=0,owner=null,copy=null,callerReturn=null,finished=false,calls=0,skippedZero=0;
function stop(){for(const h of hooks)try{h.detach();}catch(_){}}
function fail(error){if(finished)return;finished=true;send({kind:'failure',error:String(error)});stop();}
function bytes(p,n){
 if(n<=0||n>656||p.compare(ptr('0x10000'))<0||p.add(n).compare(ptr('0x800000000000'))>=0)
  throw Error('Frame pointer/byte bound');
 return new Uint8Array(p.readByteArray(n));
}
function emit(name,items){
 const ranges=[],chunks=[];let offset=0;
 for(const [p,n,label] of items){const data=bytes(p,n);ranges.push({address:p.toString(),offset,size:n,label});
  chunks.push(data);offset+=n;}
 if(offset>656)throw Error('Frame packet ceiling');
 const raw=new Uint8Array(offset);let pos=0;
 for(const chunk of chunks){raw.set(chunk,pos);pos+=chunk.length;}
 send({kind:'snapshot',phase:name,runtime:runtime.toString(),thread:owner,
       copy:copy.toString(),caller_return:callerReturn.toString(),
       total_bytes:offset,ranges},raw.buffer);
}
for(const signature of cfg.signatures){
 const raw=bytes(base.add(signature.rva),signature.hex.length/2);
 const actual=Array.from(raw,x=>x.toString(16).padStart(2,'0')).join('');
 if(actual!==signature.hex)throw Error('Frame code signature '+signature.rva);
}
hooks.push(Interceptor.attach(base.add(0x98f150),{
 onEnter(args){this.selected=false;
  if(finished||!args[0].equals(runtime)||!this.returnAddress.equals(base.add(0x9acbdb)))return;
  try{
   if(phase!==0||owner!==null)throw Error('Duplicate frame caller');
   calls++;if(calls>cfg.maxFrameCalls)throw Error('Positive frame scan bound');
   owner=this.threadId;callerReturn=this.returnAddress;phase=1;this.selected=true;
  }catch(e){fail(e);}
 },
 onLeave(){if(!this.selected||finished)return;
  if(phase===6&&cfg.requirePositiveDt){phase=0;owner=null;copy=null;callerReturn=null;return;}
  fail('Frame caller returned before nested drift completed');}
}));
hooks.push(Interceptor.attach(base.add(0xab3790),{
 onEnter(args){this.selected=false;
  if(finished||phase!==1||this.threadId!==owner)return;
  try{
   if(!this.returnAddress.equals(base.add(0x98f4a6)))throw Error('Drift callsite mismatch');
   copy=args[0];if(copy.isNull()||!copy.and(ptr(7)).isNull())throw Error('Copied body pointer');
   phase=2;this.selected=true;
  }catch(e){fail(e);}
 },
 onLeave(){if(!this.selected||finished)return;
  try{
   if(phase===5&&cfg.requirePositiveDt){phase=6;return;}
   if(phase!==3||this.threadId!==owner)throw Error('Drift leave order/thread');
   emit('post',[[copy.add(0x10),0x148,'predicted_body']]);
   phase=4;finished=true;
   send({kind:'complete',runtime:runtime.toString(),thread:owner,
         copy:copy.toString(),caller_return:callerReturn.toString(),
         frame_calls:calls,skipped_zero:skippedZero});stop();
  }catch(e){fail(e);}
 }
}));
hooks.push(Interceptor.attach(base.add(0xab37fe),{onEnter(){
 if(finished||phase!==2||this.threadId!==owner)return;
 try{
  if(!this.context.rbx.equals(copy))throw Error('Drift body changed before dt spill');
  const at=this.context.rsp.add(0x38),dt=at.readDouble();
  if(!Number.isFinite(dt)||dt<0||dt>0.1)throw Error('Drift duration outside bounded domain');
  if(cfg.requirePositiveDt&&dt===0){skippedZero++;phase=5;return;}
  emit('pre',[[runtime.add(0xe20),0x148,'runtime_body'],
              [copy.add(0x10),0x148,'copied_body']]);
  emit('dt',[[at,8,'drift_duration']]);phase=3;
 }catch(e){fail(e);}
}}));
send({kind:'armed',runtime:runtime.toString()});
