import unittest
from tyres.reconstruction.runtime_source_pressure import cubic_segment,pressure_table,pressure_power
from tyres.reconstruction.runtime_friction import pressure_factor


class SourcePressureTests(unittest.TestCase):
    def test_cubic_recovers_exact_polynomial(self):
        row=cubic_segment(0,4,3,1,10,10)
        self.assertEqual(row['coefficients'],(1.,2.,3.,4.))
        self.assertEqual(row['solver']['status'],0)

    def test_constant_table_and_rational_limit(self):
        report=pressure_table(10,0,0,(1.,)*8)
        self.assertTrue(all(abs(row[0])<1e-18 and abs(row[1])<1e-16 and abs(row[2])<1e-14 and row[3]==1 for row in report['coefficients']))
        self.assertEqual(report['tail']['branch'],'constant_limit')
        for load in (0,10,100):
            value=pressure_factor(effective_load=load,material_50=1,runtime_7c8=report['runtime_7c8'],
                runtime_7cc=report['runtime_7cc'],runtime_7d0=report['runtime_7d0'],coefficients=report['coefficients'])
            self.assertEqual(value.factor,1)

    def test_power_zero_and_trace(self):
        report=pressure_power(0,10,100,True)
        self.assertEqual(report['coefficients'],((0.,0.,0.,1.),)*7)
        self.assertEqual(len(report['segments']),7)
        self.assertEqual(report['normalization_scale'],1)


if __name__=='__main__':unittest.main()
