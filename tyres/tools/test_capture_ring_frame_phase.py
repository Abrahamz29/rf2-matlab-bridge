from pathlib import Path
import struct
import sys
import unittest
sys.path.insert(0,str(Path(__file__).resolve().parent))
from capture_ring_frame_phase import decode_epoch


class FrameCaptureTests(unittest.TestCase):
    def fixture(self):
        r=0x20000;b=r+0xe10;accel=0x30000;data=bytearray();ranges=[]
        def add(address,content):
            ranges.append(dict(address=hex(address),size=len(content),offset=len(data)))
            data.extend(content)
        for off,n in ((0x10,0x30),(0x40,0x18),(0x58,0x38),(0x90,0x48),(0xd8,4),(0xe0,0x78)):
            add(b+off,bytes(n))
        add(r+0xe18,struct.pack('<d',2.));add(r+0x13d2,b'\x01')
        for i in range(8):add(r+0x420+i*0x60,struct.pack('<3d',i,i+1,i+2))
        add(accel,struct.pack('<3d',0.,-9.81,0.))
        meta=dict(phase='frame_enter',runtime=hex(r),body=hex(b),acceleration=hex(accel),
                  frame='0x40000',total_bytes=len(data),ranges=ranges)
        return meta,data

    def test_named_fields(self):
        meta,data=self.fixture();r=decode_epoch(meta,data)
        self.assertLess(len(data),1024);self.assertEqual(r['mass'],2.)
        self.assertEqual(r['external_acceleration'],(0.,-9.81,0.))
        self.assertEqual(r['sector_first_moments'][7],(7.,8.,9.))

    def test_body_binding(self):
        meta,data=self.fixture();meta['body']='0x40000'
        with self.assertRaises(ValueError):decode_epoch(meta,data)

    def test_short_bytes(self):
        meta,data=self.fixture()
        with self.assertRaises(ValueError):decode_epoch(meta,data[:-1])

    def test_reject_nonfinite_acceleration(self):
        meta,data=self.fixture();struct.pack_into('<d',data,len(data)-24,float('nan'))
        with self.assertRaises(ValueError):decode_epoch(meta,data)

    def test_reject_disabled(self):
        meta,data=self.fixture();row=next(x for x in meta['ranges'] if x['size']==1);data[row['offset']]=0
        with self.assertRaises(ValueError):decode_epoch(meta,data)


if __name__=='__main__':unittest.main()
