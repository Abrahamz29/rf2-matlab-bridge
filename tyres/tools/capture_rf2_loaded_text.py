"""Read only the named rFactor2 Mod Mode module's .text from an existing process.
Creates local evidence; never writes process memory or changes the installation.
"""
import argparse, ctypes, hashlib, json, struct
from ctypes import wintypes as w
from pathlib import Path

class MODULEENTRY32W(ctypes.Structure):
    _fields_=[('dwSize',w.DWORD),('th32ModuleID',w.DWORD),('th32ProcessID',w.DWORD),('GlblcntUsage',w.DWORD),('ProccntUsage',w.DWORD),('modBaseAddr',ctypes.POINTER(ctypes.c_byte)),('modBaseSize',w.DWORD),('hModule',w.HMODULE),('szModule',w.WCHAR*256),('szExePath',w.WCHAR*260)]

def main():
    ap=argparse.ArgumentParser(description=__doc__);ap.add_argument('--pid',type=int,required=True);ap.add_argument('--out',type=Path,required=True);args=ap.parse_args()
    if args.out.exists():raise FileExistsError('Choose a new output directory to preserve prior captures')
    k=ctypes.WinDLL('kernel32',use_last_error=True)
    k.CreateToolhelp32Snapshot.argtypes=[w.DWORD,w.DWORD];k.CreateToolhelp32Snapshot.restype=w.HANDLE
    k.Module32FirstW.argtypes=[w.HANDLE,ctypes.POINTER(MODULEENTRY32W)];k.Module32NextW.argtypes=k.Module32FirstW.argtypes
    k.CloseHandle.argtypes=[w.HANDLE]
    snap=k.CreateToolhelp32Snapshot(0x18,args.pid)
    if snap==ctypes.c_void_p(-1).value:raise ctypes.WinError(ctypes.get_last_error())
    item=MODULEENTRY32W();item.dwSize=ctypes.sizeof(item);found=None
    try:
        ok=k.Module32FirstW(snap,ctypes.byref(item))
        while ok:
            if item.szModule.lower()=='rfactor2 mod mode.exe':
                found=(Path(item.szExePath),ctypes.cast(item.modBaseAddr,ctypes.c_void_p).value,item.modBaseSize);break
            ok=k.Module32NextW(snap,ctypes.byref(item))
    finally:k.CloseHandle(snap)
    if not found:raise RuntimeError('Selected PID has no rFactor2 Mod Mode.exe module')
    source,base,imagesize=found;original=source.read_bytes()
    if len(original)<64 or original[:2]!=b'MZ':raise ValueError('Invalid DOS header')
    pe=struct.unpack_from('<I',original,60)[0]
    if pe+64>len(original) or original[pe:pe+4]!=b'PE\0\0':raise ValueError('Invalid PE signature')
    if struct.unpack_from('<H',original,pe+24)[0]!=0x20b:raise ValueError('Expected PE32+')
    count=struct.unpack_from('<H',original,pe+6)[0];opt=struct.unpack_from('<H',original,pe+20)[0];preferred=struct.unpack_from('<Q',original,pe+48)[0]
    if pe+24+opt+count*40>len(original):raise ValueError('Truncated section table')
    sections=[]
    for i in range(count):
        o=pe+24+opt+40*i;name=original[o:o+8].rstrip(b'\0').decode();vsize,rva,rawsize,raw=struct.unpack_from('<IIII',original,o+8);sections.append((name,vsize,rva,rawsize,raw))
    _,vsize,rva,rawsize,raw=next(s for s in sections if s[0]=='.text')
    length=min(vsize,rawsize)
    if length<=0 or raw+rawsize>len(original) or rva+length>imagesize:raise ValueError('Invalid code range')
    k.OpenProcess.argtypes=[w.DWORD,w.BOOL,w.DWORD];k.OpenProcess.restype=w.HANDLE
    k.ReadProcessMemory.argtypes=[w.HANDLE,ctypes.c_void_p,ctypes.c_void_p,ctypes.c_size_t,ctypes.POINTER(ctypes.c_size_t)]
    h=k.OpenProcess(0x410,False,args.pid)
    if not h:raise ctypes.WinError(ctypes.get_last_error())
    try:
        buf=ctypes.create_string_buffer(length);n=ctypes.c_size_t()
        if not k.ReadProcessMemory(h,base+rva,buf,length,ctypes.byref(n)):raise ctypes.WinError(ctypes.get_last_error())
        if n.value!=length:raise RuntimeError('Partial code read')
        code=buf.raw
    finally:k.CloseHandle(h)
    if hashlib.sha256(source.read_bytes()).digest()!=hashlib.sha256(original).digest():raise RuntimeError('Source executable changed during capture')
    args.out.mkdir(parents=True,exist_ok=False);(args.out/'loaded-text.bin').write_bytes(code)
    result=dict(pid=args.pid,source=str(source),source_sha256=hashlib.sha256(original).hexdigest(),loaded_image_base=hex(base),preferred_image_base=hex(preferred),text_rva=hex(rva),text_raw_offset=raw,text_bytes=length,text_sha256=hashlib.sha256(code).hexdigest(),method='ReadProcessMemory PROCESS_VM_READ|QUERY_INFORMATION; .text only; no target mutations',limitations=['Single capture, process not suspended; no atomic snapshot guarantee','Only executable .text read; on-disk metadata is separate evidence'])
    (args.out/'capture.json').write_text(json.dumps(result,indent=2));print(json.dumps(result,indent=2))
if __name__=='__main__':main()
