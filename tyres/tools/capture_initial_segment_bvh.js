/* One initial aabd70 call from 9ae430 on an idle R1 TGM reload. Read only. */
const cfg=CONFIG,base=ptr(cfg.base),runtime=ptr(cfg.runtime),container=runtime.add(0xde8);
let done=false,entered=false,hook;
function fail(e){if(done)return;done=true;send({kind:'failure',error:String(e)});hook.detach();}
function checked(p,n){if(n<1||n>58472||p.compare(ptr('0x10000'))<0||
 p.add(n).compare(ptr('0x800000000000'))>=0)throw Error('Bounded pointer');
 return new Uint8Array(p.readByteArray(n));}
function emit(phase,items,extra){let total=0;const chunks=[],ranges=[];
 for(const [p,n,label] of items){const chunk=checked(p,n);chunks.push(chunk);
  ranges.push({address:p.toString(),offset:total,size:n,label});total+=n;}
 const ceiling=phase==='entry'?26248:58472;
 if(total>ceiling)throw Error('Phase byte budget');
 const data=new Uint8Array(total);let cursor=0;for(const chunk of chunks){data.set(chunk,cursor);cursor+=chunk.length;}
 send({kind:'snapshot',phase,runtime:runtime.toString(),container:container.toString(),
       thread:extra.thread,return_address:extra.returnAddress,total_bytes:total,ranges},data.buffer);
}
function fields(){return {node:container.readPointer(),capacity:container.add(8).readU32(),
 count:container.add(12).readU32(),segments:container.add(16).readPointer(),
 map0:container.add(24).readPointer(),map1:container.add(32).readPointer()};}
function permutation(p){const seen=new Set();for(let i=0;i<504;i++){
 const value=p.add(i*2).readU16();if(value>=504||seen.has(value))throw Error('Invalid BVH map permutation');seen.add(value);}}
for(const sig of cfg.signatures){const got=Array.from(checked(base.add(sig.rva),sig.hex.length/2),
 x=>x.toString(16).padStart(2,'0')).join('');if(got!==sig.hex)throw Error('Code signature mismatch '+sig.rva);}
if(cfg.container!==container.toString())throw Error('Prepared container address changed');
hook=Interceptor.attach(base.add(0xaabd70),{
 onEnter(args){this.selected=false;if(done||!args[0].equals(container))return;
  try{if(entered)throw Error('Duplicate initial builder call');
   if(!this.returnAddress.equals(base.add(0x9af96a))||!this.context.r13.equals(runtime))
    throw Error('Builder call is not 9ae430 initial load');
   if(cfg.controller!==null&&(ptr(cfg.controller).add(8).readU8()!==0||
      ptr(cfg.controller).add(0x23a4).readU8()!==0))throw Error('Physics/automation became active');
   const f=fields();if(f.count!==504||f.segments.isNull()||f.map0.isNull()||f.map1.isNull())
    throw Error('Expected 504 initialized segments and both maps');
   if(!f.node.isNull())throw Error('Expected empty initial BVH node pointer');
   permutation(f.map0);permutation(f.map1);
   this.initial=f;this.selected=true;this.owner=this.threadId;
   this.returnSite=this.returnAddress.toString();entered=true;
   emit('entry',[[container,40,'container'],[f.segments,24192,'initial_segments'],
                 [f.map0,1008,'entry_map0'],[f.map1,1008,'entry_map1']],
        {thread:this.owner,returnAddress:this.returnSite});
  }catch(e){fail(e);}
 },
 onLeave(){if(!this.selected||done)return;
  try{if(this.threadId!==this.owner)throw Error('Builder returned on different thread');
   const f=fields();if(f.count!==504||f.capacity<1||f.capacity>1007||f.node.isNull()||
       f.segments.isNull()||!f.map0.equals(this.initial.map0)||!f.map1.equals(this.initial.map1))
    throw Error('Initial BVH return container invalid');
   if(f.segments.equals(this.initial.segments))throw Error('Expected reordered segment allocation');
   permutation(f.map0);permutation(f.map1);
   emit('return',[[container,40,'container'],[f.node,f.capacity*32,'node_allocation'],
                  [f.segments,24192,'reordered_segments'],[f.map0,1008,'return_map0'],
                  [f.map1,1008,'return_map1']],
        {thread:this.owner,returnAddress:this.returnSite});
   done=true;send({kind:'complete',runtime:runtime.toString(),container:container.toString(),
                   thread:this.owner,return_address:this.returnSite,capacity:f.capacity});hook.detach();
  }catch(e){fail(e);}
 }
});
send({kind:'armed',runtime:runtime.toString(),container:container.toString()});
