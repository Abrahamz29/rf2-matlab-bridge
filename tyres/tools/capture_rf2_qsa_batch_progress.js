/* Eight consecutive Fy convergence barriers at the sole verified automated callsite. */
const cfg=CONFIG,base=ptr(cfg.base),qsa=ptr(cfg.qsa),controller=ptr(cfg.controller);
const globals=[['previous_mean',0x4d1bfb0,8],['previous_previous_mean',0x4d1bfb8,8],
 ['reference_mean',0x4d1bfc0,8],['counter',0x4d1bfc8,4],['stagnant_samples',0x4d1bfd0,4]];
let done=false,seen=0,thread=null,state=null,profile=null,previousStep=null;
function fail(e){if(done)return;done=true;send({kind:'failure',error:String(e)});hook.detach();}
function checked(p,n){if(n<=0||n>5200000||p.compare(ptr('0x10000'))<0||p.add(n).compare(ptr('0x800000000000'))>=0)throw Error('Bounded pointer');return p.readByteArray(n);}
function sameProfile(p){for(let i=0;i<69;i++)for(let j=0;j<3;j++)if(p.add(i*0x2d0+j*8).readDouble()!==cfg.outer_profile[i][j])throw Error('R1 profile changed');}
function hexAt(rva,n){return Array.from(new Uint8Array(checked(base.add(rva),n)),x=>x.toString(16).padStart(2,'0')).join('');}
if(hexAt(0x99f260,15)!==cfg.existing_hook_prologue)throw Error('Matrix recorder prologue changed');
if(hexAt(0x9a46b0,15)!=='40534883ec30440fb6190f29742420')throw Error('Convergence function prologue differs');
if(hexAt(0x9a0b17,12)!=='e8943b0000660f2f0564a966')throw Error('Convergence callsite differs');
if(!qsa.equals(controller.add(0x16a8))||!controller.readPointer().equals(base.add(0xf9ba58)))throw Error('Stale tTool controller/QSA');
const hook=Interceptor.attach(base.add(0x9a46b0),{onEnter(args){
 this.selected=!done&&args[0].equals(qsa)&&this.returnAddress.equals(base.add(0x9a0b1c))&&qsa.add(0x258).readU32()===3;
 if(this.selected)this.entryThread=this.threadId;
},onLeave(ret){
 if(done||!this.selected)return;
 try{
  if(thread===null)thread=this.entryThread;
  if(this.entryThread!==thread)throw Error('Fy worker thread changed');
  if(qsa.add(0x258).readU32()!==3||qsa.readU8()!==0||qsa.add(0x40).readU8()!==1||controller.add(0x23a4).readU8()!==1)throw Error('Fy automated full-state gate');
  if(qsa.add(0x118).readU32()!==2||qsa.add(0x11c).readU32()!==210||qsa.add(0xb40).readU32()!==69)throw Error('QSA dimensions');
  const sb=qsa.add(0x150).readPointer(),se=qsa.add(0x158).readPointer(),pb=qsa.add(0x100).readPointer(),pe=qsa.add(0x108).readPointer();
  if(se.sub(sb).compare(ptr(28980*0xb0))!==0||pe.sub(pb).compare(ptr(69*0x2d0))!==0)throw Error('State/profile length');
  if(state!==null&&!sb.equals(state)||profile!==null&&!pb.equals(profile))throw Error('State/profile allocation changed');state=sb;profile=pb;sameProfile(pb);
  const step=qsa.add(4).readU32();
  if(previousStep!==null&&step!==previousStep+100)throw Error('Batch step counter not consecutive');previousStep=step;
  const entries=[[qsa,0x2a0,'qsa_header'],[qsa.add(0xa88),8,'total_mass'],[sb,28980*0xb0,'states']];
  for(const [name,rva,n] of globals)entries.push([base.add(rva),n,name]);
  let total=0;const rows=[];for(const [p,n,label] of entries){const bytes=checked(p,n);rows.push({address:p.toString(),offset:total,size:n,label,bytes});total+=n;}
  if(total>5300000)throw Error('Packet ceiling');
  const raw=new Uint8Array(total);for(const row of rows)raw.set(new Uint8Array(row.bytes),row.offset);
  const stateView=new DataView(rows[2].bytes),count=28980;
  let peak=0,sum=0;
  for(let i=0;i<count;i++){const j=i*0xb0,x=stateView.getFloat64(j,true),y=stateView.getFloat64(j+8,true),z=stateView.getFloat64(j+16,true);
   if(!Number.isFinite(x)||!Number.isFinite(y)||!Number.isFinite(z))throw Error('Nonfinite native force');
   const magnitude=Math.sqrt((x*x+y*y)+z*z);peak=Math.max(peak,magnitude);sum+=magnitude;}
  const mass=qsa.add(0xa88).readDouble(),residual=peak+sum/count,threshold=(mass+8)*0.001;
  if(!Number.isFinite(mass)||mass<=0||!Number.isFinite(residual))throw Error('Invalid convergence values');
  const criterionComplete=residual<=threshold;
  const meta={kind:'batch',ordinal:seen,test_id:3,barrier:'9a46b0@return_9a0b1c',criterion_complete:criterionComplete,step_counter:step,thread,qsa:qsa.toString(),controller:controller.toString(),state_begin:sb.toString(),profile_begin:pb.toString(),total_bytes:total,
   ranges:rows.map(({bytes,...r})=>r)};
  send(meta,raw.buffer);seen++;
  if(seen===8||criterionComplete){done=true;send({kind:'complete',samples:seen,completed:criterionComplete});hook.detach();}
 }catch(e){fail(e);}
}});
send({kind:'armed',qsa:qsa.toString()});
