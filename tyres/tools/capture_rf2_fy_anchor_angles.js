/* One virgin R1 Fy force call: bounded x64 XMM0 sine/cosine trace. */
const cfg=CONFIG,base=ptr(cfg.base),qsa=ptr(cfg.qsa),controller=ptr(cfg.controller);
const expectedCount=cfg.state_count, calls=cfg.calls;
let lastCase=-1,chosenThread=null,selected=false,active=false,finished=false,forceCalls=0,events=[];
let stepHook,forceHook,sinHook,cosHook;
function fail(error){if(finished)return;finished=true;active=false;send({kind:'failure',error:String(error)});for(const h of [stepHook,forceHook,sinHook,cosHook])try{if(h)h.detach();}catch(_){}}
function bytes(p,n){if(n<=0||n>5101000||p.compare(ptr('0x10000'))<0||p.add(n).compare(ptr('0x800000000000'))>=0)throw Error('Bounded read');return p.readByteArray(n);}
function hex(array){return Array.from(new Uint8Array(array),v=>v.toString(16).padStart(2,'0')).join('');}
function xmm0(context){const v=context.xmm0;if(!(v instanceof ArrayBuffer)||v.byteLength<8)throw Error('XMM0 unavailable');return hex(v.slice(0,8));}
for(const [name,rva] of [['step',0x9a3cd0],['force',0xb82e0]]){
 if(hex(bytes(base.add(rva),14))!==cfg.prologues[name])throw Error(name+' code prologue changed');
}
for(const call of calls)if(hex(bytes(base.add(call.rva),5))!==call.bytes)throw Error('Trig callsite bytes changed: '+call.site+'/'+call.kind);
const retSites={sin:calls.filter(x=>x.kind==='sin').map(x=>({...x,ret:base.add(x.rva+5)})),
                cos:calls.filter(x=>x.kind==='cos').map(x=>({...x,ret:base.add(x.rva+5)}))};
function gate(){
 if(controller.add(0x23a4).readU8()!==1||qsa.add(0x258).readU32()!==3||qsa.readU8()!==0||qsa.add(0x40).readU8()!==1)throw Error('Fy automatic mode changed');
 if(qsa.add(0x118).readU32()!==2||qsa.add(0x11c).readU32()!==210)throw Error('QSA dimensions changed');
 const mass=qsa.add(0xa88).readDouble();
 if(!Number.isFinite(mass)||mass<=0||qsa.add(0xc8).readDouble()!==0||qsa.add(0xd0).readDouble()!==mass*40||qsa.add(0xd8).readDouble()!==0)throw Error('Fy load changed');
 const begin=qsa.add(0x150).readPointer(),end=qsa.add(0x158).readPointer();
 const profile=qsa.add(0x100).readPointer(),profileEnd=qsa.add(0x108).readPointer();
 if(begin.isNull()||end.sub(begin).compare(ptr(expectedCount*0xb0))!==0||profile.isNull()||profileEnd.sub(profile).compare(ptr(69*0x2d0))!==0)throw Error('State/profile bounds');
 for(let i=0;i<69;i++)for(let j=0;j<3;j++)if(profile.add(i*0x2d0+j*8).readDouble()!==cfg.outer_profile[i][j])throw Error('Profile changed');
 return begin;
}
stepHook=Interceptor.attach(base.add(0x9a3cd0),{onEnter(args){
 if(finished||!args[0].equals(qsa)||controller.add(0x23a4).readU8()!==1)return;
 try{
  const testId=qsa.add(0x258).readU32(),step=qsa.add(4).readU32();
  if(testId>3)throw Error('Automated run skipped Fy');
  if(testId!==lastCase){if(testId!==lastCase+1||step!==0xffffffff)throw Error('Case sequence/reset');lastCase=testId;}
  if(testId<3)return;
  if(args[1].toUInt32()!==0||step!==0xffffffff||selected||chosenThread!==null)throw Error('Not first nonaxisymmetric Fy step');
  chosenThread=this.threadId;const begin=gate();
  const raw=new DataView(bytes(begin,expectedCount*0xb0));
  for(let i=0;i<expectedCount;i++){
   for(let j=0;j<6;j++)if(raw.getFloat64(i*0xb0+j*8,true)!==0)throw Error('Nonvirgin force/velocity');
   for(let j=0;j<3;j++)if(raw.getFloat64(i*0xb0+0x98+j*8,true)!==0)throw Error('Nonvirgin previous force');
  }
  selected=true;
 }catch(e){fail(e);}
}});
forceHook=Interceptor.attach(base.add(0xb82e0),{onEnter(args){
 this.observe=false;
 if(finished||!selected||!args[0].equals(qsa))return;
 try{
  if(forceCalls!==0||this.threadId!==chosenThread||!this.returnAddress.equals(base.add(0x9a3edd))||qsa.add(4).readU32()!==0)throw Error('First Fy force caller/order');
  gate();forceCalls=1;active=true;this.observe=true;
 }catch(e){fail(e);}
},onLeave(){
 if(!this.observe||finished)return;
 try{
  active=false;
  if(this.threadId!==chosenThread||events.length===0||events.length>6*210)throw Error('Angle event bound/thread');
  finished=true;send({kind:'angle_trace',qsa:qsa.toString(),controller:controller.toString(),
   target_step:1,force_callsite_rva:'0x9a3edd',thread:chosenThread,events});
  for(const h of [stepHook,forceHook,sinHook,cosHook])h.detach();
 }catch(e){fail(e);}
}});
function attachTrig(kind,rva){return Interceptor.attach(base.add(rva),{onEnter(){
 this.observe=false;
 if(!active||this.threadId!==chosenThread)return;
 try{
  const site=retSites[kind].find(x=>this.returnAddress.equals(x.ret));
  if(!site)return;
  if(events.length>=6*210)throw Error('Angle event ceiling');
  this.site=site;this.input=xmm0(this.context);this.observe=true;
 }catch(e){fail(e);}
},onLeave(){
 if(!this.observe||finished)return;
 try{if(!active||this.threadId!==chosenThread)throw Error('Trig thread/phase');
  events.push({site:this.site.site,kind,return_rva:'0x'+(this.site.rva+5).toString(16),
               input_le64:this.input,output_le64:xmm0(this.context)});
 }catch(e){fail(e);}
}});}
sinHook=attachTrig('sin',0x55eed0);cosHook=attachTrig('cos',0x55e720);
send({kind:'armed',qsa:qsa.toString(),target_step:1});
