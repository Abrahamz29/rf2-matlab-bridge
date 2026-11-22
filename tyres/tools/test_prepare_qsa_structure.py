import hashlib
from pathlib import Path
import tempfile
import unittest
from prepare_qsa_structure import prepare


class PreparedStructureTests(unittest.TestCase):
    def test_r1_connectivity_and_strict_material_input(self):
        source=Path(__file__).resolve().parents[1]/'cache/tgm/BFGoodrich_g-ForceR1_205-50-R15x7__df045992c91e.tgm'
        if not source.exists():self.skipTest('Local R1 unavailable')
        original=source.read_bytes();result=prepare(source)
        self.assertEqual(result['source_sha256'],hashlib.sha256(original).hexdigest())
        self.assertEqual(result['dimensions'],dict(profile_nodes=69,sections=210,layers=2,state_nodes=28980,surface_quads_all_layers=28560,bulk_cells=14280,bulk_tetrahedra=142800))
        self.assertEqual(result['bulk_cell_nodes'][0],(0,1,69,70,138,139,207,208))
        self.assertEqual(result['bulk_cell_nodes'][-1],(28909,28910,28978,28979,67,68,136,137))
        self.assertEqual(result['profiles'][0]['inner'],(.07173,-.19012))
        self.assertTrue(result['profiles'][0]['override'])
        mesh=result['mesh']
        for index,node in enumerate(mesh):
            self.assertEqual(index,((node['section']*2+node['layer'])*69+node['profile']))
            for direction,other in enumerate(node['neighbors']):
                if other is not None:
                    self.assertEqual(mesh[other]['neighbors'][(direction+4)%8],index)
        self.assertEqual(len(result['material_regions']),9)
        self.assertEqual(source.read_bytes(),original)
        with tempfile.TemporaryDirectory() as directory:
            bad=Path(directory)/'bad.tgm'
            bad.write_bytes(original.replace(b'AnisoCarcassConductivityMult=(10.026,9.727,18.568)',
                                            b'AnisoCarcassConductivityMult=(10.026,9.727)',1))
            with self.assertRaises(ValueError):prepare(bad)


if __name__=='__main__':unittest.main()
