/* Bounded, read-only R1 constructor -> first active runtime sector recorder.
 * CONFIG is inserted only after the Python executable/TGM/idle preflight. */
const cfg=CONFIG,base=ptr(cfg.base),runtime=ptr(cfg.runtime),hooks=[];
const POOL_BYTES=504*0x108,SIDE_BYTES=72*0x60,GRID_BYTES=648*8,MATERIAL_BYTES=9*0x1cf8;
const MAX_STEPS=32,MAX_PACKETS=512,MAX_BYTES=250000;
let closed=false,owner=null,ctor=false,ctorDone=false,ctorCalls=0,rt=false,step=0;
let firstActiveStep=null,targetStep=null,rtSectors=0,stepSectors=0;
let collision=0,contacts=0,gas=0,serial=0,stack=null;
function stop(){for(const h of hooks)h.detach();}
function fail(e){if(closed)return;closed=true;send({kind:'failure',error:String(e),step,serial});stop();}
function canonical(p,n){if(p.compare(ptr('0x10000'))<0||p.add(n).compare(ptr('0x800000000000'))>=0)
 throw Error('Noncanonical bounded pointer');}
function bytes(p,n){canonical(p,n);return new Uint8Array(p.readByteArray(n));}
function u64(raw,at){const d=new DataView(raw.buffer,raw.byteOffset,raw.byteLength);
 const lo=d.getUint32(at,true),hi=d.getUint32(at+4,true);
 return ptr('0x'+hi.toString(16).padStart(8,'0')+lo.toString(16).padStart(8,'0'));}
function u32(raw,at){return new DataView(raw.buffer,raw.byteOffset,raw.byteLength).getUint32(at,true);}
function activeCount(){return runtime.add(0xd68).readU32();}
function volumeAxis(head,off,expected){
 const begin=u64(head,off),end=u64(head,off+8),cap=u64(head,off+16);
 if(begin.compare(end)>=0||end.compare(cap)>0||end.sub(begin).toUInt32()!==expected*16)
  throw Error('R1 volume axis bounds '+off.toString(16));
 return [begin,bytes(begin,expected*16)];
}
function capture(phase,edge,extra={}){
 if(serial>=MAX_PACKETS)throw Error('Packet budget exceeded');
 const head=bytes(runtime,0x1408),count=u32(head,0x700);
 if(count!==504)throw Error('Pool count is not 504');
 const pool=u64(head,0x708),left=u64(head,0xd80),right=u64(head,0xd88),grid=u64(head,0xd98),materials=u64(head,0x1248);
 const pointerGrid=bytes(grid,GRID_BYTES);
 for(let c=0;c<72;c++)for(let m=0;m<9;m++){
  const expected=m===0?left.add(c*0x60):m===8?right.add(c*0x60):pool.add((c*7+m-1)*0x108);
  if(!u64(pointerGrid,(c*9+m)*8).equals(expected))throw Error('Thermal grid allocation mismatch');
 }
 const active=u32(head,0xd68),activePtr=u64(head,0xd70);
 if(active>504)throw Error('Active contact count exceeds pool');
 const activeRaw=active?bytes(activePtr,active*8):new Uint8Array(0);
 for(let i=0;i<active;i++){const p=u64(activeRaw,i*8);
  if(p.compare(pool)<0||p.compare(pool.add(POOL_BYTES))>=0||p.sub(pool).toUInt32()%0x108!==0)
   throw Error('Active contact outside pool');}
 const axisBegin=u64(head,0x1270),axisEnd=u64(head,0x1278),axisCap=u64(head,0x1280);
 const valueBegin=u64(head,0x1298),valueEnd=u64(head,0x12a0),valueCap=u64(head,0x12a8);
 const axisLen=axisEnd.sub(axisBegin).toUInt32(),valueLen=valueEnd.sub(valueBegin).toUInt32();
 if(axisBegin.compare(axisEnd)>=0||axisEnd.compare(axisCap)>0||valueBegin.compare(valueEnd)>=0||
    valueEnd.compare(valueCap)>0||axisLen%16||valueLen%8||axisLen/16!==valueLen/8||axisLen/16>64)
  throw Error('Gas Cp vector bounds');
 if(u32(head,0x11a8)!==7)throw Error('R1 prepared lookup node count');
 const pAxis=volumeAxis(head,0x1130,5),tAxis=volumeAxis(head,0x1158,3),rAxis=volumeAxis(head,0x1180,4);
 const table=u64(head,0x11b0),tableRaw=bytes(table,60*208);
 const entries=[['runtime',runtime,head],['pool',pool,bytes(pool,POOL_BYTES)],
  ['left',left,bytes(left,SIDE_BYTES)],['right',right,bytes(right,SIDE_BYTES)],
  ['grid',grid,pointerGrid],['materials',materials,bytes(materials,MATERIAL_BYTES)],
  ['active',activePtr,activeRaw],['cp_axis',axisBegin,bytes(axisBegin,axisLen)],
  ['cp_values',valueBegin,bytes(valueBegin,valueLen)],
  ['volume_pressure_axis',pAxis[0],pAxis[1]],['volume_temperature_axis',tAxis[0],tAxis[1]],
  ['volume_rotation_axis',rAxis[0],rAxis[1]],['volume_table',table,tableRaw]];
 let total=0;const ranges=[];
 for(const [label,p,data] of entries){ranges.push({label,address:p.toString(),offset:total,size:data.length});total+=data.length;}
 if(total>MAX_BYTES)throw Error('Packet byte ceiling');
 const raw=new Uint8Array(total);for(let i=0;i<entries.length;i++)raw.set(entries[i][2],ranges[i].offset);
 send({kind:'packet',phase,edge,step,sequence:serial++,runtime:runtime.toString(),thread:owner,
  constructor_calls:ctorCalls,runtime_sectors:rtSectors,step_sectors:stepSectors,
  first_active_step:firstActiveStep,target_step:targetStep,active_contacts:active,
  pointer_grid:grid.toString(),...extra,total_bytes:total,ranges},raw.buffer);
}
function low64(x){if(!(x instanceof ArrayBuffer)||x.byteLength<8)return null;
 return Array.from(new Uint8Array(x.slice(0,8)),b=>b.toString(16).padStart(2,'0')).join('');}
