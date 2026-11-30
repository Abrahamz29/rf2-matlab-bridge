/* Read-only first case-0 0b7280 force phases with only proven call boundaries. */
const cfg=CONFIG,base=ptr(cfg.base),qsa=ptr(cfg.qsa),controller=ptr(cfg.controller);
const nodes=cfg.nodes,layers=cfg.layers,sections=cfg.sections;
const stateBytes=nodes*layers*sections*0xb0;
const sectorRows=nodes*layers,selectedSectors=[0,1,sections-1];
let selected=false,inside=false,bulkInside=false,done=false,thread=null,stage=0;
let state0=null,profile0=null,pressureBits=null;
const hooks=[];
function stop(){for(const h of hooks)try{h.detach();}catch(_){}}
function fail(e){if(done)return;done=true;send({kind:'failure',error:String(e)});stop();}
function read(p,n){if(!Number.isInteger(n)||n<1||n>2400000||
 p.compare(ptr('0x10000'))<0||p.add(n).compare(ptr('0x800000000000'))>=0)
 throw Error('Bounded pointer');return p.readByteArray(n);}
function hex(b){return Array.from(new Uint8Array(b),x=>x.toString(16).padStart(2,'0')).join('');}
function low64(v){if(!(v instanceof ArrayBuffer)||v.byteLength<8)throw Error('XMM1 unavailable');
 return hex(v.slice(0,8));}
for(const [name,rva] of [['step',0x9a3cd0],['axis_force',0xb7280],['bulk',0xb9d20]])
 if(hex(read(base.add(rva),14))!==cfg.prologues[name])throw Error(name+' code signature');
function gate(counter){
 if(!qsa.equals(controller.add(0x16a8))||
    !controller.readPointer().equals(base.add(0xf9ba58))||
    controller.add(0x23a4).readU8()!==1||qsa.readU8()!==1||
    qsa.add(0x40).readU8()!==1||qsa.add(0x258).readU32()!==0||
    qsa.add(4).readU32()!==counter||qsa.add(0x118).readU32()!==layers||
    qsa.add(0x11c).readU32()!==sections||qsa.add(0xb40).readU32()!==nodes||
    qsa.add(0x48).readDouble()!==cfg.axes[0]+101325||
    qsa.add(0x60).readDouble()!==cfg.axes[1]||qsa.add(0x68).readDouble()!==cfg.axes[2])
  throw Error('Sport case-0 identity');
 for(let i=0;i<3;i++){const p=qsa.add([0xac8,0xaf0,0xb18][i]).readPointer();
  if(p.isNull()||qsa.add([0xad0,0xaf8,0xb20][i]).readPointer().sub(p).compare(ptr(16))!==0||
     p.readDouble()!==cfg.axes[i])throw Error('Sport one-point axis');}
 const state=qsa.add(0x150).readPointer(),end=qsa.add(0x158).readPointer();
 const profile=qsa.add(0x100).readPointer(),profileEnd=qsa.add(0x108).readPointer();
 if(state.isNull()||end.sub(state).compare(ptr(stateBytes))!==0||
    profile.isNull()||profileEnd.sub(profile).compare(ptr(nodes*0x2d0))!==0||
    state0!==null&&!state.equals(state0)||profile0!==null&&!profile.equals(profile0))
  throw Error('Sport state/profile allocation');
 state0=state;profile0=profile;
 const lookup=qsa.add(0xb48).readPointer();
 if(lookup.isNull()||hex(read(lookup,cfg.compact_hex.length/2))!==cfg.compact_hex)
  throw Error('Loaded compact lookup changed');
 return state;
}
function packet(name){
 const state=gate(0),raw=new Uint8Array(selectedSectors.length*sectorRows*24);
 let at=0;
 for(const sector of selectedSectors)for(let row=0;row<sectorRows;row++){
  const idx=sector*sectorRows+row;
  raw.set(new Uint8Array(read(state.add(idx*0xb0),24)),at);at+=24;
 }
 send({kind:'force_stage',phase:name,test_id:0,counter:0,thread,qsa:qsa.toString(),
  controller:controller.toString(),loaded_image_base:base.toString(),
  state_begin:state.toString(),profile_begin:profile0.toString(),
  return_rva:'0x9a3ed6',pressure_low64:pressureBits,refresh:1,
  sectors:selectedSectors,rows_per_sector:sectorRows,total_bytes:raw.byteLength},raw.buffer);
}
hooks.push(Interceptor.attach(base.add(0x9a3cd0),{
 onEnter(args){this.chosen=false;if(done||selected||!args[0].equals(qsa))return;
  if(controller.add(0x23a4).readU8()!==1||qsa.add(0x258).readU32()!==0)return;
  try{if(args[1].toUInt32()!==1||!this.returnAddress.equals(base.add(0x9a09bc)))
    throw Error('First case-0 step callsite/mode');
   gate(0xffffffff);thread=this.threadId;selected=true;this.chosen=true;
  }catch(e){fail(e);}
 },
 onLeave(){if(this.chosen&&!done&&stage!==3)fail(Error('First step returned before phase capture'));}
}));
hooks.push(Interceptor.attach(base.add(0xb7280),{
 onEnter(args){this.chosen=false;if(done||!selected||!args[0].equals(qsa))return;
  try{if(inside||stage!==0||this.threadId!==thread||
      !this.returnAddress.equals(base.add(0x9a3ed6)))
     throw Error('Axis force callsite/thread/order');
   pressureBits=low64(this.context.xmm1);
   if(pressureBits!==hex(read(qsa.add(0x48),8))||this.context.r8.toUInt32()!==1||
      args[2].toUInt32()!==1)throw Error('Axis pressure/refresh register');
   inside=true;this.chosen=true;packet('entry');stage=1;
  }catch(e){fail(e);}
 },
 onLeave(){if(!this.chosen||done)return;
  try{if(!inside||bulkInside||stage!==2||this.threadId!==thread)
    throw Error('Axis force return order');
   packet('exit');stage=3;inside=false;
   send({kind:'complete',qsa:qsa.toString(),thread,test_id:0,
    phases:['entry','after_bulk','exit']});done=true;stop();
  }catch(e){fail(e);}
 }
}));
hooks.push(Interceptor.attach(base.add(0xb9d20),{
 onEnter(args){this.chosen=false;if(done||!inside||!args[0].equals(qsa))return;
  try{if(bulkInside||stage!==1||this.threadId!==thread)
    throw Error('Bulk call order/thread');
   bulkInside=true;this.chosen=true;
  }catch(e){fail(e);}
 },
 onLeave(){if(!this.chosen||done)return;
  try{if(!inside||!bulkInside||stage!==1||this.threadId!==thread)
    throw Error('Bulk return order/thread');
   packet('after_bulk');stage=2;bulkInside=false;
  }catch(e){fail(e);}
 }
}));
send({kind:'armed',qsa:qsa.toString(),test_id:0,first_step_only:true,
 phases:['entry','after_bulk','exit']});
