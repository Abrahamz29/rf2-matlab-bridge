/* Bounded pure-function calls to source-hashed ModMode finite CRT trig. */
const cfg=CONFIG,base=ptr(cfg.base),qsa=ptr(cfg.qsa),controller=ptr(cfg.controller);
function hex(array){return Array.from(new Uint8Array(array),v=>v.toString(16).padStart(2,'0')).join('');}
function decode(input){if(typeof input!=='string'||!/^[0-9a-f]{16}$/.test(input))throw Error('Bad binary64 input');
 const bytes=new Uint8Array(8);for(let i=0;i<8;i++)bytes[i]=parseInt(input.slice(i*2,i*2+2),16);
 return new DataView(bytes.buffer).getFloat64(0,true);}
function encode(value){const bytes=new Uint8Array(8);new DataView(bytes.buffer).setFloat64(0,value,true);return hex(bytes.buffer);}
function idle(){if(controller.add(8).readU8()!==0||controller.add(0x23a4).readU8()!==0||
 controller.add(0x16a0).readU32()!==0)throw Error('ModMode no longer idle');}
if(Process.arch!=='x64'||!Array.isArray(cfg.angles)||cfg.angles.length<1||cfg.angles.length>cfg.max_angles||
 cfg.max_angles>1024)throw Error('Sweep architecture/count gate');
idle();
for(const rva of [cfg.functions.sin,cfg.functions.cos]){
 if(hex(base.add(rva).readByteArray(cfg.prologue.length/2))!==cfg.prologue)throw Error('CRT function prologue changed');
}
const nativeSine=new NativeFunction(base.add(cfg.functions.sin),'double',['double'],{abi:'win64',scheduling:'exclusive'});
const nativeCosine=new NativeFunction(base.add(cfg.functions.cos),'double',['double'],{abi:'win64',scheduling:'exclusive'});
const rows=[];
for(const input of cfg.angles){
 const angle=decode(input);if(!Number.isFinite(angle)||angle<0||angle>=Math.PI*2)throw Error('Finite angle domain changed');
 const sin=nativeSine(angle),cos=nativeCosine(angle);
 if(!Number.isFinite(sin)||!Number.isFinite(cos)||Math.abs(sin)>1||Math.abs(cos)>1)throw Error('CRT return outside trig domain');
 rows.push({input_le64:input,sin_le64:encode(sin),cos_le64:encode(cos)});
}
idle();
send({kind:'crt_trig_sweep',qsa:qsa.toString(),pairs:rows});
