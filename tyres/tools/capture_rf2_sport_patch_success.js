/* One successful Sport225 ID-5 return, after raw record writes. Read only. */
const cfg=CONFIG,base=ptr(cfg.base),qsa=ptr(cfg.qsa),ctl=ptr(cfg.controller);
const N=49,S=122,COUNT=N*S*2,STATE_BYTES=COUNT*0xb0,SAMPLE_BYTES=N*13*0x20;
let done=false,active=null,hook=null;
function bytes(p,size){if(size<=0||size>2200000||p.compare(ptr('0x10000'))<0||
 p.add(size).compare(ptr('0x800000000000'))>=0)throw Error('Bounded pointer');
 return new Uint8Array(p.readByteArray(size));}
function hex(p,size){return Array.from(bytes(p,size),x=>x.toString(16).padStart(2,'0')).join('');}
function stop(){if(hook){try{hook.detach();}catch(_){}}}
function fail(e){if(done)return;done=true;send({kind:'failure',error:String(e)});stop();}
function identity(running){
 if(!qsa.equals(ctl.add(0x16a8))||!ctl.readPointer().equals(base.add(0xf9ba58))||
    ctl.add(0x23a4).readU8()!==(running?1:0)||qsa.readU8()!==0||
    qsa.add(0x118).readU32()!==2||qsa.add(0x11c).readU32()!==S||
    qsa.add(0xb40).readU32()!==N)throw Error('Controller/QSA identity');
 for(let i=0;i<3;i++){
  const off=[0xac8,0xaf0,0xb18][i],start=qsa.add(off).readPointer(),end=qsa.add(off+8).readPointer();
  if(start.isNull()||end.sub(start).compare(ptr(16))!==0||start.readDouble()!==cfg.axes[i])
   throw Error('QSA axes changed');
 }
 if(!running){const lookup=qsa.add(0xb48).readPointer();
  if(lookup.isNull()||hex(lookup,cfg.compact_hex.length/2)!==cfg.compact_hex)
   throw Error('Initial compact lookup changed');}
}
if(hex(base.add(0x99f260),15)!=='488bc44c8940188950104889480855')
 throw Error('Analyzed automated caller signature differs');
identity(false);
hook=Interceptor.attach(base.add(0x99f260),{
 onEnter(args){
  this.selected=!done&&args[0].equals(qsa)&&args[1].toUInt32()===5;
  if(!this.selected)return;
  try{identity(true);if(active)throw Error('Duplicate ID5 invocation');
   active={thread:this.threadId};}catch(e){fail(e);}
 },
 onLeave(ret){
  if(!this.selected||done)return;
  try{
   if(!active||active.thread!==this.threadId)throw Error('Invocation/thread changed');
   if((ret.toUInt32()&0xff)!==1){active=null;return;}
   identity(true);
   if(qsa.add(0x258).readU32()!==5)throw Error('Completed test ID changed');
   const step=qsa.add(4).readU32();
   if(step<1||step>1000000)throw Error('Unexpected ID5 completion step');
   const state=qsa.add(0x150).readPointer(),stateEnd=qsa.add(0x158).readPointer();
   if(state.isNull()||stateEnd.sub(state).compare(ptr(STATE_BYTES))!==0)
    throw Error('Full state length changed');
   const records=qsa.add(0x3d8).readPointer(),recEnd=qsa.add(0x3e0).readPointer();
   if(records.isNull()||recEnd.sub(records).compare(ptr(10*0xb8))<0||
      records.add(0x80).readU8()!==1)throw Error('Successful raw record unavailable');
   const samples=records.add(0xa0).readPointer(),sampleEnd=records.add(0xa8).readPointer();
   if(samples.isNull()||sampleEnd.sub(samples).compare(ptr(SAMPLE_BYTES))!==0)
    throw Error('Raw sample length changed');
   const ranges=[[qsa,0x400,'qsa_header'],[state,STATE_BYTES,'full_state'],
     [base.add(0x4d1bfb0),0x28,'scheduler_globals'],
     [records,0xb8,'record_header'],[samples,SAMPLE_BYTES,'record_samples']];
   const rows=[],chunks=[];let total=0;
   for(const [p,size,label] of ranges){const data=bytes(p,size);
    rows.push({address:p.toString(),offset:total,size,label});chunks.push(data);total+=size;}
   const raw=new Uint8Array(total);let cursor=0;
   for(const chunk of chunks){raw.set(chunk,cursor);cursor+=chunk.length;}
   done=true;send({kind:'success',test_id:5,thread:this.threadId,qsa:qsa.toString(),
    controller:ctl.toString(),step,nodes:N,sections:S,total_bytes:total,ranges:rows},raw.buffer);
   stop();
  }catch(e){fail(e);}
 }
});
send({kind:'armed',qsa:qsa.toString()});
