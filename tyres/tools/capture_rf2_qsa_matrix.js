/* One completed structural case 4, at the return of native 99f260. */
const cfg=CONFIG,base=ptr(cfg.base),qsa=ptr(cfg.qsa),controller=ptr(cfg.controller);
let done=false,chosenThread=null,chosenTest=null;
const globals=[['previous_mean',0x4d1bfb0,8],['previous_previous_mean',0x4d1bfb8,8],
 ['reference_mean',0x4d1bfc0,8],['counter',0x4d1bfc8,4],['stagnant_samples',0x4d1bfd0,4]];
function fail(e){if(done)return;done=true;send({kind:'failure',error:String(e)});hook.detach();}
function checked(p,n){if(n<=0||n>5300000||p.compare(ptr('0x10000'))<0||p.add(n).compare(ptr('0x800000000000'))>=0)throw Error('Bounded pointer');return p.readByteArray(n);}
function profileGate(p){for(let i=0;i<cfg.nodes;i++)for(let j=0;j<3;j++)if(p.add(i*0x2d0+j*8).readDouble()!==cfg.outer_profile[i][j])throw Error('Source profile changed');}
function axisGate(){
 if(!cfg.expected_axes&&!cfg.expected_axis_vectors)return;
 const offsets=[0xac8,0xaf0,0xb18];
 const vectors=cfg.expected_axis_vectors||cfg.expected_axes.map(v=>[v]);
 if(!Array.isArray(vectors)||vectors.length!==3)throw Error('Expected QSA axes config');
 for(let i=0;i<3;i++){
  const b=qsa.add(offsets[i]).readPointer(),e=qsa.add(offsets[i]+8).readPointer();
  const values=vectors[i];
  if(!Array.isArray(values)||values.length<1||values.length>64||b.isNull()||e.sub(b).compare(ptr(values.length*16))!==0)throw Error('Diagnostic QSA axis count');
  checked(b,values.length*16);
  for(let j=0;j<values.length;j++)if(b.add(j*16).readDouble()!==values[j])throw Error('Diagnostic QSA axis value');
 }
}
const signature=Array.from(new Uint8Array(checked(base.add(0x99f260),15)),x=>x.toString(16).padStart(2,'0')).join('');
if(signature!=='488bc44c8940188950104889480855')throw Error('Automated caller prologue differs');
if(!qsa.equals(controller.add(0x16a8))||!controller.readPointer().equals(base.add(0xf9ba58)))throw Error('Stale tTool controller/QSA');
axisGate();
const hook=Interceptor.attach(base.add(0x99f260),{onEnter(args){
 this.selected=false;
 if(done||!args[0].equals(qsa))return;
 const id=args[1].toUInt32();
 if(id%5!==4||id>=cfg.structural_test_limit)return;
 if(cfg.target_test_id!==undefined&&id!==cfg.target_test_id)return;
 this.selected=true;this.testId=id;this.thread=this.threadId;
},onLeave(ret){
 if(done||!this.selected||ret.toUInt32()!==1)return;
 try{
  if(chosenThread!==null)throw Error('Duplicate matrix completion');chosenThread=this.thread;chosenTest=this.testId;
  if(qsa.add(0x258).readU32()!==chosenTest||qsa.add(0x118).readU32()!==cfg.layers||qsa.add(0x11c).readU32()!==cfg.sections||qsa.add(0xb40).readU32()!==cfg.nodes)throw Error('QSA case/dimensions');
  if(qsa.add(0x40).readU8()!==1||qsa.readU8()!==0||controller.add(0x23a4).readU8()!==1)throw Error('Automated full-state/fixed-pressure gate');
  axisGate();
  const sb=qsa.add(0x150).readPointer(),se=qsa.add(0x158).readPointer(),pb=qsa.add(0x100).readPointer(),pe=qsa.add(0x108).readPointer();
  const stateBytes=cfg.nodes*cfg.layers*cfg.sections*0xb0,profileBytes=cfg.nodes*0x2d0;
  if(se.sub(sb).compare(ptr(stateBytes))!==0||pe.sub(pb).compare(ptr(profileBytes))!==0)throw Error('State/profile vector bound');
  profileGate(pb);
  const axisOffsets=[0xac8,0xaf0,0xb18];
  const axisCounts=axisOffsets.map(off=>{const b=qsa.add(off).readPointer(),e=qsa.add(off+8).readPointer(),span=e.sub(b).toInt32();
   if(b.isNull()||span<=0||span%16!==0||span/16>64)throw Error('QSA axis vector bound');return span/16;});
  if(axisCounts[0]*axisCounts[1]*axisCounts[2]*5!==cfg.structural_test_limit||chosenTest>=cfg.structural_test_limit)throw Error('QSA grid/test count');
  const stride=(cfg.nodes*4+24)*8,grid=Math.floor(chosenTest/5),lookupBase=qsa.add(0xb48).readPointer();
  if(lookupBase.isNull())throw Error('Missing lookup buffer');
  const record=lookupBase.add(grid*stride);
  const entries=[[qsa,0x3d8,'qsa_matrix_header'],[qsa.add(0xa88),8,'total_mass'],[sb,stateBytes,'states'],[pb,profileBytes,'profile'],[record,stride,'lookup_record']];
  for(const [name,rva,size] of globals)entries.push([base.add(rva),size,name]);
  let total=0;const rows=[];
  for(const [p,n,label] of entries){const bytes=checked(p,n);rows.push({address:p.toString(),offset:total,size:n,label,bytes});total+=n;}
  if(total>5300000)throw Error('Packet byte ceiling');
  const raw=new Uint8Array(total);for(const r of rows)raw.set(new Uint8Array(r.bytes),r.offset);
  const meta={kind:'matrix',test_id:chosenTest,grid_index:grid,axis_counts:axisCounts,thread:chosenThread,qsa:qsa.toString(),controller:controller.toString(),lookup_base:lookupBase.toString(),record:record.toString(),total_bytes:total,
   ranges:rows.map(({bytes,...r})=>r)};
  done=true;send(meta,raw.buffer);hook.detach();
 }catch(e){fail(e);}
}});
send({kind:'armed',qsa:qsa.toString()});
