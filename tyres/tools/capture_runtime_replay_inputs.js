/* Appended only for explicit replay-input capture. Native proven pointers only. */
let replayBody=null,replayDt=false;
function barrier(phase,edge,thread,args=null,context=null){
 persistentBarrier(phase,edge,thread);
 if(!(['gas','coupling','frame'].includes(phase)))return;
 if(phase==='frame'&&edge!=='enter')return;
 const rows=[];let size=0;
 function add(p,n,label){if(n<=0||n>1000000||size+n>1000000||p.compare(ptr('0x10000'))<0||p.compare(ptr('0x800000000000'))>=0)throw Error('Replay pointer/size bound');
  const bytes=p.readByteArray(n);rows.push({address:p.toString(),offset:size,size:n,label,bytes});size+=n;return bytes;}
 function vector(header,stride,max,label){
  const begin=header.readPointer(),end=header.add(8).readPointer(),capacity=header.add(16).readPointer();
  if(begin.compare(ptr('0x10000'))<0||begin.compare(end)>0||end.compare(capacity)>0||capacity.compare(ptr('0x800000000000'))>=0)throw Error('Vector ordering');
  const length=end.sub(begin).toUInt32(),cap=capacity.sub(begin).toUInt32();
  if(!end.sub(begin).equals(ptr(length))||!capacity.sub(begin).equals(ptr(cap))||length%stride||cap%stride||length<stride||cap/stride>max||!begin.and(ptr(7)).isNull())throw Error('Vector bounds');
  add(begin,length,label);return length/stride;
 }
 const info={phase,edge,thread,runtime:runtime.toString()};
 if(phase==='gas'){
  add(runtime.add(0x1268),8,'gas factor');add(runtime.add(0x1270),40,'Cp axis descriptor');
  add(runtime.add(0x1298),24,'Cp value descriptor');add(runtime.add(0x13d0),1,'thermal flag');
  const n=vector(runtime.add(0x1270),16,4096,'Cp axis records');
  if(vector(runtime.add(0x1298),8,4096,'Cp values')!==n)throw Error('Cp size mismatch');
  let grid=1;for(const off of [0x1130,0x1158,0x1180]){
   add(runtime.add(off),40,'volume axis descriptor');grid*=vector(runtime.add(off),16,4096,'volume axis records');
   if(grid>4096)throw Error('Volume grid ceiling');
  }
  add(runtime.add(0x11a8),4,'volume node count');if(runtime.add(0x11a8).readU32()!==7)throw Error('Volume node count');
  add(runtime.add(0x11b0),8,'volume table pointer');add(runtime.add(0x11b0).readPointer(),grid*208,'volume table');
 }else if(phase==='coupling'){
  if(edge==='enter')replayBody=args[2];
  info.body=replayBody.toString();
  if(!replayBody.isNull())for(const [off,n] of [[0x10,0x48],[0x90,0x48],[0xe0,24],[0x128,24]])add(replayBody.add(off),n,'coupled body');
  add(runtime.add(0x1050),48,'twelve lookup floats');add(runtime.add(0x1370),96,'stiffness damping');
  add(runtime.add(0x1408),8,'damping power');
 }else{
  const acceleration=context.rbp.add(0x7f).readPointer();info.acceleration=acceleration.toString();
  add(acceleration,24,'external acceleration');
 }
 const data=new Uint8Array(size);for(const row of rows)data.set(new Uint8Array(row.bytes),row.offset);
 send({kind:'replay_inputs',...info,total_bytes:size,ranges:rows.map(({bytes,...r})=>r)},data.buffer);
}
hooks.push(Interceptor.attach(base.add(0xab37fe),{onEnter(){
 if(closed||callerDepth!==1||this.threadId!==owner||!frameOpen||!this.context.rbx.equals(runtime.add(0xe10)))return;
 try{if(replayDt)throw Error('Duplicate native dt');const dt=this.context.rsp.add(0x38).readDouble();
  if(!Number.isFinite(dt)||dt<=0)throw Error('Invalid native dt');replayDt=true;
  send({kind:'native_dt',thread:owner,runtime:runtime.toString(),value:dt,source:'ab37fe native stack spill'});
 }catch(e){fail(e);}
}}));