function argsMeta(args,context,returnAddress){return {return_rva:'0x'+returnAddress.sub(base).toString(16),
 args:[0,1,2,3,4,5].map(i=>args[i].toString()),
 xmm0:low64(context.xmm0),xmm1:low64(context.xmm1),
 xmm2:low64(context.xmm2),xmm3:low64(context.xmm3)};}
hooks.push(Interceptor.attach(base.add(0x9ae430),{
 onEnter(args){this.chosen=false;if(closed||ctorDone||!args[0].equals(runtime))return;
  try{if(ctor)throw Error('Nested selected constructor');owner=this.threadId;ctor=true;this.chosen=true;
   const filename=args[4].readUtf8String();
   if(!filename||filename.length>260||filename.toLowerCase()!==cfg.target_filename.toLowerCase())
    throw Error('Selected constructor filename mismatch: '+filename);
   send({kind:'start',runtime:runtime.toString(),thread:owner,filename,
    constructor:argsMeta(args,this.context,this.returnAddress)});
  }catch(e){fail(e);}},
 onLeave(){if(!this.chosen||closed)return;try{if(ctorCalls!==8||stack!==null)
   throw Error('Constructor did not complete eight sector calls');
   capture('constructor','leave');ctor=false;ctorDone=true;
  }catch(e){fail(e);}}
}));
hooks.push(Interceptor.attach(base.add(0x9ac770),{
 onEnter(args){this.chosen=false;if(closed||!ctorDone||!args[0].equals(runtime))return;
  try{if(rt||this.threadId!==owner||++step>MAX_STEPS)throw Error('Runtime identity/step budget');
   rt=true;this.chosen=true;collision=0;contacts=0;gas=0;stepSectors=0;
   capture('runtime','enter',argsMeta(args,this.context,this.returnAddress));
  }catch(e){fail(e);}},
 onLeave(){if(!this.chosen||closed)return;try{if(stack!==null||contacts!==1||gas!==1)
   throw Error('Runtime phase incomplete');
   capture('runtime','leave');rt=false;
   if(targetStep===step){closed=true;send({kind:'complete',runtime:runtime.toString(),thread:owner,
    packets:serial,constructor_sectors:ctorCalls,runtime_steps:step,
    runtime_sectors:rtSectors,first_active_step:firstActiveStep,target_step:targetStep,
    target_step_sectors:stepSectors});stop();}
  }catch(e){fail(e);}}
}));
for(const [phase,rva] of [['sector',0x98d510],['collision',0x98f150],
                           ['contacts',0x989870],['gas',0x9894d0]]){
 hooks.push(Interceptor.attach(base.add(rva),{
  onEnter(args){this.chosen=false;if(closed||this.threadId!==owner||!args[0].equals(runtime))return;
   const mode=ctor?'constructor':rt?'runtime':null;if(!mode)return;
   try{if(stack!==null)throw Error('Nested tracked phase');
    if(mode==='constructor'){
     if(phase!=='sector'||ctorCalls>=8||!this.returnAddress.equals(base.add(0x9b26e8)))
      throw Error('Constructor sector callsite/count');
     if(!args[1].equals(runtime.add(0x400+ctorCalls*0x60)))
      throw Error('Constructor sector pointer/order');
    }else if(phase==='collision'){
     if(collision||stepSectors||contacts||gas)throw Error('Collision order');collision++;
    }else if(phase==='sector'){
     if(contacts||gas||stepSectors>=32)throw Error('Runtime sector order/budget');
     stepSectors++;rtSectors++;
     const p=args[1];
     if(p.compare(runtime.add(0x400))<0||p.compare(runtime.add(0x700))>=0)
      throw Error('Runtime sector pointer');
     if(p.sub(runtime.add(0x400)).toUInt32()%0x60)throw Error('Runtime sector alignment');
     if(activeCount()>0&&targetStep===null){if(firstActiveStep===null)
       throw Error('Active sector before contact-active step');targetStep=step;}
    }else if(phase==='contacts'){
     if(contacts||gas)throw Error('Contacts order');contacts++;
    }else{if(!contacts||gas)throw Error('Gas order');gas++;}
    stack=mode+':'+phase;this.chosen=true;
    capture(mode+'_'+phase,'enter',argsMeta(args,this.context,this.returnAddress));
   }catch(e){fail(e);}},
  onLeave(){if(!this.chosen||closed)return;try{if(stack!==(ctor?'constructor':'runtime')+':'+phase)
    throw Error('Phase stack mismatch');
    capture((ctor?'constructor':'runtime')+'_'+phase,'leave');
    if(rt&&phase==='contacts'&&activeCount()>0&&firstActiveStep===null)
     firstActiveStep=step;
    stack=null;if(ctor)ctorCalls++;
   }catch(e){fail(e);}}
 }));
}
send({kind:'armed',runtime:runtime.toString(),target_filename:cfg.target_filename,
 max_steps:MAX_STEPS,max_packets:MAX_PACKETS});
