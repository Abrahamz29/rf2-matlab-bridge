from pathlib import Path
import sys
import unittest
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'reconstruction'))
from qsa_volume import fit_patch_volume,solve_cubic_rows,VolumeCase,lookup_volume_coefficients,sum_contact_normal_force,patch_r_from_test_records


class VolumeTests(unittest.TestCase):
    def test_native_four_sample_selection(self):
        samples=[(float(i),2+3*i+4*i*i+5*i*i*i) for i in range(10)]
        for i in (1,3,5,7,8):samples[i]=(i,-999)
        result=fit_patch_volume(samples)
        for actual,expected in zip(result['patch_r10_13'],(2,3,4,5)):self.assertAlmostEqual(actual,expected)
        self.assertEqual(result['sample_indices'],(0,2,4,6))

    def test_singular_retains_quadratic_fallback(self):
        samples=[(0.,2.)]*9+[(3.,20.)]
        result=fit_patch_volume(samples)
        self.assertEqual(result['solve'].status,-1)
        self.assertEqual(result['patch_r10_13'],(2.,0.,2.,0.))

    def test_second_pivot_tie_prefers_last_candidate(self):
        result=solve_cubic_rows([(1,0,0,0,1),(0,1,0,1,2),(0,2,1,0,3),(0,-2,0,1,4)])
        self.assertEqual(result.pivot_rows[:2],(0,3))

    def test_additive_case_blend_normalization(self):
        base=VolumeCase(100,300,0,(10,1,2,3))
        cases=[base,VolumeCase(50,300,0,(8,0,1,2)),VolumeCase(200,300,0,(12,3,4,5)),
               VolumeCase(100,250,0,(9,0,1,2)),VolumeCase(100,400,0,(14,5,6,7)),
               VolumeCase(100,300,-10,(9,0,1,2)),VolumeCase(100,300,10,(16,7,8,9))]
        result=lookup_volume_coefficients(cases,(150,350,5),32)
        self.assertEqual(result['blended'],(16,7,8,9))
        self.assertEqual(result['header8_11'],(32,14,16,18))
        self.assertEqual([step['case_index'] for step in result['steps']],[2,4,6])
        self.assertEqual(sum_contact_normal_force([1e16,1,-1e16]),0)

    def test_patch_r_midpoint_correction_and_volume_fit(self):
        first=list(float(i) for i in range(16));last=list(first)
        first[0]=10.;first[6]=20.;last[0]=16.;last[6]=26.
        samples=[(float(i),1+2*i+3*i*i+4*i*i*i) for i in range(10)]
        result=patch_r_from_test_records(first,last,[1.,3.,5.,7.],[4.,6.,8.,10.],samples)
        self.assertEqual(result['center_pair_indices'],(1,2))
        self.assertEqual((result['middle_x0'],result['middle_x9'],result['middle_delta']),(4.,7.,3.))
        self.assertTrue(result['linear_correction_applied'])
        self.assertEqual(result['patch_r16'][:1],(2.,))
        self.assertEqual(result['patch_r16'][6],12.)
        for actual,expected in zip(result['patch_r16'][10:14],(1.,2.,3.,4.)):self.assertAlmostEqual(actual,expected)
        self.assertEqual(result['patch_r16'][14:],(2.,2.))
        self.assertEqual(result['patch_r16'][1:6],tuple(first[1:6]))

    def test_patch_r_nonpositive_midpoint_delta_keeps_copied_fields(self):
        first=tuple(float(i) for i in range(16));last=tuple(float(i+100) for i in range(16))
        samples=[(0.,2.)]*9+[(3.,20.)]
        result=patch_r_from_test_records(first,last,[5.,8.,10.],[4.,7.,9.],samples)
        self.assertEqual(result['center_pair_indices'],(1,1))
        self.assertFalse(result['linear_correction_applied'])
        self.assertEqual(result['patch_r16'][:10],first[:10])
        self.assertEqual(result['patch_r16'][14:],first[14:])
        self.assertEqual(result['patch_r16'][10:14],(2.,0.,2.,0.))


if __name__=='__main__':unittest.main()
