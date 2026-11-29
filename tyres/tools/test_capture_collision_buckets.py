import hashlib
from pathlib import Path
import struct
import sys
import unittest
sys.path.insert(0,str(Path(__file__).resolve().parent))
from capture_collision_buckets import compare_epochs,SIGNATURES,classify_failure


class BucketCaptureTests(unittest.TestCase):
    def test_empty_rows_distinct_from_hook_identity_failure(self):
        d=dict(entry_matches=1,origin_hits=6,origin_matches=6,input_hits=6,input_matches=6,
               output_hits=6,output_matches=6,rows=[dict(row=j*7,sample_count=0) for j in range(6)])
        self.assertEqual(classify_failure(d),'six_native_empty_broadphase_rows_observed')
        d['origin_matches']=0
        self.assertEqual(classify_failure(d),'mid_hook_identity_mismatch_observed')

    def test_missing_mid_hook_not_mislabeled_empty(self):
        d=dict(entry_matches=1,origin_hits=0,origin_matches=0,input_hits=0,input_matches=0,
               output_hits=0,output_matches=0,rows=[])
        self.assertEqual(classify_failure(d),'no_origin_hook_observed')
    def fixture(self):
        runtime=0x10000;frame=0x20000;segments=0x40000;mapping=0x50000;origin=frame+0x420;n=2;start=frame+0x1b20
        def build(phase,entries):
            raw=bytearray();ranges=[]
            for address,data in entries:ranges.append(dict(address=hex(address),size=len(data),offset=len(raw)));raw.extend(data)
            return dict(phase=phase,runtime=hex(runtime),frame=hex(frame),thread=1,row=0,sample_count=n,
                origin_address=hex(origin),segment_pointer=hex(segments),mapping_pointer=hex(mapping),
                total_bytes=len(raw),ranges=ranges,sha256=hashlib.sha256(raw).hexdigest()),raw
        inputs=[(origin,struct.pack('<d',0.)),(start,struct.pack('<2I',99,5)),(runtime+0x728,struct.pack('<d',1.)),
                (runtime+0xdf8,struct.pack('<2Q',segments,mapping)),(mapping,struct.pack('<504H',99,5,*([0]*502))),
                (segments+99*48,struct.pack('<6d',0.,0.,.5,0.,0.,2.4)),(segments+5*48,struct.pack('<6d',0.,0.,.2,0.,0.,1.))]
        buckets=((99,5),(99,5),(99,),(),(),());starts=[start+(j+1)*n*4 for j in range(6)];ends=[a+len(b)*4 for a,b in zip(starts,buckets)]
        outputs=[(frame,struct.pack('<6Q',*starts)),(frame+0x50,struct.pack('<6Q',*ends))]
        outputs.extend((a,struct.pack('<'+str(len(b))+'I',*b)) for a,b in zip(starts,buckets) if b)
        return (*build('bucket_input',inputs),*build('bucket_output',outputs))

    def test_sparse_mapping_and_exact_buckets(self):
        r=compare_epochs(*self.fixture());self.assertEqual(r['exact_buckets'],6);self.assertEqual(r['sample_indices'],(99,5))

    def test_tampered_raw_rejected(self):
        a,b,c,d=self.fixture();b[0]^=1
        with self.assertRaises(ValueError):compare_epochs(a,b,c,d)

    def test_wrong_frame_rejected(self):
        a,b,c,d=self.fixture();c['frame']='0x21000'
        with self.assertRaises(ValueError):compare_epochs(a,b,c,d)

    def test_oversized_count_rejected(self):
        a,b,c,d=self.fixture();a['sample_count']=c['sample_count']=505
        with self.assertRaises(ValueError):compare_epochs(a,b,c,d)

    def test_empty_row_is_not_completed_oracle(self):
        a,b,c,d=self.fixture();a['sample_count']=c['sample_count']=0
        with self.assertRaises(ValueError):compare_epochs(a,b,c,d)

    def test_incomplete_output_rejected(self):
        a,b,c,d=self.fixture();d=d[:-4];c['sha256']=hashlib.sha256(d).hexdigest()
        with self.assertRaises(ValueError):compare_epochs(a,b,c,d)

    def test_origin_must_be_native_row_source(self):
        a,b,c,d=self.fixture();a['origin_address']='0x20428'
        with self.assertRaisesRegex(ValueError,'row source'):compare_epochs(a,b,c,d)

    def test_source_pointer_bounds_even_with_matching_metadata(self):
        a,b,c,d=self.fixture();pointer_row=next(x for x in a['ranges'] if x['address']==hex(0x10000+0xdf8))
        struct.pack_into('<Q',b,pointer_row['offset'],0x800000000000);a['segment_pointer']='0x800000000000'
        a['sha256']=hashlib.sha256(b).hexdigest()
        with self.assertRaisesRegex(ValueError,'Pointer bounds'):compare_epochs(a,b,c,d)

    def test_unmapped_segment_rejected_before_following(self):
        a,b,c,d=self.fixture();row=next(x for x in a['ranges'] if x['address']==hex(0x20000+0x1b20))
        struct.pack_into('<I',b,row['offset'],100);a['sha256']=hashlib.sha256(b).hexdigest()
        with self.assertRaisesRegex(ValueError,'mapping membership'):compare_epochs(a,b,c,d)

    def test_signatures_are_exact_nonempty_hex(self):
        self.assertEqual([x[0] for x in SIGNATURES],[0x98f150,0x9907c9,0x9908c4,0x990a66])
        self.assertTrue(all(len(bytes.fromhex(s))>=14 for _,s in SIGNATURES))


if __name__=='__main__':unittest.main()
