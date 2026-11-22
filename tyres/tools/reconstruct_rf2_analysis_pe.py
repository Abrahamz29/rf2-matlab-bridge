"""Build an explicitly requested, non-executable-purpose analysis PE from captured .text.
Original files and the running process are never changed. DIR64 relocations inside
.text are normalized to the original preferred image base; all other sections
remain original disk bytes. The result is a hybrid analysis artifact, not a dump
of the entire process and not intended for execution.
"""
import argparse, hashlib, json, struct
from pathlib import Path


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('capture',type=Path)
    p.add_argument('--out',type=Path,required=True)
    args=p.parse_args()
    if args.out.exists() or args.out.with_suffix(args.out.suffix+'.json').exists():raise FileExistsError(args.out)
    meta=json.loads((args.capture/'capture.json').read_text())
    original=Path(meta['source']).read_bytes();code=(args.capture/'loaded-text.bin').read_bytes()
    if hashlib.sha256(original).hexdigest()!=meta['source_sha256']:raise ValueError('Source hash changed')
    if hashlib.sha256(code).hexdigest()!=meta['text_sha256']:raise ValueError('Capture hash mismatch')
    if len(original)<64 or original[:2]!=b'MZ':raise ValueError('Invalid DOS header')
    pe=struct.unpack_from('<I',original,60)[0]
    if pe+24+160>len(original) or original[pe:pe+4]!=b'PE\0\0' or struct.unpack_from('<H',original,pe+24)[0]!=0x20b:raise ValueError('Expected PE32+')
    count=struct.unpack_from('<H',original,pe+6)[0];opt=struct.unpack_from('<H',original,pe+20)[0]
    if opt<160 or pe+24+opt+count*40>len(original):raise ValueError('Truncated PE headers')
    sections=[];text_sections=[]
    for i in range(count):
        o=pe+24+opt+40*i;vs,rva,rs,raw=struct.unpack_from('<IIII',original,o+8);sections.append((rva,rs,raw))
        if original[o:o+8].rstrip(b'\0') == b'.text':text_sections.append((rva,raw,min(vs,rs)))
    def raw_offset(rva):
        for start,size,raw in sections:
            if start<=rva<start+size:return raw+rva-start
        raise ValueError('Unmapped RVA')
    start=int(meta['text_rva'],16);end=start+len(code);delta=int(meta['loaded_image_base'],16)-int(meta['preferred_image_base'],16)
    raw=meta['text_raw_offset']
    if len(text_sections)!=1 or (start,raw,len(code))!=text_sections[0] or meta['text_bytes']!=len(code):
        raise ValueError('Capture must match the complete declared .text capture range')
    if not code or raw<0 or raw+len(code)>len(original) or raw_offset(start)!=raw:raise ValueError('Invalid capture code range')
    if struct.unpack_from('<Q',original,pe+48)[0]!=int(meta['preferred_image_base'],16):raise ValueError('Preferred base mismatch')
    normalized=bytearray(code);changes=[]
    reloc_rva,reloc_size=struct.unpack_from('<II',original,pe+24+112+5*8)
    if delta and not reloc_rva:raise ValueError('ASLR difference without relocation table')
    if reloc_rva:
        begin=raw_offset(reloc_rva);limit=begin+reloc_size;cursor=begin
        if limit>len(original):raise ValueError('Truncated relocation table')
        while cursor<limit:
            if cursor+8>limit:raise ValueError('Truncated relocation block')
            page,size=struct.unpack_from('<II',original,cursor)
            if size<8 or size%2 or cursor+size>limit:raise ValueError('Invalid relocation block')
            for entry_offset in range(cursor+8,cursor+size,2):
                entry=struct.unpack_from('<H',original,entry_offset)[0];kind=entry>>12;target=page+(entry&4095)
                if kind==0 or not start<=target<end:continue
                if kind!=10 or target+8>end:raise ValueError('Unsupported code relocation')
                offset=target-start;value=struct.unpack_from('<Q',normalized,offset)[0]
                struct.pack_into('<Q',normalized,offset,(value-delta)&0xffffffffffffffff)
                changes.append(hex(target))
            cursor+=size
    output=bytearray(original);output[raw:raw+len(code)]=normalized
    args.out.parent.mkdir(parents=True,exist_ok=True);args.out.write_bytes(output)
    report=dict(source_sha256=meta['source_sha256'],capture_sha256=meta['text_sha256'],analysis_sha256=hashlib.sha256(output).hexdigest(),loaded_image_base=meta['loaded_image_base'],normalized_base=meta['preferred_image_base'],normalized_dir64_count=len(changes),normalized_dir64_rvas=changes,limitations=['Hybrid artifact: captured code and on-disk data/imports/metadata','Not intended for execution; no signature validity claim','No runtime data sections copied'])
    args.out.with_suffix(args.out.suffix+'.json').write_text(json.dumps(report,indent=2))
    print(json.dumps({k:v for k,v in report.items() if k!='normalized_dir64_rvas'},indent=2))
if __name__=='__main__':main()
