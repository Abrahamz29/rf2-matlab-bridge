import json
from pathlib import Path
import struct
import sys
import tempfile
import unittest
sys.path.insert(0,str(Path(__file__).resolve().parent))
from rf2_linked_replay_schema import validate_replay_inputs


class ReplaySchemaTests(unittest.TestCase):
    def fixture(self,path):
        r=0x10000
        gas=[(r+0x1268,struct.pack('<d',1.)),(r+0x1270,struct.pack('<3Q4f',0x20000,0x20010,0x20010,1.,0.,1.,1.)),
             (r+0x1298,struct.pack('<3Q',0x21000,0x21008,0x21008)),(r+0x13d0,b'\1'),
             (0x20000,struct.pack('<2d',300.,0.)),(0x21000,struct.pack('<d',20.))]
        for i,off in enumerate((0x1130,0x1158,0x1180)):
            ptr=0x30000+i*0x1000
            gas.extend(((r+off,struct.pack('<3Q4f',ptr,ptr+16,ptr+16,1.,0.,1.,1.)),(ptr,struct.pack('<2d',1.,0.))))
        gas.extend(((r+0x11a8,struct.pack('<I',7)),(r+0x11b0,struct.pack('<Q',0x40000)),(0x40000,struct.pack('<52f',*([1.]*52)))))
        coupling=[(r+0x1050,struct.pack('<12f',*([1.]*12))),(r+0x1370,struct.pack('<12d',*([1.]*12))),
                  (r+0x1408,struct.pack('<d',0.))]
        for name in ('gas_enter','gas_leave','coupling_enter','coupling_leave','frame_enter'):
            rows=gas if name.startswith('gas') else coupling if name.startswith('coupling') else [(0x50000,bytes(24))]
            raw=bytearray();ranges=[]
            for address,data in rows:ranges.append(dict(address=hex(address),size=len(data),offset=len(raw)));raw.extend(data)
            phase,edge=name.split('_');m=dict(kind='replay_inputs',phase=phase,edge=edge,runtime=hex(r),thread=1,
                total_bytes=len(raw),ranges=ranges,body='0x0',acceleration='0x50000')
            (path/('replay-'+name+'.bin')).write_bytes(raw)
            (path/('replay-'+name+'-ranges.json')).write_text(json.dumps(m))
        (path/'native-dt.json').write_text(json.dumps(dict(runtime=hex(r),thread=1,value=.01)))

    def test_complete_bounded_inputs(self):
        with tempfile.TemporaryDirectory() as d:
            p=Path(d);self.fixture(p);r=validate_replay_inputs(p,'0x10000',1,.01)
            self.assertEqual(r['decoded']['gas_enter']['volume']['condition_count'],1)
            self.assertIsNone(r['decoded']['coupling_enter']['body'])
            self.assertEqual(r['decoded']['frame_enter']['external_acceleration'],(0.,0.,0.))

    def test_reject_actual_dt_mismatch(self):
        with tempfile.TemporaryDirectory() as d:
            p=Path(d);self.fixture(p)
            with self.assertRaises(ValueError):validate_replay_inputs(p,'0x10000',1,.02)

    def test_reject_changed_prepared_volume(self):
        with tempfile.TemporaryDirectory() as d:
            p=Path(d);self.fixture(p);f=p/'replay-gas_leave.bin';raw=bytearray(f.read_bytes())
            struct.pack_into('<f',raw,len(raw)-4,2.);f.write_bytes(raw)
            with self.assertRaisesRegex(ValueError,'gas inputs changed'):validate_replay_inputs(p,'0x10000',1,.01)


if __name__=='__main__':unittest.main()
