/* Prepared instrumentation: exact source-gated body, one ordered impulse/drift. */
const cfg=CONFIG;
let phase=0,owner=null,failed=false;const hooks=[];
function stop(){for(const h of hooks)h.detach();}
function failure(e){failed=true;send({kind:'failure',error:String(e)});stop();}
function snapshot(name){
 const b=ptr(cfg.body),chunks=[];let offset=0;
 for(const [off,n,label] of [[0x10,0x30,'force velocity'],[0x40,0x18,'position'],[0x58,0x38,'inverse mass and tensor'],[0x90,0x48,'orientation'],[0xd8,4,'counter'],[0xe0,0x78,'omega inverse principal momentum torque principal']]){
  const p=b.add(off),bytes=p.readByteArray(n);chunks.push({address:p.toString(),size:n,offset,label,bytes});offset+=n;
 }
 const data=new Uint8Array(offset);for(const c of chunks)data.set(new Uint8Array(c.bytes),c.offset);
 send({kind:'snapshot',phase:name,body:b.toString(),ranges:chunks.map(({bytes,...r})=>r),total_bytes:offset},data.buffer);
}
hooks.push(Interceptor.attach(ptr(cfg.impulse),{
 onEnter(args){this.selected=false;if(failed||phase!==0||!args[0].equals(ptr(cfg.body)))return;owner=this.threadId;this.selected=true;phase=1;try{snapshot('impulse_enter');}catch(e){failure(e);}},
 onLeave(){if(!this.selected||failed)return;try{snapshot('impulse_leave');phase=2;}catch(e){failure(e);}}
}));
hooks.push(Interceptor.attach(ptr(cfg.drift),{
 onEnter(args){this.selected=false;if(failed||phase!==2||this.threadId!==owner||!args[0].equals(ptr(cfg.body)))return;this.selected=true;phase=3;try{snapshot('drift_enter');}catch(e){failure(e);}},
 onLeave(){if(!this.selected||failed)return;try{if(phase!==4)throw Error('Missing drift dt observation');snapshot('drift_leave');phase=5;send({kind:'complete'});}catch(e){failure(e);}finally{stop();}}
}));
// ab3790+6e: MOVSD[RSP+38],XMM1 has completed, before first MULSD.
hooks.push(Interceptor.attach(ptr(cfg.drift_dt),{
 onEnter(){if(failed||phase!==3||this.threadId!==owner||!this.context.rbx.equals(ptr(cfg.body)))return;
  try{const dt=this.context.rsp.add(0x38).readDouble();if(!Number.isFinite(dt)||dt<=0||dt!==cfg.expected_dt)throw Error('Actual drift dt differs from gated SingleTimestep');phase=4;send({kind:'dt',value:dt,address:this.context.rsp.add(0x38).toString(),source:'ab37f8 stack store; observed atab37fe'});}catch(e){failure(e);}
 }
}));
send({kind:'armed',body:cfg.body});
