import json
import math
from pathlib import Path
import unittest
from tyres.reconstruction.qsa_preparation import (plane_coefficient,bulk_pair,source_plane_coefficients,
                                                  source_anchor_stiffness,source_bulk_groups,source_link_transition)
from tyres.reconstruction.qsa_material import native_material_table,MaterialTable
from tyres.reconstruction.tgm_input import load_tgm
from tyres.reconstruction.qsa_geometry import geometry_from_tgm
from tyres.reconstruction.qsa_initialization import build_mesh

ROOT=Path(__file__).resolve().parents[2]
SOURCE=ROOT/'tyres/cache/tgm/BFGoodrich_g-ForceR1_205-50-R15x7__df045992c91e.tgm'
SNAPSHOT=ROOT/'tyres/output/reconstruction/r1-native-qsa-plane-20261122/qsa-snapshot.json'


class PreparationTests(unittest.TestCase):
    @unittest.skipUnless(SOURCE.exists(),'Local R1 source unavailable')
    def test_source_asymmetric_link_transition(self):
        transition=source_link_transition(load_tgm(SOURCE))
        self.assertEqual(transition.compression_fraction,-.0018)
        self.assertEqual(transition.tension_fraction,.0003)
        self.assertEqual(transition.blend,.8571428571428571)
        # At zero extension both quadratic branches must have the same tangent.
        from tyres.reconstruction.qsa_links import axial_force
        slopes=[]
        for extension in (-1e-12,1e-12):
            slopes.append(axial_force(extension,1.,100.,40.,transition.tension_fraction,
                                      transition.compression_fraction,transition.blend)/extension)
        self.assertAlmostEqual(slopes[0],slopes[1],places=6)

    def test_planar_stencil_and_explicit_prior(self):
        neighbors=((1,0,0),(1,1,0),(0,1,0),(-1,1,0),(-1,0,0),(-1,-1,0),(0,-1,0),(1,-1,0))
        r=plane_coefficient((0,0,0),neighbors,.5,120)
        self.assertEqual(r.cross_norm_terms,(1.,)*12)
        self.assertEqual(r.cross_norm_sum,12)
        self.assertEqual(r.stiffness,240)
        unchanged=plane_coefficient((0,0,0),neighbors,0,None,prior=123)
        self.assertFalse(unchanged.updated);self.assertEqual(unchanged.stiffness,123)
        with self.assertRaises(ValueError):plane_coefficient((0,0,0),neighbors,0,None)
        missing=plane_coefficient((0,0,0),(None,)*8,.5,120)
        self.assertEqual(missing.stiffness,0)

    def test_native_extrapolation_retains_general_clamp(self):
        rows=((273.15,100,200,.3,1,100,1),(373.15,90,100,.4,1,100,1))
        self.assertEqual(MaterialTable(rows).sample(250).values[0],100)
        sample=native_material_table(rows).sample(250)
        self.assertLess(sample.fraction,0)
        self.assertEqual(sample.values[0],100+((250-273.15)/(373.15-273.15))*(-10))

    def test_bulk_pair_temperature_scale_and_zero_density(self):
        ra=(8,100,.2,1,1,1);rb=(8,200,.4,1,1,1)
        a=(1,80,.1,1,1,1);b=(1,120,.3,1,1,1)
        pair=bulk_pair(ra,rb,a,b)
        self.assertEqual(pair.thermal_scale,2)
        self.assertEqual((pair.young_modulus,pair.poisson_ratio),(100,.2))
        self.assertEqual(bulk_pair(ra,rb,(0,*a[1:]),(0,*b[1:])).thermal_scale,1)
        with self.assertRaises(ValueError):bulk_pair(ra,rb,(-1,*a[1:]),(-1,*b[1:]))

    @unittest.skipUnless(SOURCE.exists() and SNAPSHOT.exists(),'Native R1 plane snapshot unavailable')
    def test_all_native_r1_plane_coefficients_exact(self):
        model=load_tgm(SOURCE).require_valid();native=json.loads(SNAPSHOT.read_text())
        self.assertEqual(model.sha256,native['tgm_sha256'])
        result=source_plane_coefficients(model,[row['position'] for row in native['states']],
                  temperature=native['settings_f64']['0x60'],sections=native['sections'],layers=native['layers'])
        self.assertEqual(tuple(r.stiffness for r in result),tuple(p['plane_stiffness_2c8'] for p in native['profile']))
        self.assertEqual(source_anchor_stiffness(model),tuple(p['c0_c8'][1] for p in native['profile']))
        geometry=geometry_from_tgm(model)
        source=build_mesh([g.inner for g in geometry],[g.outer for g in geometry],section_count=native['sections'],layer_count=native['layers'])
        regenerated=source_plane_coefficients(model,[p.position for p in source],temperature=298.15,sections=native['sections'],layers=native['layers'])
        self.assertEqual(tuple(r.stiffness for r in regenerated),tuple(p['plane_stiffness_2c8'] for p in native['profile']))

    @unittest.skipUnless(SOURCE.exists(),'Local R1 source unavailable')
    def test_source_bulk_current_temperature_preparation(self):
        model=load_tgm(SOURCE).require_valid();g=geometry_from_tgm(model)
        p=tuple(node.position for node in build_mesh([v.inner for v in g],[v.outer for v in g],section_count=4,layer_count=2))
        groups,pairs=source_bulk_groups(model,p,temperature=250,sections=4,layers=2)
        self.assertEqual(sum(map(len,groups)),4*68)
        self.assertTrue(all(pair.thermal_scale<1 for pair in pairs))
        for group in groups:
            for cell in group:self.assertEqual(cell.thermal_scale,pairs[cell.nodes[0]%69].thermal_scale)


if __name__=='__main__':unittest.main()
