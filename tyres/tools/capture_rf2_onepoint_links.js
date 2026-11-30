/* One one-point R1 Fy step-24 call: after bulk, after links. */
const cfg=CONFIG,base=ptr(cfg.base),qsa=ptr(cfg.qsa),controller=ptr(cfg.controller);
const count=69*2*210,bytesPerState=0xb0;
const target=cfg.target_step;
if(target!==24)throw Error('Exactly Fy step 24 required');
let lastCase=-1,thread=null,seen=0,selected=false,active=false,phase=0,finished=false,states0=null,profile0=null;
let stepHook,forceHook,bulkHook,pressureHook;
function fail(e){if(finished)return;finished=true;send({kind:'failure',error:String(e)});for(const h of [stepHook,forceHook,bulkHook,pressureHook])try{if(h)h.detach();}catch(_){}}
function read(p,n){if(n<=0||n>5200000||p.compare(ptr('0x10000'))<0||p.add(n).compare(ptr('0x800000000000'))>=0)throw Error('Bounded read');return p.readByteArray(n);}
function hex(b){return Array.from(new Uint8Array(b),v=>v.toString(16).padStart(2,'0')).join('');}
for(const [name,rva] of [['step',0x9a3cd0],['force',0xb82e0],['bulk',0xba210]])if(hex(read(base.add(rva),14))!==cfg.prologues[name])throw Error(name+' signature changed');
if(hex(read(base.add(0xb88c1),15))!==cfg.signatures.pre_pressure)throw Error('Pre-pressure signature changed');
function gate(){
 if(controller.add(0x23a4).readU8()!==1||qsa.add(0x258).readU32()!==3||qsa.readU8()!==0||qsa.add(0x40).readU8()!==1)throw Error('Fy automated mode changed');
 if(qsa.add(0x118).readU32()!==2||qsa.add(0x11c).readU32()!==210)throw Error('QSA dimensions changed');
 const m=qsa.add(0xa88).readDouble();if(!Number.isFinite(m)||m<=0||qsa.add(0xc8).readDouble()!==0||qsa.add(0xd0).readDouble()!==m*40||qsa.add(0xd8).readDouble()!==0)throw Error('Fy load changed');
 const s=qsa.add(0x150).readPointer(),e=qsa.add(0x158).readPointer(),p=qsa.add(0x100).readPointer(),pe=qsa.add(0x108).readPointer();
 if(s.isNull()||e.sub(s).compare(ptr(count*bytesPerState))!==0||p.isNull()||pe.sub(p).compare(ptr(69*0x2d0))!==0)throw Error('State/profile vector bounds');
 if(states0!==null&&!s.equals(states0)||profile0!==null&&!p.equals(profile0))throw Error('State/profile allocation moved');states0=s;profile0=p;
 for(let i=0;i<69;i++)for(let j=0;j<3;j++)if(p.add(i*0x2d0+j*8).readDouble()!==cfg.outer_profile[i][j])throw Error('TGM profile changed');
 return s;
}
function packet(name){
 if(qsa.add(4).readU32()!==target-1)throw Error('Selected Fy step changed');const s=gate();
 const states=new Uint8Array(read(s,count*bytesPerState));
 const controls=new Uint8Array(read(qsa.add(0x30),0x30));
 const profile=cfg.capture_profile?new Uint8Array(read(profile0,69*0x2d0)):new Uint8Array(0);
 const raw=new Uint8Array(states.length+controls.length+profile.length);
 raw.set(states);raw.set(controls,states.length);raw.set(profile,states.length+controls.length);
 send({kind:'stage',phase:name,qsa:qsa.toString(),controller:controller.toString(),thread,
   target_step:target,state_begin:s.toString(),state_bytes:states.length,
   control_begin:qsa.add(0x30).toString(),control_bytes:controls.length,total_bytes:raw.length,
   profile_begin:profile0.toString(),profile_bytes:profile.length,
   bulk_rva:'0xba210',pressure_pre_rva:'0xb88c1'},raw.buffer);
}
stepHook=Interceptor.attach(base.add(0x9a3cd0),{onEnter(args){
 if(finished||!args[0].equals(qsa)||controller.add(0x23a4).readU8()!==1)return;
 try{const test=qsa.add(0x258).readU32(),step=qsa.add(4).readU32();if(test>3)throw Error('Skipped Fy case');
  if(test!==lastCase){if(test!==lastCase+1||step!==0xffffffff)throw Error('Case order/reset');lastCase=test;}
  if(test<3)return;
  if(args[1].toUInt32()!==0)throw Error('Fy nonaxisymmetric step mode changed');
  if(thread===null){
   if(step!==0xffffffff)throw Error('Missing virgin Fy first step');
   thread=this.threadId;const s=gate(),v=new DataView(read(s,count*bytesPerState));
   for(let i=0;i<count;i++){for(let j=0;j<6;j++)if(v.getFloat64(i*bytesPerState+j*8,true)!==0)throw Error('Nonvirgin force/velocity');
    for(let j=0;j<3;j++)if(v.getFloat64(i*bytesPerState+0x98+j*8,true)!==0)throw Error('Nonvirgin previous force');}
  }
  if(this.threadId!==thread||step!==((seen-1)>>>0)||seen>=target)throw Error('Fy step sequence changed');
  gate();selected=seen===target-1;seen++;
 }catch(e){fail(e);}
}});
forceHook=Interceptor.attach(base.add(0xb82e0),{onEnter(args){this.observe=false;if(finished||!selected||!args[0].equals(qsa))return;
 try{if(active||phase!==0||this.threadId!==thread||!this.returnAddress.equals(base.add(0x9a3edd))||qsa.add(4).readU32()!==target-1)throw Error('Force caller/thread/order');active=true;this.observe=true;gate();}catch(e){fail(e);}
},onLeave(){if(!this.observe||finished)return;try{if(!active||phase!==2||this.threadId!==thread)throw Error('Bulk/link stages incomplete');
 active=false;finished=true;send({kind:'complete',qsa:qsa.toString(),controller:controller.toString(),thread,target_step:target});
 for(const h of [stepHook,forceHook,bulkHook,pressureHook])h.detach();}catch(e){fail(e);}}});
bulkHook=Interceptor.attach(base.add(0xba210),{onEnter(args){this.observe=false;if(finished||!active||!args[0].equals(qsa))return;
 try{if(this.threadId!==thread||phase!==0)throw Error('Bulk entry order/thread');this.observe=true;}catch(e){fail(e);}
},onLeave(){if(!this.observe||finished)return;try{if(this.threadId!==thread||phase!==0)throw Error('Bulk leave order/thread');packet('post_bulk');phase=1;}catch(e){fail(e);}}});
pressureHook=Interceptor.attach(base.add(0xb88c1),{onEnter(){if(finished||!active)return;try{if(this.threadId!==thread||phase!==1)throw Error('Pre-pressure order/thread');packet('pre_pressure');phase=2;}catch(e){fail(e);}}});
send({kind:'armed',qsa:qsa.toString(),controller:controller.toString(),target_step:target});
