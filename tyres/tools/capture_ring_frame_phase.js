/* Exact-runtime caller tail, bounded named fields, no target calls. */
const cfg=CONFIG;let phase=0,owner=null,frame=null,accel=null;const hooks=[];
function stop(){for(const h of hooks)h.detach();}
function fail(e){phase=-1;send({kind:'failure',error:String(e)});stop();}
function snapshot(name){
 const r=ptr(cfg.runtime),b=r.add(0xe10),chunks=[];let total=0;
 function add(p,n,label){const bytes=p.readByteArray(n);chunks.push({address:p.toString(),size:n,offset:total,label,bytes});total+=n;}
 for(const [off,n] of [[0x10,0x30],[0x40,0x18],[0x58,0x38],[0x90,0x48],[0xd8,4],[0xe0,0x78]])add(b.add(off),n,'rigid state');
 add(r.add(0xe18),8,'mass');add(r.add(0x13d2),1,'enabled');
 for(let i=0;i<8;i++)add(r.add(0x420+i*0x60),24,'sector first moments');
 add(accel,24,'external acceleration');
 const bytes=new Uint8Array(total);for(const c of chunks)bytes.set(new Uint8Array(c.bytes),c.offset);
 send({kind:'snapshot',phase:name,runtime:r.toString(),body:b.toString(),acceleration:accel.toString(),frame:frame.toString(),ranges:chunks.map(({bytes,...c})=>c),total_bytes:total},bytes.buffer);
}
hooks.push(Interceptor.attach(ptr(cfg.enter),{onEnter(){
 if(phase!==0||!this.context.rdi.equals(ptr(cfg.runtime)))return;
 try{
  if(ptr(cfg.runtime).add(0x13d2).readU8()===0)throw Error('Enabled caller tail required');
  owner=this.threadId;frame=this.context.rbp;
  // 9acf53 loads argument7 from RBP+7f, then reads exactly three doubles.
  accel=frame.add(0x7f).readPointer();if(accel.isNull())throw Error('Null acceleration pointer');
  snapshot('frame_enter');phase=1;
 }catch(e){fail(e);}
}}));
hooks.push(Interceptor.attach(ptr(cfg.drift_dt),{onEnter(){
 if(phase!==1||this.threadId!==owner||!this.context.rbx.equals(ptr(cfg.body)))return;
 try{const dt=this.context.rsp.add(0x38).readDouble();if(!Number.isFinite(dt)||dt<=0||dt!==cfg.expected_dt)throw Error('Native dt mismatch');
  send({kind:'dt',value:dt,source:'native ab3790 stack spill observed at ab37fe'});phase=2;
 }catch(e){fail(e);}
}}));
hooks.push(Interceptor.attach(ptr(cfg.leave),{onEnter(){
 if(phase<1||this.threadId!==owner||!this.context.rdi.equals(ptr(cfg.runtime)))return;
 try{if(phase!==2||!this.context.rbp.equals(frame)||!frame.add(0x7f).readPointer().equals(accel))throw Error('Tail identity/order changed');
  snapshot('frame_leave');phase=3;send({kind:'complete'});
 }catch(e){fail(e);}finally{stop();}
}}));
send({kind:'armed',body:cfg.body});
