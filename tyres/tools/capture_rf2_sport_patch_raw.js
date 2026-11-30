/* One virgin Sport225 PatchV1 case: pre-solve and raw post-solve test 5..14. */
const cfg=CONFIG,base=ptr(cfg.base),qsa=ptr(cfg.qsa),controller=ptr(cfg.controller);
const n=cfg.nodes,sections=cfg.sections,sampleBytes=n*13*0x20,outerBytes=n*0xb0;
let active=null,completed=0,done=false;
function checked(p,size){if(size<=0||size>5300000||p.compare(ptr('0x10000'))<0||
 p.add(size).compare(ptr('0x800000000000'))>=0)throw Error('Bounded pointer');
 return p.readByteArray(size);}
function hex(p,size){return Array.from(new Uint8Array(checked(p,size)),x=>x.toString(16).padStart(2,'0')).join('');}
function detachHooks(){for(const h of hooks){try{h.detach();}catch(_){}}}
function fail(e){if(done)return;done=true;send({kind:'failure',error:String(e)});detachHooks();}
function gates(requireRunning=false){
 if(!qsa.equals(controller.add(0x16a8))||!controller.readPointer().equals(base.add(0xf9ba58)))
  throw Error('Stale tTool controller/QSA');
 if(qsa.add(0x118).readU32()!==2||qsa.add(0x11c).readU32()!==sections||
    qsa.add(0xb40).readU32()!==n||qsa.readU8()!==0||
    controller.add(0x23a4).readU8()!==(requireRunning?1:0))
  throw Error('Sport one-point geometry/state');
 for(let i=0;i<3;i++){
  const o=[0xac8,0xaf0,0xb18][i],b=qsa.add(o).readPointer(),e=qsa.add(o+8).readPointer();
  if(b.isNull()||e.sub(b).compare(ptr(16))!==0||b.readDouble()!==cfg.axes[i])
   throw Error('Sport one-point axis');
 }
 if(!requireRunning){
  // The automated structural tests write into this lookup before contact
  // test 5. Its source identity is therefore an attach-time invariant only.
  const legacy=qsa.add(0xb48).readPointer();
  if(legacy.isNull()||hex(legacy,cfg.compact_hex.length/2)!==cfg.compact_hex)
   throw Error('Source compact lookup');
 }
}
function snapshot(stage,test){
 gates(true);
 if(stage==='post'&&qsa.add(0x258).readU32()!==test)
  throw Error('Native completed test ID');
 const rec=qsa.add(0x3d8).readPointer(),end=qsa.add(0x3e0).readPointer();
 if(rec.isNull()||end.sub(rec).compare(ptr(10*0xb8))<0)throw Error('Record vector bound');
 const header=rec.add((test-5)*0xb8),samples=header.add(0xa0).readPointer();
 const sampleEnd=header.add(0xa8).readPointer();
 if(samples.isNull()||sampleEnd.sub(samples).compare(ptr(sampleBytes))!==0)
  throw Error('Sample vector bound');
 if(stage==='post'&&header.add(0x80).readU8()!==1)throw Error('Raw record incomplete');
 const state=qsa.add(0x150).readPointer(),stateEnd=qsa.add(0x158).readPointer();
 if(state.isNull()||stateEnd.sub(state).compare(ptr(sections*2*n*0xb0))!==0)
  throw Error('Full state bound');
 const entries=[[qsa.add(0x30),0xc0,'qsa_controls'],
                [qsa.add(0x3d8),0x28,'qsa_contact_controls'],
                [header,0xb8,'record_header'],[samples,sampleBytes,'record_samples']];
 for(let j=0;j<13;j++){
  const section=(sections-6+j)%sections;
  entries.push([state.add((section*2+1)*outerBytes),outerBytes,'outer_section_'+j]);
 }
 let total=0;const rows=[];
 for(const [p,size,label] of entries){
  const bytes=checked(p,size);rows.push({address:p.toString(),offset:total,size,label,bytes});
  total+=size;
 }
 if(total>300000)throw Error('Packet ceiling');
 const raw=new Uint8Array(total);
 for(const row of rows)raw.set(new Uint8Array(row.bytes),row.offset);
 return {raw:raw.buffer,ranges:rows.map(({bytes,...row})=>row),total};
}
if(hex(base.add(0x99f260),15)!=='488bc44c8940188950104889480855'||
   hex(base.add(0x9a05dc),8)!=='41807f4000756841'||
   hex(base.add(0x9a1dbb),8)!=='8bb5300900004183')
 throw Error('Analyzed call/phase signatures differ');
gates();
const hooks=[];
hooks.push(Interceptor.attach(base.add(0x99f260),{
 onEnter(args){
  this.selected=!done&&args[0].equals(qsa)&&args[1].toUInt32()>=5&&args[1].toUInt32()<=14;
  if(!this.selected)return;
  try{
   if(args[1].toUInt32()!==5+completed)throw Error('Unexpected contact-test order');
   if(active){
    if(active.test!==args[1].toUInt32()||active.thread!==this.threadId)
     throw Error('Contact test changed thread/identity');
   }else active={test:args[1].toUInt32(),thread:this.threadId,pre:null,sent:false};
  }catch(e){fail(e);}
 },
 onLeave(ret){
  if(!this.selected||done)return;
  try{
   if(!active||active.thread!==this.threadId)throw Error('Contact test identity');
   // 99f260 returns bool in AL; MOV/XOR AL leave upper RAX bits unspecified.
   const result=ret.toUInt32()&0xff;
   if(result===0&&!active.sent)return;
   if(!active.sent||result!==1)
    throw Error('Contact test failed or raw phase missed');
   completed++;active=null;
   if(completed===10){
    done=true;send({kind:'complete',tests:completed,qsa:qsa.toString()});
    detachHooks();
   }
  }catch(e){fail(e);}
 }
}));
hooks.push(Interceptor.attach(base.add(0x9a05dc),{onEnter(){
 if(done||!active||active.thread!==this.threadId)return;
 try{
  if(active.pre)throw Error('Duplicate prepared contact phase');
  active.pre=snapshot('pre',active.test);
 }catch(e){fail(e);}
}}));
hooks.push(Interceptor.attach(base.add(0x9a1dbb),{onEnter(){
 if(done||!active||active.thread!==this.threadId)return;
 try{
  if(!active.pre||active.sent)throw Error('Missing/duplicate raw contact phase');
  const post=snapshot('post',active.test),pre=active.pre;
  const raw=new Uint8Array(pre.total+post.total);
  raw.set(new Uint8Array(pre.raw),0);raw.set(new Uint8Array(post.raw),pre.total);
  const ranges=[...pre.ranges.map(row=>({...row,label:'pre_'+row.label})),
    ...post.ranges.map(row=>({...row,label:'post_'+row.label,offset:row.offset+pre.total}))];
  active.sent=true;send({kind:'test',test_id:active.test,case_index:0,thread:active.thread,
   qsa:qsa.toString(),controller:controller.toString(),nodes:n,sections,
   total_bytes:raw.length,ranges},raw.buffer);
 }catch(e){fail(e);}
}}));
send({kind:'armed',qsa:qsa.toString()});
