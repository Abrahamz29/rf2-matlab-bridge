import hashlib
import json
from pathlib import Path
import sys
import tempfile
import unittest
sys.path.insert(0,str(Path(__file__).resolve().parent))
import test_capture_ring_frame_phase as capture_tests
from compare_native_ring_frame import compare,EXPECTED_SOURCE


class FrameComparisonTests(unittest.TestCase):
    def fixture(self,path):
        m,data=capture_tests.FrameCaptureTests().fixture()
        # Zero acceleration makes this synthetic zero-inertia state stationary.
        data[-24:]=bytes(24)
        config=dict(runtime=m['runtime'],body=m['body'],enter=hex(0x1409acd39),
                    leave=hex(0x1409ad088),drift_dt=hex(0x140ab37fe),expected_dt=.01)
        before=dict(source_sha256=EXPECTED_SOURCE,tgm_sha256='test-tgm',loaded_image_base='0x140000000',
                    runtime_contacts=dict(runtime=m['runtime']),realtime_controller=dict(
                        test_mode=-2,pending_single_step=0,sample_rate=100,single_step_dt=.01))
        hashes={}
        for phase in ('frame_enter','frame_leave'):
            self.write(path,phase+'-ranges.json',dict(m,phase=phase))
            (path/(phase+'.bin')).write_bytes(data);hashes[phase]=hashlib.sha256(data).hexdigest()
        self.write(path,'before.json',before);self.write(path,'dt.json',dict(value=.01))
        manifest=dict(source_sha256=EXPECTED_SOURCE,tgm_sha256='test-tgm',configuration=config,
                      dt_observation=dict(value=.01),raw_sha256=hashes)
        self.write(path,'manifest.json',manifest)
        return manifest

    def write(self,path,name,value):(path/name).write_text(json.dumps(value))

    def test_fresh_raw_decode_ignores_predecoded_state(self):
        with tempfile.TemporaryDirectory() as name:
            p=Path(name);self.fixture(p);self.write(p,'frame_leave.json',dict(state='untrusted'))
            r=compare(p);self.assertEqual((r['exact_scalars'],r['total_scalars']),(41,41))

    def test_reject_changed_raw(self):
        with tempfile.TemporaryDirectory() as name:
            p=Path(name);self.fixture(p);raw=bytearray((p/'frame_enter.bin').read_bytes());raw[0]=1
            (p/'frame_enter.bin').write_bytes(raw)
            with self.assertRaisesRegex(ValueError,'hash'):compare(p)

    def test_reject_wrong_dt(self):
        with tempfile.TemporaryDirectory() as name:
            p=Path(name);self.fixture(p);self.write(p,'dt.json',dict(value=.02))
            with self.assertRaisesRegex(ValueError,'dt'):compare(p)

    def test_reject_wrong_hook(self):
        with tempfile.TemporaryDirectory() as name:
            p=Path(name);m=self.fixture(p);m['configuration']['leave']='0x1409ad080';self.write(p,'manifest.json',m)
            with self.assertRaisesRegex(ValueError,'Hook'):compare(p)


if __name__=='__main__':unittest.main()
