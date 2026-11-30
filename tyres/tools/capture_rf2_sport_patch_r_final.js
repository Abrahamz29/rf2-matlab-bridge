/* Sport225 Case-0 final R and its native source records, one invocation. Read only. */
const cfg=CONFIG,base=ptr(cfg.base),qsa=ptr(cfg.qsa),ctl=ptr(cfg.controller);
const N=49,HEADER=0xb8,TESTS=10,PACKET=0x80+TESTS*HEADER+4*8;
let done=false,hook=null;
function fail(e){if(done)return;done=true;send({kind:'failure',error:String(e)});if(hook)hook.detach();}
function read(p,n){if(n<1||n>PACKET||p.compare(ptr('0x10000'))<0||
 p.add(n).compare(ptr('0x800000000000'))>=0)throw Error('Bounded pointer');
 return new Uint8Array(p.readByteArray(n));}
function hex(p,n){return Array.from(read(p,n),v=>v.toString(16).padStart(2,'0')).join('');}
function identity(running){
 if(!qsa.equals(ctl.add(0x16a8))||!ctl.readPointer().equals(base.add(0xf9ba58))||
    ctl.add(0x23a4).readU8()!==(running?1:0)||qsa.readU8()!==0||
    qsa.add(0x118).readU32()!==2||qsa.add(0x11c).readU32()!==122||
    qsa.add(0xb40).readU32()!==N)throw Error('Controller/QSA identity');
 for(let i=0;i<3;i++){
  const off=[0xac8,0xaf0,0xb18][i],b=qsa.add(off).readPointer(),e=qsa.add(off+8).readPointer();
  if(b.isNull()||e.sub(b).compare(ptr(16))!==0||b.readDouble()!==cfg.axes[i])
   throw Error('QSA axis changed');
 }
 if(!running){const lookup=qsa.add(0xb48).readPointer();
  if(lookup.isNull()||hex(lookup,cfg.compact_hex.length/2)!==cfg.compact_hex)
   throw Error('Initial compact lookup changed');}
}
if(hex(base.add(0x99f260),15)!=='488bc44c8940188950104889480855')
 throw Error('Automated caller signature differs');
identity(false);
hook=Interceptor.attach(base.add(0x99f260),{
 onEnter(args){this.selected=!done&&args[0].equals(qsa)&&args[1].toUInt32()===14;
  if(this.selected)this.thread=this.threadId;},
 onLeave(ret){if(!this.selected||done)return;
  try{
   if(this.thread!==this.threadId)throw Error('Invocation/thread changed');
   if((ret.toUInt32()&0xff)!==1)return;
   identity(true);
   if(qsa.add(0x258).readU32()!==14||qsa.add(0x40).readU8()!==1)
    throw Error('Completed Case-0 gate');
   const record=qsa.add(0x3d8).readPointer(),end=qsa.add(0x3e0).readPointer();
   if(record.isNull()||end.sub(record).compare(ptr(TESTS*HEADER))<0)
    throw Error('Ten-record vector bound');
   const out=new Uint8Array(PACKET);out.set(read(qsa.add(0x3f8),0x80),0);
   for(let i=0;i<TESTS;i++){
    const h=record.add(i*HEADER),s=h.add(0xa0).readPointer(),e=h.add(0xa8).readPointer();
    if(h.add(0x80).readU8()!==1||s.isNull()||e.sub(s).compare(ptr(N*13*0x20))!==0)
     throw Error('Contact record gate '+i);
    out.set(read(h,HEADER),0x80+i*HEADER);
    if(i===0||i===9){
     const slot=i===0?0:2;
     for(const [j,node] of [Math.floor((N-1)/2),Math.floor(N/2)].entries())
      out.set(read(s.add(node*0x1a0+0xc0),8),
       0x80+TESTS*HEADER+(slot+j)*8);
    }
   }
   done=true;send({kind:'patch_r_final',test_id:14,case_index:0,
    thread:this.thread,qsa:qsa.toString(),controller:ctl.toString(),
    record_address:record.toString(),total_bytes:PACKET},out.buffer);hook.detach();
  }catch(e){fail(e);}
 }
});
send({kind:'armed',qsa:qsa.toString()});
