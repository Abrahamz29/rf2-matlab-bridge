/* Optional same-invocation active descriptors at three exact phase boundaries. */
const topologyBarrier=barrier;
barrier=function(phase,edge,thread,args=null,context=null){
 topologyBarrier(phase,edge,thread,args,context);
 if(!((phase==='collision'&&edge==='leave')||(phase==='sector'&&edge==='leave')||(phase==='contacts'&&(edge==='enter'||edge==='leave'))))return;
 const chunks=[];let total=0;
 function add(p,n,label){if(n<=0||total+n>150000||p.compare(ptr('0x10000'))<0||p.compare(ptr('0x800000000000'))>=0)throw Error('Contact topology bounds');const bytes=p.readByteArray(n);chunks.push({address:p.toString(),offset:total,size:n,label,bytes});total+=n;}
 const count=runtime.add(0x700).readU32(),pool=runtime.add(0x708).readPointer();
 const active=runtime.add(0xd68).readU32(),vector=runtime.add(0xd70).readPointer();
 if(count!==504||active>count)throw Error('Contact topology count');
 add(runtime.add(0x700),4,'pool count');add(runtime.add(0x708),8,'pool pointer');
 add(runtime.add(0xd68),4,'active count');add(runtime.add(0xd70),8,'active pointer');
 if(active)add(vector,active*8,'ordered active pointers');
 let materials=null;
 if(phase==='contacts'&&edge==='enter'){
  materials=runtime.add(0x1248).readPointer();
  if(materials.compare(ptr('0x10000'))<0||materials.compare(ptr('0x800000000000'))>=0||!materials.and(ptr(7)).isNull())throw Error('Material pointer');
  add(runtime.add(0x1020),208,'current runtime52');add(runtime.add(0x1248),8,'material pointer');
  for(let j=0;j<7;j++)add(materials.add((j+1)*0x1cf8+0x68),8,'tread material original thickness');
 }
 const seen=new Set();
 for(let i=0;i<active;i++){
  const p=vector.add(i*8).readPointer(),delta=p.sub(pool),d=delta.toUInt32();
  if(!delta.equals(ptr(d))||d%0x108||d/0x108>=count||seen.has(d))throw Error('Active pool membership');
  if(p.add(0x60).readS16()!==i)throw Error('Active inverse index');seen.add(d);add(p,0x108,'active contact descriptor');
 }
 if(runtime.add(0xd68).readU32()!==active||!runtime.add(0x708).readPointer().equals(pool)||!runtime.add(0xd70).readPointer().equals(vector))throw Error('Topology changed while reading');
 if(materials!==null&&!runtime.add(0x1248).readPointer().equals(materials))throw Error('Material pointer changed');
 const raw=new Uint8Array(total);for(const c of chunks)raw.set(new Uint8Array(c.bytes),c.offset);
 send({kind:'contact_topology',phase,edge,thread,runtime:runtime.toString(),boundary_sequence:serial-1,geometry_inputs:materials!==null,
       total_bytes:total,ranges:chunks.map(({bytes,...r})=>r)},raw.buffer);
};
