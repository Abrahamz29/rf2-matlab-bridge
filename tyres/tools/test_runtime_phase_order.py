import sys
from pathlib import Path
import unittest
sys.path.insert(0,str(Path(__file__).resolve().parent))
from runtime_phase_order import PhaseOrder


class PhaseOrderTests(unittest.TestCase):
    def event(self,name,edge='enter',thread=1):return dict(phase=name,edge=edge,runtime='0x10000',thread=thread)
    def test_full_order_many_sectors(self):
        p=PhaseOrder();p.accept(self.event('caller'))
        for name in ('collision','sector','sector','contacts','gas','coupling','frame'):
            p.accept(self.event(name));p.accept(self.event(name,'leave'))
        p.accept(self.event('caller','leave'));self.assertTrue(p.done)

    def test_optional_collision_sectors(self):
        p=PhaseOrder();p.accept(self.event('caller'))
        for name in ('contacts','gas','coupling','frame'):
            p.accept(self.event(name));p.accept(self.event(name,'leave'))
        p.accept(self.event('caller','leave'));self.assertTrue(p.done)

    def test_reject_wrong_thread(self):
        p=PhaseOrder();p.accept(self.event('caller'))
        with self.assertRaises(ValueError):p.accept(self.event('contacts',thread=2))

    def test_reject_skipped_force_and_unbalanced_leave(self):
        p=PhaseOrder();p.accept(self.event('caller'))
        with self.assertRaises(ValueError):p.accept(self.event('gas'))
        with self.assertRaises(ValueError):p.accept(self.event('caller','leave'))


if __name__=='__main__':unittest.main()
