"""Source-only stored-index resolution without changing capture admission."""
import struct
import sys
from pathlib import Path
import unittest

ROOT=Path(__file__).resolve().parents[2]
sys.path[:0]=[str(ROOT),str(ROOT/'tyres/tools')]
from runtime_r1_engine_v4 import from_tgm
from rf2_runtime_contact_snapshot import read_runtime_friction_cache

class SourceCacheResolution(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.scene,cls.state=from_tgm(ROOT/'tyres/cache/tgm/BFGoodrich_g-ForceR1_205-50-R15x7__df045992c91e.tgm')

    def fixture(self,count,stored,*,primitive_match=True):
        scene=self.scene.force
        header=bytearray(self.state.header)
        struct.pack_into('<H',header,0xdd2,count)
        primitive=next(iter(scene.primitives))
        records=bytearray(4*0x60)
        for index in (0,1):
            struct.pack_into('<2Q',records,index*0x60,primitive,scene.material_base)
            struct.pack_into('<3Q',records,index*0x60+0x18,*([scene.default_rgba_address]*3))
        ranges=[(scene.runtime_address,bytes(header)),(scene.cache_permutation_address,struct.pack('<4H',0,1,2,3)),
                (scene.cache_allocation_address,bytes(records))]
        ranges.extend((address,data) for _,address,data in scene.static_ranges)
        def read(address,size,label):
            for base,data in ranges:
                if base<=address and address+size<=base+len(data):
                    return data[address-base:address-base+size]
            raise ValueError(('out of supplied source memory',hex(address),size,label))
        contact=dict(cache_index_62=stored,primitive_pointer=hex(primitive if primitive_match else primitive+24),
            pool_index=0,active_index=0,temperature_20=298.15,degradation_coordinate_f0=0.,
            wear_grip_f8=1.,log_coordinate_100=0.,micro_history_b8=(0.,0.),history_velocity=((0.,0.),(0.,0.)))
        return read,scene.runtime_address,[contact]

    def test_inactive_matching_stored_record_does_not_expand_active_prefix(self):
        args=self.fixture(1,1)
        result=read_runtime_friction_cache(*args,source_stored_cache=True)
        self.assertEqual(result['active_count'],1)
        self.assertEqual(result['active_indices'],(0,))
        self.assertEqual(result['contact_associations'][0]['resolved_cache_index'],1)
        self.assertEqual(set(result['records']),{0,1})
        captured=read_runtime_friction_cache(*args)
        self.assertEqual(captured['contact_associations'][0]['resolved_cache_index'],0)

    def test_ordered_fallback_only_active_records_and_capture_guard_unchanged(self):
        args=self.fixture(2,2)
        result=read_runtime_friction_cache(*args,source_stored_cache=True)
        self.assertEqual(result['contact_associations'][0]['resolved_cache_index'],0)
        with self.assertRaisesRegex(ValueError,'Ambiguous duplicate'):
            read_runtime_friction_cache(*args)

    def test_no_active_fallback_to_unrelated_stale_record(self):
        args=self.fixture(0,2)
        result=read_runtime_friction_cache(*args,source_stored_cache=True)
        self.assertIsNone(result['contact_associations'][0]['resolved_cache_index'])
        self.assertEqual(result['active_indices'],())
        self.assertEqual(result['records'],{})

if __name__=='__main__':
    unittest.main()
