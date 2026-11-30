/* One successful Sport225 one-point PatchV1 case 0, test 14. Read-only. */
const cfg=CONFIG,base=ptr(cfg.base),qsa=ptr(cfg.qsa),controller=ptr(cfg.controller);
let done=false;
function fail(e){if(done)return;done=true;send({kind:'failure',error:String(e)});hook.detach();}
function checked(p,n){if(n<=0||n>5300000||p.compare(ptr('0x10000'))<0||p.add(n).compare(ptr('0x800000000000'))>=0)throw Error('Bounded pointer');return p.readByteArray(n);}
function gateAxes(){
 const offsets=[0xac8,0xaf0,0xb18];
 for(let i=0;i<3;i++){
  const b=qsa.add(offsets[i]).readPointer(),e=qsa.add(offsets[i]+8).readPointer();
  if(b.isNull()||e.sub(b).compare(ptr(16))!==0||b.readDouble()!==cfg.axes[i])throw Error('Sport one-point QSA axis');
 }
}
const signature=Array.from(new Uint8Array(checked(base.add(0x99f260),15)),x=>x.toString(16).padStart(2,'0')).join('');
if(signature!=='488bc44c8940188950104889480855')throw Error('Automated caller prologue differs');
if(!qsa.equals(controller.add(0x16a8))||!controller.readPointer().equals(base.add(0xf9ba58)))throw Error('Stale tTool controller/QSA');
gateAxes();
const legacy=qsa.add(0xb48).readPointer();
if(legacy.isNull())throw Error('Missing source legacy lookup');
const compact=new Uint8Array(checked(legacy,cfg.compact_hex.length/2));
for(let i=0;i<compact.length;i++)if(compact[i]!==parseInt(cfg.compact_hex.slice(i*2,i*2+2),16))throw Error('Original compact lookup differs');
const hook=Interceptor.attach(base.add(0x99f260),{onEnter(args){
 this.selected=!done&&args[0].equals(qsa)&&args[1].toUInt32()===14;
 this.thread=this.threadId;
},onLeave(ret){
 if(done||!this.selected||ret.toUInt32()!==1)return;
 try{
  if(qsa.add(0x258).readU32()!==14||qsa.add(0x118).readU32()!==2||
     qsa.add(0x11c).readU32()!==cfg.sections||qsa.add(0xb40).readU32()!==cfg.nodes)
   throw Error('Patch case/dimensions');
  if(qsa.add(0x40).readU8()!==1||qsa.readU8()!==0||controller.add(0x23a4).readU8()!==1)
   throw Error('Automated full-state/fixed-pressure gate');
  gateAxes();
  const profile=qsa.add(0x100).readPointer(),profileEnd=qsa.add(0x108).readPointer();
  if(profile.isNull()||profileEnd.sub(profile).compare(ptr(cfg.nodes*0x2d0))!==0)
   throw Error('Profile vector bound');
  for(let i=0;i<cfg.nodes;i++)for(let j=0;j<3;j++)
   if(profile.add(i*0x2d0+j*8).readDouble()!==cfg.outer_profile[i][j])
    throw Error('Source profile changed');
  const recordBase=qsa.add(0x3d8).readPointer(),recordEnd=qsa.add(0x3e0).readPointer();
  if(recordBase.isNull()||recordEnd.sub(recordBase).compare(ptr(10*0xb8))<0)
   throw Error('Contact record vector bound');
  const dBase=qsa.add(0x978).readPointer(),dEnd=qsa.add(0x980).readPointer();
  const dBytes=cfg.nodes*12*13*4;
  if(dBase.isNull()||dEnd.sub(dBase).compare(ptr(dBytes))!==0)throw Error('Patch D vector bound');
  const entries=[[qsa.add(0x30),0x40,'qsa_test_controls'],
                 [qsa.add(0x3d8),0x28,'qsa_contact_controls'],
                 [qsa.add(0x978),0x18,'qsa_d_vector'],
                 [profile,cfg.nodes*0x2d0,'profile']];
  const sampleBytes=cfg.nodes*13*0x20;
  for(let t=0;t<10;t++){
   const h=recordBase.add(t*0xb8),b=h.add(0xa0).readPointer(),e=h.add(0xa8).readPointer();
   if(h.add(0x80).readU8()!==1||b.isNull()||e.sub(b).compare(ptr(sampleBytes))!==0)
    throw Error('Contact test record gate '+t);
   entries.push([h,0xb8,'record_header_'+t],[b,sampleBytes,'record_samples_'+t]);
  }
  entries.push([dBase,dBytes,'patch_d']);
  let total=0;const rows=[];
  for(const [p,n,label] of entries){const bytes=checked(p,n);rows.push({address:p.toString(),offset:total,size:n,label,bytes});total+=n;}
  if(total>5300000)throw Error('Packet ceiling');
  const raw=new Uint8Array(total);
  for(const r of rows)raw.set(new Uint8Array(r.bytes),r.offset);
  done=true;
  send({kind:'patch',test_id:14,case_index:0,thread:this.thread,qsa:qsa.toString(),
        controller:controller.toString(),nodes:cfg.nodes,sections:cfg.sections,
        total_bytes:total,ranges:rows.map(({bytes,...r})=>r)},raw.buffer);
  hook.detach();
 }catch(e){fail(e);}
}});
send({kind:'armed',qsa:qsa.toString()});
