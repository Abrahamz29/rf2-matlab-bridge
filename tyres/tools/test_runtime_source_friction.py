from dataclasses import replace
from pathlib import Path
import unittest
from tyres.reconstruction.tgm_input import load_tgm
from tyres.reconstruction.runtime_source_friction import source_friction_inputs, resolve_base_coefficients, construct_curve, source_adhesion_material
from tyres.reconstruction.runtime_friction import prepared_curve
from tyres.reconstruction.runtime_logspeed import log_speed_coordinate

R1=Path(__file__).resolve().parents[1]/'cache/tgm/BFGoodrich_g-ForceR1_205-50-R15x7__df045992c91e.tgm'


class SourceFrictionTests(unittest.TestCase):
    def test_adhesion_source_material_intermediates(self):
        report={'curve_blocks':{'838':construct_curve((0,1,2,4,4,2)), '898':construct_curve((0,1,2,2,4,1))}}
        result=source_adhesion_material(report,material_area=.25,static_diffusive_adhesion=(99,8,.5),sliding_diffusive_adhesion=(77,4,.25))
        self.assertEqual(result['fields'],{'1b8':-1.,'1c0':-.25,'1c8':-.75,'1d0':-.125})
        self.assertEqual(result['split_curve_values'],(4,2))

    def test_curve_constructor_and_endpoints(self):
        block=construct_curve((0,1,2,5,4,2))
        self.assertEqual(block,(2,0,1,3,-1,4,2,2.25,.75))
        for x,y in ((-1,1),(0,1),(2,5),(4,2),(5,2)):
            self.assertEqual(prepared_curve(block,x).value,y)
        self.assertEqual(construct_curve((2,1,2,5,2,3)),(2,2,1,0,0,2,3,0,0))
        with self.assertRaises(ValueError):construct_curve((0,1,float('nan'),5,4,2))

    def test_base_coefficient_fallback_explicit(self):
        source={'StaticBaseCoefficient':(0,), 'SlidingBaseCoefficient':(1.2,)}
        with self.assertRaises(ValueError):
            resolve_base_coefficients(source)
        result=resolve_base_coefficients(source,initializer_static=.9)
        self.assertEqual(result['738'],{'value':.9,'source':'initializer_argument'})
        self.assertEqual(result['740'],{'value':1.2,'source':'SlidingBaseCoefficient'})

    def test_r1_wlf_direct_log_speed_connection(self):
        report=source_friction_inputs(load_tgm(R1))
        self.assertEqual(report['runtime_fields'], {'7d8':.1,'800':288.15,'808':-8.86,'810':101.5})
        output=log_speed_coordinate(1,0,contact_temperature=288.15,terrain_temperature=288.15,
                                    **report['log_speed_kwargs'])
        self.assertEqual(output.shift,0)
        self.assertEqual(len(report['explicit_curves']),4)
        for offset,block in report['curve_blocks'].items():
            scale=2.358 if offset=='838' else 1.575
            raw=report['unscaled_curve_blocks'][offset]
            self.assertEqual(block,tuple(scale*v if i in (2,3,4,6,7,8) else v for i,v in enumerate(raw)))

    def test_constructor_wlf_defaults(self):
        model=load_tgm(R1)
        sections=tuple(replace(s,assignments=tuple(a for a in s.assignments if a.key not in ('WLFParameters','TerrainWeightOnContactTemperature')))
                       for s in model.sections)
        report=source_friction_inputs(replace(model,sections=sections))
        self.assertEqual(report['source']['WLFParameters'],(243.14999999999998,50,-8.86,51.5))
        self.assertEqual(report['log_speed_kwargs']['reference_temperature'],293.15)

    def test_curve_coordinates_convert_once(self):
        model=load_tgm(R1)
        report=source_friction_inputs(model)
        raw=report['explicit_curves']['SlidingAdhesionCurve']
        converted=report['curve_constructor_inputs']['SlidingAdhesionCurve']
        self.assertEqual(converted,tuple(v*2.302585092994046 if i%2==0 else v for i,v in enumerate(raw)))
        self.assertEqual(report['curve_constructor_inputs']['StaticCurve'],report['explicit_curves']['StaticCurve'])
        sections=tuple(replace(s,assignments=tuple(a for a in s.assignments if a.key!='SlidingAdhesionCurve')) for s in model.sections)
        default=source_friction_inputs(replace(model,sections=sections))['curve_constructor_inputs']['SlidingAdhesionCurve']
        self.assertEqual(default[0].hex(),'-0x1.52f0c64aa21d9p+4')


if __name__=='__main__':unittest.main()
