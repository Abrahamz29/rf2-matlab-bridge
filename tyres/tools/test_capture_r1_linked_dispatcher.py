"""Prove overlapping observers share one native hook and retain own state."""
from pathlib import Path
import subprocess

from capture_r1_linked_runtime import build_script


def main() -> None:
    script = build_script({'loaded_image_base': '0x140000000',
                           'controller': '0x200000000'}, Path('pTool/r1.tgm'))
    dispatcher = script.split('const __linkedHooks=', 1)[1].split(
        '(function(send,Interceptor)', 1)[0]
    js = """const assert=require('node:assert/strict');
const hooks=new Map(),native={attach(address,callbacks){
 if(hooks.has(address))throw Error('Two native hooks for same address');
 hooks.set(address,callbacks);return {detach(){}};
}};
const proxy=new Function('Interceptor', 'const __linkedHooks='+%s+
 '\\nreturn __linkedInterceptor;')(native);
const calls=[];
const first=proxy.attach('0x1000',{onEnter(){this.chosen=true;calls.push('a-in');},
 onLeave(){assert.equal(this.chosen,true);calls.push('a-out');}});
proxy.attach('0x1000',{onEnter(){assert.equal(this.chosen,undefined);this.chosen=false;
 calls.push('b-in');},onLeave(){assert.equal(this.chosen,false);calls.push('b-out');}});
const nativeHook=hooks.get('0x1000');
const invocation={threadId:11,returnAddress:'0x2000',context:{}};
nativeHook.onEnter.call(invocation,[]);nativeHook.onLeave.call(invocation,0);
assert.deepEqual(calls,['a-in','b-in','a-out','b-out']);
first.detach();nativeHook.onEnter.call(invocation,[]);nativeHook.onLeave.call(invocation,0);
assert.deepEqual(calls.slice(4),['b-in','b-out']);
assert.equal(hooks.size,1);
""" % repr(dispatcher)
    subprocess.run(['node'], input=js, text=True, check=True)


if __name__ == '__main__':
    main()
