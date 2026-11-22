/* Exact-runtime entry and post-prune instruction boundary, one invocation. */
const cfg=CONFIG;let armed=true,owner=null;const hooks=[];
function stop(){for(const hook of hooks)hook.detach();}
function snapshot(phase){
 const r=ptr(cfg.runtime),pool=r.add(0x708).readPointer(),count=r.add(0xd68).readU32();
 if(r.add(0x700).readU32()!==504||count>504)throw Error('Pool/count gate');
 const vector=r.add(0xd70).readPointer(),chunks=[];let offset=0;
 function take(p,size){if(p.compare(ptr('0x10000'))<0)throw Error('Pointer gate');const bytes=p.readByteArray(size);chunks.push({address:p.toString(),size,offset,bytes});offset+=size;}
 take(r.add(0x700),16);take(r.add(0xd68),16);take(pool,504*0x108);
 if(count)take(vector,count*8);
 const data=new Uint8Array(offset);for(const c of chunks)data.set(new Uint8Array(c.bytes),c.offset);
 send({kind:'snapshot',phase,runtime:r.toString(),ranges:chunks.map(({bytes,...v})=>v),total_bytes:offset},data.buffer);
}
hooks.push(Interceptor.attach(ptr(cfg.entry),{onEnter(args){
 if(!armed||!args[0].equals(ptr(cfg.runtime)))return;
 armed=false;owner=this.threadId;
 try{snapshot('collision_enter');}catch(e){send({kind:'failure',error:String(e)});owner=null;stop();}
}}));
hooks.push(Interceptor.attach(ptr(cfg.after),{onEnter(){
 if(owner===null||this.threadId!==owner||!this.context.rdi.equals(ptr(cfg.runtime)))return;
 try{snapshot('collision_pruned');send({kind:'complete'});}catch(e){send({kind:'failure',error:String(e)});}finally{owner=null;stop();}
}}));
send({kind:'armed'});
