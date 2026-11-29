import hashlib
import json
from pathlib import Path
import struct
import tempfile
import unittest

from tyres.tools.rf2_triangle_admission_schema import decode_admission,validate_pair
from tyres.tools.test_capture_late_triangle import LateTriangleTests
from tyres.tools.capture_late_triangle import run,validate_directory


POOL=0x200000
LIST=0x300000
CANDIDATES=[dict(pool_index=2),dict(pool_index=5),dict(pool_index=2)]


def fixture(phase,active_ids,indices=(0,-1)):
    raw=bytearray(struct.pack('<IQIQI',504,POOL,len(active_ids),LIST,2))
    raw.extend(struct.pack(f'<{len(active_ids)}Q',*(POOL+i*0x108 for i in active_ids)))
    for index,slot in zip((2,5),indices):
        raw.extend(struct.pack('<Hh6Q',index,slot,*range(6)))
    meta=dict(phase=phase,sha256=hashlib.sha256(raw).hexdigest(),total_bytes=len(raw),
              candidate_ids=[2,5],active_count=len(active_ids))
    return meta,bytes(raw)


class AdmissionSchemaTests(unittest.TestCase):
    def test_one_new_contact_and_duplicate_candidate(self):
        pre=decode_admission(*fixture('admission_pre',[2]),CANDIDATES)
        post=decode_admission(*fixture('admission_post',[2,5],(0,1)),CANDIDATES)
        pair=validate_pair(pre,post)
        self.assertEqual(pair['new_active_pool_indices'],[5])
        self.assertEqual(pre['candidate_records'][1]['fields_bits'],tuple(range(6)))

    def test_wrong_slot_and_wrong_pointer_rejected(self):
        meta,raw=fixture('admission_pre',[2])
        changed=bytearray(raw);struct.pack_into('<h',changed,28+8+52+2,0)
        meta['sha256']=hashlib.sha256(changed).hexdigest()
        with self.assertRaisesRegex(ValueError,'slot mismatch'):
            decode_admission(meta,bytes(changed),CANDIDATES)
        meta,raw=fixture('admission_pre',[2]);changed=bytearray(raw)
        struct.pack_into('<Q',changed,28,POOL+2*0x108+1);meta['sha256']=hashlib.sha256(changed).hexdigest()
        with self.assertRaisesRegex(ValueError,'pointer membership'):
            decode_admission(meta,bytes(changed),CANDIDATES)
        meta,raw=fixture('admission_pre',[2]);changed=bytearray(raw)
        struct.pack_into('<Q',changed,28,POOL+3*0x108);meta['sha256']=hashlib.sha256(changed).hexdigest()
        with self.assertRaisesRegex(ValueError,'slot mismatch'):
            decode_admission(meta,bytes(changed),CANDIDATES)

    def test_identity_hash_and_size_rejected(self):
        meta,raw=fixture('admission_pre',[2])
        with self.assertRaisesRegex(ValueError,'hash'):
            decode_admission(meta,raw[:-1],CANDIDATES)
        meta['candidate_ids']=[5,2]
        with self.assertRaisesRegex(ValueError,'candidate identity'):
            decode_admission(meta,raw,CANDIDATES)

    def test_post_prefix_and_noncandidate_append_rejected(self):
        pre=decode_admission(*fixture('admission_pre',[2]),CANDIDATES)
        post=decode_admission(*fixture('admission_post',[5,2],(1,0)),CANDIDATES)
        with self.assertRaisesRegex(ValueError,'reordered'):
            validate_pair(pre,post)
        post=decode_admission(*fixture('admission_post',[2,3],(0,-1)),CANDIDATES)
        with self.assertRaisesRegex(ValueError,'Noncandidate'):
            validate_pair(pre,post)

    def test_capture_directory_binds_same_triangle_epoch(self):
        t=LateTriangleTests();input_entries=[
            (0x10000+0xda0,struct.pack('<2Q',0x30000,0x30008),'list'),
            (0x30000,struct.pack('<Q',0x40000),'member'),
            (0x40000,struct.pack('<3I',0,1,2),'indices'),
            (0x60098,struct.pack('<Q',0x70000),'vertex allocation pointer')]
        positions=[]
        for j in range(3):
            positions.append(hex(0x70018+j*64))
            input_entries.append((0x70018+j*64,struct.pack('<3d',float(j),0.,0.),'position'))
        inp=t.epoch('triangle_input',input_entries,positions=positions)
        out=t.output(n=1,index=5)
        candidates=[dict(pool_index=5)]
        def admitted(phase,active_ids,slot):
            raw=bytearray(struct.pack('<IQIQI',504,POOL,len(active_ids),LIST,1))
            raw.extend(struct.pack(f'<{len(active_ids)}Q',*(POOL+i*0x108 for i in active_ids)))
            raw.extend(struct.pack('<Hh6Q',5,slot,*range(6)))
            meta=dict(phase=phase,runtime='0x10000',thread=1,frame='0x20000',ordinal=0,
                      primitive='0x40000',sha256=hashlib.sha256(raw).hexdigest(),
                      total_bytes=len(raw),candidate_ids=[5],active_count=len(active_ids))
            return meta,bytes(raw)
        with tempfile.TemporaryDirectory() as directory:
            path=Path(directory)
            for phase,pair in [('triangle_input',inp),('triangle_output',out),
                               ('admission_pre',admitted('admission_pre',[],-1)),
                               ('admission_post',admitted('admission_post',[5],0))]:
                meta,raw=pair
                (path/(phase+'.bin')).write_bytes(raw)
                (path/(phase+'-ranges.json')).write_text(json.dumps(meta))
            (path/'completion.json').write_text(json.dumps(dict(result='nonempty_triangle',empty_triangles=0)))
            result=validate_directory(path,'0x10000',admission=True)
            self.assertEqual(result['admission']['new_active_pool_indices'],[5])
            self.assertEqual(result['epochs'][-1]['candidates'][0]['pool_index'],candidates[0]['pool_index'])

    def test_incompatible_opt_ins_fail_before_attach(self):
        with self.assertRaisesRegex(ValueError,'Choose one'):
            run(1,Path('unused.tgm'),Path('unused-output'),accepted_leaves=True,admission=True)


if __name__=='__main__':unittest.main()
