import random,unittest
from pathlib import Path
from dataclasses import replace
from tyres.reconstruction.qsa_bulk import initialize_hex,hex_force_step,update_hex_rotations
from tyres.reconstruction.native_bulk import NativeHexForce
DLL=Path(__file__).resolve().parents[1]/'output/reconstruction/native/rf2_bulk.dll'
@unittest.skipUnless(DLL.exists(),'Local compiled bulk helper not built')
class NativeBulkTests(unittest.TestCase):
    def test_stale_source_rejected_before_loading(self):
        import json,tempfile,shutil
        from unittest.mock import patch
        with tempfile.TemporaryDirectory() as folder:
            target=Path(folder)/'bulk.dll';shutil.copyfile(DLL,target)
            report=json.loads(DLL.with_suffix('.build.json').read_text());report['source_sha256']='0'*64
            target.with_suffix('.build.json').write_text(json.dumps(report))
            with patch('tyres.reconstruction.native_bulk.ctypes.CDLL') as loader:
                with self.assertRaisesRegex(ValueError,'source'):NativeHexForce(target)
                loader.assert_not_called()
    def test_complete_small_mesh_steps_exact(self):
        from tyres.tools import test_qsa_step as fixtures
        from tyres.reconstruction.qsa_step import GasSettings,nonaxisymmetric_step
        state,inputs=fixtures.StepTests().fixture();native=NativeHexForce(DLL)
        for counter in (0xffffffff,0,31):
            original=replace(state,step_counter=counter)
            kw=dict(gas=GasSettings(True,12.,0.,0.,0.),step_factor=.13,time_scale=1e-6,auto_damping=True)
            a=nonaxisymmetric_step(original,assembly_inputs=inputs,**kw)
            b=nonaxisymmetric_step(original,assembly_inputs={**inputs,'bulk_force_kernel':native},**kw)
            self.assertEqual(a,b)
    def test_random_deformed_hexes_exact(self):
        native=NativeHexForce(DLL,cache_limit=2);rng=random.Random(718)
        ref=((0.,0.,0.),(1.,0.,0.),(0.,1.,0.),(1.,1.,0.),(0.,0.,1.),(1.,0.,1.),(0.,1.,1.),(1.,1.,1.))
        records=initialize_hex(ref,1.7e6,.3)
        for _ in range(100):
            p=tuple(tuple(x+rng.uniform(-.03,.03) for x in row) for row in ref)
            old=tuple(tuple(rng.uniform(-20.,20.) for _ in range(3)) for _ in range(8))
            rotation=update_hex_rotations(p,records)
            for scale in (1.,.999,1.01):
                self.assertEqual(native(p,ref,scale,rotation,old),hex_force_step(p,ref,scale,rotation,old))
        self.assertLessEqual(len(native.cache),2)
    def test_nonfinite_and_shape_rejected(self):
        native=NativeHexForce(DLL)
        with self.assertRaises(ValueError):native(((0.,0.,0.),)*7,(),1.,())
        with self.assertRaises(ValueError):native(((float('nan'),0.,0.),)*8,(),1.,())
if __name__=='__main__':unittest.main()
