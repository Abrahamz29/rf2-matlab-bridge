import sys
from pathlib import Path
import unittest
sys.path.insert(0,str(Path(__file__).parent))
from capture_runtime_force_phase import EpochMemory

class EpochTests(unittest.TestCase):
    def test_subrange_and_uncaptured_range(self):
        m=EpochMemory(dict(total_bytes=4,ranges=[dict(address='0x10000',offset=0,size=4)]),b'abcd')
        self.assertEqual(m.read(0x10001,2,'test'),b'bc')
        with self.assertRaisesRegex(ValueError,'Uncaptured'):m.read(0x10003,2,'test')
    def test_reject_malformed_budget_and_range(self):
        with self.assertRaises(ValueError):EpochMemory(dict(total_bytes=3,ranges=[]),b'abcd')
        with self.assertRaises(ValueError):EpochMemory(dict(total_bytes=4,ranges=[dict(address='0x10000',offset=2,size=4)]),b'abcd')
    def test_hook_scoped_and_no_target_calls(self):
        script=Path(__file__).with_name('capture_runtime_force_phase.js').read_text()
        self.assertIn('!args[0].equals(ptr(cfg.runtime))',script)
        self.assertIn('armed=false',script)
        self.assertIn('listener.detach()',script)
        self.assertNotIn('NativeFunction',script)
        self.assertNotIn('.write',script)

if __name__=='__main__':unittest.main()
