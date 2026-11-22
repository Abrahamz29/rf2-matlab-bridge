import unittest
from tyres.reconstruction.runtime_thermal_schedule import thermal_sector_schedule


class ScheduleTests(unittest.TestCase):
    cells=tuple(tuple((i*9+j)%72 for j in range(10)) for i in range(8))

    def test_2400hz_phase_crossing_and_wrap(self):
        first=thermal_sector_schedule(0,1/2400,self.cells)
        self.assertEqual(first['increment'],40960)
        self.assertEqual(first['selected_sectors'],())
        second=thermal_sector_schedule(first['final_phase'],1/2400,self.cells)
        self.assertEqual(second['selected_sectors'],(1,))
        self.assertEqual(second['affected_cells'],tuple(range(9,19)))
        wrapped=thermal_sector_schedule(0x7ffff,1/2400,self.cells)
        self.assertEqual(wrapped['selected_sectors'],(0,))
        after=thermal_sector_schedule(wrapped['final_phase'],0,self.cells)
        self.assertLess(after['final_phase'],0x80000)

    def test_exact_and_multiple_boundary_no_duplicate_sector(self):
        self.assertEqual(thermal_sector_schedule(0,1/1500,self.cells)['selected_sectors'],(1,))
        self.assertEqual(thermal_sector_schedule(0,2/1500,self.cells)['selected_sectors'],(1,2))

    def test_offline_domain_not_silently_clamped(self):
        with self.assertRaises(ValueError):thermal_sector_schedule(0,1,self.cells)
        with self.assertRaises(NotImplementedError):thermal_sector_schedule(0,0,self.cells,rounding_policy='floor')


if __name__=='__main__':unittest.main()
