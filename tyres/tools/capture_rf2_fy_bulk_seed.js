/* One virgin R1 Fy step: force stages plus bounded prepared bulk cells. */
const cfg=CONFIG,base=ptr(cfg.base),qsa=ptr(cfg.qsa),controller=ptr(cfg.controller);
const target=cfg.target_step, count=cfg.state_count;
let chosenThread=null,seen=0,selected=false,phase=0,finished=false,states0=null,profile0=null,lastCase=-1;
let stepHook,forceHook,bulkHook;
function fail(e){if(finished)return;finished=true;send({kind:'failure',error:String(e)});for(const h of [stepHook,forceHook,bulkHook])try{if(h)h.detach();}catch(_){}}
function checked(p,n){if(n<=0||n>5200000||p.compare(ptr('0x10000'))<0||p.add(n).compare(ptr('0x800000000000'))>=0)throw Error('Bounded pointer');return p.readByteArray(n);}
function hex(bytes){return Array.from(new Uint8Array(bytes),x=>x.toString(16).padStart(2,'0')).join('');}
for(const [name,rva] of [['step',0x9a3cd0],['force',0xb82e0],['bulk',0xba210]]){
 if(hex(checked(base.add(rva),14))!==cfg.prologues[name])throw Error(name+' code signature mismatch');
}
function bounds(){
 const begin=qsa.add(0x150).readPointer(),end=qsa.add(0x158).readPointer();
 const profile=qsa.add(0x100).readPointer(),profileEnd=qsa.add(0x108).readPointer();
 if(begin.isNull()||end.sub(begin).compare(ptr(count*0xb0))!==0||!begin.and(ptr(7)).isNull())throw Error('State vector changed');
 if(profile.isNull()||profileEnd.sub(profile).compare(ptr(69*0x2d0))!==0)throw Error('Profile vector changed');
 if(states0!==null&&!begin.equals(states0))throw Error('State allocation moved');states0=begin;
 if(profile0!==null&&!profile.equals(profile0))throw Error('Profile allocation moved');profile0=profile;
 return [begin,profile];
}
function gate(){
 if(controller.add(0x23a4).readU8()!==1||qsa.add(0x258).readU32()!==3||qsa.readU8()!==0||qsa.add(0x40).readU8()!==1)throw Error('Fy automated mode changed');
 if(qsa.add(0x118).readU32()!==2||qsa.add(0x11c).readU32()!==210)throw Error('QSA dimensions');
 const m=qsa.add(0xa88).readDouble();
 if(!Number.isFinite(m)||m<=0||qsa.add(0xc8).readDouble()!==0||qsa.add(0xd0).readDouble()!==m*40||qsa.add(0xd8).readDouble()!==0)throw Error('Fy force selection');
 const [begin,profile]=bounds();
 for(let i=0;i<69;i++)for(let j=0;j<3;j++)if(profile.add(i*0x2d0+j*8).readDouble()!==cfg.outer_profile[i][j])throw Error('Source profile changed');
 return [begin,profile];
}
function cells(begin){
 const first=qsa.add(0x168).readPointer(),last=qsa.add(0x170).readPointer();
 if(first.isNull()||last.sub(first).compare(ptr(210*68*0xbf8))!==0||!first.and(ptr(7)).isNull())throw Error('Bulk vector changed');
 return cfg.cell_indices.map(index=>{
  if(index<0||index>=210*68)throw Error('Bulk index');
  const p=first.add(index*0xbf8);
  for(let j=0;j<8;j++){
   const node=p.add(j*8).readPointer(),offset=node.sub(begin);
   if(node.compare(begin)<0||offset.compare(ptr(count*0xb0))>=0||offset.toUInt32()%0xb0)throw Error('Bulk state pointer');
  }
  return [p,0xbf8,'bulk_'+index];
 });
}
function packet(name){
 if(qsa.add(4).readU32()!==target-1)throw Error('Target step changed');
 const [begin,profile]=gate();
 const entries=[[qsa,0x2a0,'qsa_header'],[begin,count*0xb0,'states'],[qsa.add(0xa88),8,'total_mass']];
 if(name==='entry')entries.push([profile,69*0x2d0,'profile']);
 if(name!=='final')entries.push(...cells(begin));
 const rows=[];let total=0;
 for(const [p,n,label] of entries){const bytes=checked(p,n);rows.push({address:p.toString(),offset:total,size:n,label,bytes});total+=n;}
 if(total>5400000)throw Error('Stage packet byte ceiling');
 const raw=new Uint8Array(total);for(const r of rows)raw.set(new Uint8Array(r.bytes),r.offset);
 send({kind:'stage',phase:name,qsa:qsa.toString(),controller:controller.toString(),thread:chosenThread,
       target_step:target,state_begin:begin.toString(),profile_begin:profile.toString(),total_bytes:total,
       ranges:rows.map(({bytes,...r})=>r)},raw.buffer);
}
stepHook=Interceptor.attach(base.add(0x9a3cd0),{onEnter(args){
 if(finished||!args[0].equals(qsa)||controller.add(0x23a4).readU8()!==1)return;
 try{
  const testId=qsa.add(0x258).readU32();
  if(testId>3)throw Error('Automated case skipped Fy');
  const step=qsa.add(4).readU32();
  if(testId!==lastCase){
   if(testId!==lastCase+1||step!==0xffffffff)throw Error('Automated case sequence/reset changed');
   lastCase=testId;
  }
  if(testId<3)return;
  if(args[1].toUInt32()!==0)throw Error('Fy nonaxisymmetric step mode changed');
  if(chosenThread===null){
   if(step!==0xffffffff)throw Error('Missing virgin Fy first step');
   chosenThread=this.threadId;
   const [begin]=gate();
   const raw=new Uint8Array(checked(begin,count*0xb0));
   const dv=new DataView(raw.buffer);for(let i=0;i<count;i++){
    for(let j=0;j<6;j++)if(dv.getFloat64(i*0xb0+j*8,true)!==0)throw Error('Nonvirgin Fy start force/velocity');
    for(let j=0;j<3;j++)if(dv.getFloat64(i*0xb0+0x98+j*8,true)!==0)throw Error('Nonvirgin Fy previous force');
   }
  }
  if(this.threadId!==chosenThread||step!==((seen-1)>>>0)||seen>=target)throw Error('Fy step sequence changed');
  gate();selected=seen===target-1;seen++;
 }catch(e){fail(e);}
}});
forceHook=Interceptor.attach(base.add(0xb82e0),{onEnter(args){
 this.active=false;
 if(finished||!selected||!args[0].equals(qsa))return;
 try{
  if(this.threadId!==chosenThread||!this.returnAddress.equals(base.add(0x9a3edd))||phase!==0)throw Error('Force callsite/order/thread');
  packet('entry');phase=1;this.active=true;
 }catch(e){fail(e);}
},onLeave(){
 if(!this.active||finished)return;
 try{
  if(this.threadId!==chosenThread||phase!==2)throw Error('Final force order/thread');
  packet('final');phase=3;finished=true;
  send({kind:'complete',qsa:qsa.toString(),thread:chosenThread,target_step:target});
  for(const h of [stepHook,forceHook,bulkHook])h.detach();
 }catch(e){fail(e);}
}});
bulkHook=Interceptor.attach(base.add(0xba210),{onEnter(args){
 this.active=false;
 if(finished||!selected||!args[0].equals(qsa))return;
 try{if(this.threadId!==chosenThread||phase!==1)throw Error('Bulk call order/thread');this.active=true;}catch(e){fail(e);}
},onLeave(){
 if(!this.active||finished)return;
 try{if(this.threadId!==chosenThread||phase!==1)throw Error('Bulk return order/thread');packet('post_bulk');phase=2;}catch(e){fail(e);}
}});
send({kind:'armed',qsa:qsa.toString(),target_step:target});
