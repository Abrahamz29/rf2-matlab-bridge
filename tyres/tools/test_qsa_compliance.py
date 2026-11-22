from pathlib import Path
import sys
import unittest
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'reconstruction'))
from qsa_compliance import RingObservation,compliance_from_tests,pack_inverse_header


class ComplianceTests(unittest.TestCase):
    def test_assignments_and_native_symmetry(self):
        baseline=RingObservation((10,999,999),(20,999,999))
        fx=RingObservation((90,0,0),(180,0,0))
        tx=RingObservation((85,0,0),(120,0,0))
        fy=RingObservation((0,400,480),(0,560,640))
        ty=RingObservation((0,225,250),(0,275,300))
        original=[[99.]*6 for _ in range(6)]
        result=compliance_from_tests(original,2,baseline,fx,tx,fy,ty)
        self.assertEqual(result['test_force'],80)
        self.assertEqual(result['test_torque'],25)
        self.assertEqual(result['matrix'],[[1,99,99,2,99,99],
            [99,5,6,99,7,8],[99,-6,5,99,-8,7],
            [3,99,99,4,99,99],[99,9,10,99,11,12],[99,-10,9,99,-12,11]])
        self.assertEqual(original,[[99.]*6 for _ in range(6)])

    def test_header_offsets(self):
        matrix=[[6*r+c for c in range(6)] for r in range(6)]
        self.assertEqual(pack_inverse_header(matrix),[0,3,7,8,10,11,18,21,25,26,28,29])


if __name__=='__main__':unittest.main()
