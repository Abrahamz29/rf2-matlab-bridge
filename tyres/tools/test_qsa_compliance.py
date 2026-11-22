from pathlib import Path
import sys
import unittest
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'reconstruction'))
from qsa_compliance import RingObservation,compliance_from_tests,pack_inverse_header,invert_compliance,inverse_entries_from_header,initial_compliance,structural_reduction_history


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

    def test_six_solves_and_partial_header(self):
        matrix=[[0.,2,0,0,0,1],[5,1,1,0,0,0],[0,3,8,1,0,0],
                [0,0,2,9,1,0],[1,0,0,3,10,1],[0,1,0,0,2,11]]
        result=invert_compliance(matrix)
        self.assertEqual(result['status'],'solved')
        self.assertEqual(len(result['solves']),6)
        self.assertLess(result['diagnostic_max_identity_residual'],1e-14)
        recovered=inverse_entries_from_header([0.]*12+result['header12_23'])
        self.assertEqual(sum(x is None for row in recovered for x in row),24)
        for r,row in enumerate(recovered):
            for c,value in enumerate(row):
                if value is not None:self.assertEqual(value,result['inverse'][r][c])
        self.assertNotAlmostEqual(result['inverse'][0][3],result['inverse'][3][0])

    def test_singular_returns_no_manufactured_inverse(self):
        result=invert_compliance([[0.]*6 for _ in range(6)])
        self.assertEqual(result['status'],'singular')
        self.assertIsNone(result['inverse'])
        self.assertIsNone(result['header12_23'])

    def test_native_identity_intermediate_stages(self):
        zero=RingObservation((0,0,0),(0,0,0))
        observations=[zero,RingObservation((80,0,0),(0,0,0)),
                      RingObservation((0,0,0),(50,0,0)),
                      RingObservation((0,120,0),(0,0,0)),
                      RingObservation((0,0,0),(0,62.5,0))]
        history=structural_reduction_history(1,observations)
        self.assertEqual(initial_compliance(),[[float(i==j) for j in range(6)] for i in range(6)])
        self.assertEqual([history[0]['matrix'][i][i] for i in range(6)],[2,1,1,1,1,1])
        self.assertEqual([history[-1]['matrix'][i][i] for i in range(6)],[2,3,3,4,5,5])
        for step in history:
            self.assertEqual(step['reduction']['status'],'solved')
            self.assertEqual(len(step['reduction']['solves']),6)


if __name__=='__main__':unittest.main()
