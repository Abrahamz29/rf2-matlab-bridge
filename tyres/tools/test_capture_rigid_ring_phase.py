import struct
import unittest
import sys
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parent))
from capture_rigid_ring_phase import decode_epoch


class RigidCaptureDecodeTests(unittest.TestCase):
    def fixture(self):
        data=bytearray(0x158)
        for offset in range(0x10,0x158,8):struct.pack_into('<d',data,offset,offset/8.)
        struct.pack_into('<I',data,0xd8,127)
        meta=dict(phase='impulse_enter',body='0x20000',total_bytes=len(data),
                  ranges=[dict(address='0x20000',offset=0,size=len(data))])
        return meta,data

    def test_exact_named_fields(self):
        meta,data=self.fixture();r=decode_epoch(meta,data)
        self.assertEqual(r['state']['position'],(8.,9.,10.))
        self.assertEqual(r['state']['rotation_counter'],127)
        self.assertEqual(r['force'],(2.,3.,4.))
        self.assertEqual(r['torque'],(37.,38.,39.))
        self.assertEqual(r['state']['principal_inertia'],(40.,41.,42.))

    def test_reject_short_buffer(self):
        meta,data=self.fixture()
        with self.assertRaises(ValueError):decode_epoch(meta,data[:-1])

    def test_reject_nonfinite_state(self):
        meta,data=self.fixture();struct.pack_into('<d',data,0x40,float('nan'))
        with self.assertRaises(ValueError):decode_epoch(meta,data)


if __name__=='__main__':unittest.main()
