import unittest
from pathlib import Path
from tyres.tools.qsa_fx_capture_validation import expected_signatures,validate_code_windows,validate_lookup_record

class FxValidationTests(unittest.TestCase):
    def test_actual_retained_signatures_and_tamper(self):
        p=Path(__file__).resolve().parents[1]/'output/reconstruction/modmode-runtime/loaded-text.bin'
        expected=expected_signatures(p)
        observed={k:bytes.fromhex(v['hex']) for k,v in expected.items()}
        self.assertTrue(validate_code_windows(observed,expected))
        observed['entry']=b'\x00'*16
        with self.assertRaises(ValueError):validate_code_windows(observed,expected)

    def test_grid_pointer_and_ranges(self):
        stride=(69+6)*32
        args=dict(allocation_start=0x100000,allocation_end=0x100000+2*3*4*stride,
                  nodes=69,counts=(2,3,4),indices=(1,2,3),record_pointer=0x100000+23*stride,
                  record_double_offset=23*stride//8)
        result=validate_lookup_record(**args)
        self.assertEqual(result['record_index'],23)
        self.assertEqual(result['inverse_header_range'],(args['record_pointer']+96,96))
        for change in ({'indices':(2,0,0)},{'record_pointer':args['record_pointer']+8},
                       {'record_double_offset':0},{'allocation_end':args['allocation_end']+8},
                       {'nodes':True}):
            with self.assertRaises(ValueError):validate_lookup_record(**(args|change))



class FxEventAlgebraTests(unittest.TestCase):
    def fixture(self):
        from tyres.reconstruction.qsa_compliance import initial_compliance,invert_compliance
        names=['entry','completion_passed','fx_center_returned','fx_rotation_returned','fx_matrix_written']+['solve_returned']*6+['header_written']
        events=[dict(name=n,invocation=7,thread=9,qsa=0x200000,test_id=1) for n in names]
        for col,e in enumerate(events[5:11]):e.update(column=col,status=0)
        before=[0.]*24;before[3]=10.;before[4]=20.
        matrix=initial_compliance();matrix[0][0]=2.;matrix[0][3]=3.
        after=before[:12]+invert_compliance(matrix)['header12_23']
        return dict(events=events,total_mass=2.,baseline_header=before,center=(170.,0.,0.),
                    rotation=(260.,0.,0.),matrix=[v for row in matrix for v in row],final_header=after)

    def test_exact_intermediate_and_signed_zero(self):
        from tyres.tools.qsa_fx_capture_validation import compare_fx_algebra
        args=self.fixture()
        self.assertTrue(compare_fx_algebra(**args)['exact'])
        args['matrix'][1]=-0.0
        self.assertEqual(compare_fx_algebra(**args)['matrix_mismatch_indices'],[1])
        args['final_header'][8]=1.
        self.assertEqual(compare_fx_algebra(**args)['unchanged_header_mismatch_indices'],[8])

    def test_epoch_and_solver_failure_rejected(self):
        from tyres.tools.qsa_fx_capture_validation import validate_fx_events
        import copy
        events=self.fixture()['events']
        for key,value,index in [('thread',10,3),('test_id',2,4),('column',0,6),('status',1,5)]:
            changed=copy.deepcopy(events);changed[index][key]=value
            with self.assertRaises(ValueError):validate_fx_events(changed)
        with self.assertRaises(ValueError):validate_fx_events(events[:-1])

    def test_singular_is_not_a_valid_inverse(self):
        from tyres.tools.qsa_fx_capture_validation import compare_fx_algebra
        args=self.fixture();args['center']=(10.,0.,0.);args['matrix'][0]=0.
        result=compare_fx_algebra(**args)
        self.assertFalse(result['exact']);self.assertEqual(result['reduction_status'],'singular')
        self.assertIsNone(result['inverse_header_mismatch_indices'])

if __name__=='__main__':unittest.main()
