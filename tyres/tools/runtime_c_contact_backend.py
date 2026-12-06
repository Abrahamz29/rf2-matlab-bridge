"""Runtime C primitives with prepared contact geometry and segment refitting."""
from contextlib import contextmanager
import hashlib
import json
from pathlib import Path

from runtime_c_contact_geometry import CContactGeometry
from runtime_c_patch_load import CRuntimePatchPrimitives
from runtime_c_segments import CCollisionPool, CSegmentCollision, CSegments


class CRuntimeContactPrimitives(CRuntimePatchPrimitives):
    segment_type = CSegments

    def __init__(self, dll):
        super().__init__(dll)
        manifest = json.loads(self.path.with_name('manifest.json').read_text())
        native = Path(__file__).parent / 'native'
        for name in self.segment_type.source_files:
            if manifest['sources'].get(name) != hashlib.sha256((native / name).read_bytes()).hexdigest():
                raise ValueError(f'Native segment build is stale: {name}')
        self.contact_geometry = CContactGeometry(dll)
        self.segment_geometry = None

    def bind_scene(self, scene):
        super().bind_scene(scene)
        self.segment_geometry = self.segment_type(self.lib, scene)

    @contextmanager
    def installed(self):
        try:
            with super().installed(), self.contact_geometry.installed():
                yield self
        finally:
            self.kernel_calls.update(self.contact_geometry.calls)
            if self.segment_geometry is not None:
                self.kernel_calls['segment_bvh_frames'] = self.segment_geometry.calls


class CRuntimeCollisionPrimitives(CRuntimeContactPrimitives):
    segment_type = CSegmentCollision

    @contextmanager
    def installed(self):
        try:
            with super().installed():
                yield self
        finally:
            if self.segment_geometry is not None:
                self.kernel_calls['collision_triangle_queries'] = self.segment_geometry.triangle_queries


class CRuntimePoolPrimitives(CRuntimeCollisionPrimitives):
    segment_type = CCollisionPool

    @contextmanager
    def installed(self):
        try:
            with super().installed():
                yield self
        finally:
            if self.segment_geometry is not None:
                self.kernel_calls['collision_pool_updates'] = self.segment_geometry.pool_updates


class CRuntimeThermalPrimitives(CRuntimePoolPrimitives):
    def __init__(self, dll):
        super().__init__(dll)
        from runtime_c_heat_wear import CHeatWear
        self.heat_wear = CHeatWear(dll)

    @contextmanager
    def installed(self):
        try:
            with super().installed(), self.heat_wear.installed():
                yield self
        finally:
            self.kernel_calls.update(self.heat_wear.calls)
