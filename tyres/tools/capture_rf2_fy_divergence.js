/* Eight snapshots at Fy step-entry ordinals 0,1,4,5,8,16,24,32 in one test. */
const cfg=CONFIG,base=ptr(cfg.base),qsa=ptr(cfg.qsa),controller=ptr(cfg.controller);
const phases=['start','after1','after4','after5','after8','after16','after24','after32'],ordinals=[0,1,4,5,8,16,24,32];
let chosenThread=null,seen=0,finished=false,initialStates=null,initialProfiles=null;
const globals=[['previous_mean',0x4d1bfb0,8],['previous_previous_mean',0x4d1bfb8,8],
 ['reference_mean',0x4d1bfc0,8],['counter',0x4d1bfc8,4],['stagnant_samples',0x4d1bfd0,4]];
function fail(e){if(finished)return;finished=true;send({kind:'failure',error:String(e)});hook.detach();}
function checked(p,n){if(n<=0||n>5200000||p.compare(ptr('0x10000'))<0||p.add(n).compare(ptr('0x800000000000'))>=0)throw Error('Bounded pointer');return p.readByteArray(n);}
function validateProfile(begin){
 for(let i=0;i<69;i++)for(let j=0;j<3;j++)if(begin.add(i*0x2d0+j*8).readDouble()!==cfg.outer_profile[i][j])throw Error('R1 profile mismatch');
}
function packet(phase,ordinal,stateBegin,profileBegin){
 const entries=[[qsa,0x2a0,'qsa_header'],[qsa.add(0xa88),8,'total_mass'],[qsa.add(0xaa8),8,'ring_mass'],
  [stateBegin,cfg.state_count*0xb0,'states'],[controller.add(0x169c),4,'display_counter']];
 for(const [name,rva,size] of globals)entries.push([base.add(rva),size,name]);
 if(phase==='start')entries.push([profileBegin,69*0x2d0,'profile']);
 let total=0;const rows=[];
 for(const [p,n,label] of entries){const bytes=checked(p,n);rows.push({address:p.toString(),offset:total,size:n,label,bytes});total+=n;}
 if(total>5300000)throw Error('Packet byte ceiling');
 const raw=new Uint8Array(total);for(const r of rows)raw.set(new Uint8Array(r.bytes),r.offset);
 return {metadata:{kind:'snapshot',phase,ordinal,thread:chosenThread,qsa:qsa.toString(),controller:controller.toString(),
  state_begin:stateBegin.toString(),profile_begin:profileBegin.toString(),total_bytes:total,
  ranges:rows.map(({bytes,...r})=>r)},raw:raw.buffer};
}
const code=new Uint8Array(checked(base.add(0x9a3cd0),14));
if(Array.from(code,x=>x.toString(16).padStart(2,'0')).join('')!=='488bc45556574154415541564157')throw Error('Step entry code signature mismatch');
const hook=Interceptor.attach(base.add(0x9a3cd0),{onEnter(args){
 if(finished||!args[0].equals(qsa)||args[1].toUInt32()!==0)return;
 try{
  if(qsa.add(0x258).readU32()!==3)return;
  if(controller.add(0x23a4).readU8()!==1)throw Error('Automated run not enabled');
  if(qsa.readU8()!==0||qsa.add(0x40).readU8()!==1)throw Error('Fy/full/fixed-pressure gate');
  if(qsa.add(0x118).readU32()!==2||qsa.add(0x11c).readU32()!==cfg.sections)throw Error('QSA dimensions');
  const step=qsa.add(4).readU32();
  if(chosenThread===null){if(step!==0xffffffff)return;chosenThread=this.threadId;}
  if(this.threadId!==chosenThread)throw Error('Fy thread changed');
  if(seen>32)throw Error('Exceeded bounded step count');
  if(step!==((seen-1)>>>0))throw Error('Native step counter skipped/repeated');
  const stateBegin=qsa.add(0x150).readPointer(),stateEnd=qsa.add(0x158).readPointer();
  if(stateBegin.isNull()||stateEnd.sub(stateBegin).compare(ptr(cfg.state_count*0xb0))!==0||!stateBegin.and(ptr(7)).isNull())throw Error('State vector changed');
  if(initialStates!==null&&!stateBegin.equals(initialStates))throw Error('State storage moved');initialStates=stateBegin;
  const profileBegin=qsa.add(0x100).readPointer(),profileEnd=qsa.add(0x108).readPointer();
  if(profileBegin.isNull()||profileEnd.sub(profileBegin).compare(ptr(69*0x2d0))!==0)throw Error('Profile vector changed');
  if(initialProfiles!==null&&!profileBegin.equals(initialProfiles))throw Error('Profile storage moved');initialProfiles=profileBegin;
  validateProfile(profileBegin);
  const mass=qsa.add(0xa88).readDouble(),fy=qsa.add(0xd0).readDouble();
  if(!Number.isFinite(mass)||mass<=0||fy!==mass*40||qsa.add(0xc8).readDouble()!==0||qsa.add(0xd8).readDouble()!==0)throw Error('Fy load amplitude');
  if(ordinals.includes(seen)){
   const phase=phases[ordinals.indexOf(seen)];const p=packet(phase,seen,stateBegin,profileBegin);send(p.metadata,p.raw);
  }
  seen++;
  if(seen===33){finished=true;send({kind:'complete',qsa:qsa.toString(),thread:chosenThread,steps_observed:32});hook.detach();}
 }catch(e){fail(e);}
}});
send({kind:'armed',qsa:qsa.toString()});
