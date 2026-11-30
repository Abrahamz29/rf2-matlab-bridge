"""Offline packet and rigid-body checks for the bounded frame oracle."""
import hashlib
import json
from pathlib import Path
import struct
import tempfile
import unittest

from tyres.tools.capture_r1_segment_frame import BODY_SIZE, validate_directory
from tyres.tools.compare_r1_segment_frame import decode_body


class SegmentFrameCaptureTest(unittest.TestCase):
    def test_body_offsets_are_explicit(self):
        raw=bytearray(BODY_SIZE)
        struct.pack_into('<3d',raw,0x40-0x10,1.,2.,3.)
        struct.pack_into('<3d',raw,0xe0-0x10,4.,5.,6.)
        struct.pack_into('<I',raw,0xd8-0x10,129)
        state=decode_body(bytes(raw))
        self.assertEqual(state.position,(1.,2.,3.))
        self.assertEqual(state.angular_velocity,(4.,5.,6.))
        self.assertEqual(state.rotation_counter,129)
        with self.assertRaises(ValueError):
            decode_body(bytes(raw[:-1]))

    def test_hash_and_single_invocation_gate(self):
        runtime='0x100000';base='0x140000000';copy='0x200000'
        caller=hex(int(base,16)+0x9acbdb)
        chunks={'pre':bytes(BODY_SIZE*2),'dt':struct.pack('<d',0.001),'post':bytes(BODY_SIZE)}
        labels={'pre':(('runtime_body',BODY_SIZE),('copied_body',BODY_SIZE)),
                'dt':(('drift_duration',8),),'post':(('predicted_body',BODY_SIZE),)}
        with tempfile.TemporaryDirectory() as temporary:
            folder=Path(temporary)
            for phase,raw in chunks.items():
                (folder/f'{phase}.bin').write_bytes(raw)
                offset=0;ranges=[]
                addresses={'pre':(int(runtime,16)+0xe20,int(copy,16)+0x10),
                           'dt':(0x300000,), 'post':(int(copy,16)+0x10,)}[phase]
                for (label,size),address in zip(labels[phase],addresses):
                    ranges.append(dict(label=label,size=size,offset=offset,address=hex(address)))
                    offset+=size
                metadata=dict(kind='snapshot',phase=phase,runtime=runtime,thread=7,
                              copy=copy,caller_return=caller,total_bytes=len(raw),
                              ranges=ranges,sha256=hashlib.sha256(raw).hexdigest())
                (folder/f'{phase}-ranges.json').write_text(json.dumps(metadata))
            (folder/'completion.json').write_text(json.dumps(dict(kind='complete',runtime=runtime,
                                                                  thread=7,copy=copy,caller_return=caller)))
            result=validate_directory(folder,runtime=runtime,base=base)
            self.assertEqual(result['duration'],0.001)
            (folder/'dt.bin').write_bytes(struct.pack('<d',0.002))
            with self.assertRaisesRegex(ValueError,'hash'):
                validate_directory(folder,runtime=runtime,base=base)
            meta=json.loads((folder/'dt-ranges.json').read_text())
            meta['sha256']=hashlib.sha256((folder/'dt.bin').read_bytes()).hexdigest()
            (folder/'dt-ranges.json').write_text(json.dumps(meta))
            completion=json.loads((folder/'completion.json').read_text())
            completion.update(frame_calls=2,skipped_zero=1)
            (folder/'completion.json').write_text(json.dumps(completion))
            with self.assertRaisesRegex(ValueError,'scan count'):
                validate_directory(folder,runtime=runtime,base=base)
            positive=validate_directory(folder,runtime=runtime,base=base,
                                        require_positive_dt=True,max_frame_calls=2)
            self.assertEqual((positive['frame_calls'],positive['skipped_zero']),(2,1))


if __name__=='__main__':
    unittest.main()
