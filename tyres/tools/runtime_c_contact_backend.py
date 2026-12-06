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


class CRuntimeSectorPrimitives(CRuntimePoolPrimitives):
    def __init__(self, dll):
        super().__init__(dll)
        from runtime_c_sector_frame import CSectorFrame
        self.sector = CSectorFrame(dll)
        self.sector_frame = self.sector.frame

    def bind_scene(self, scene):
        super().bind_scene(scene)
        self.sector.bind_scene(scene)

    @contextmanager
    def installed(self):
        try:
            with super().installed():
                yield self
        finally:
            self.kernel_calls['sector_frames'] = self.sector.calls
            self.kernel_calls['sectors_updated'] = self.sector.sectors


class CRuntimeForcePrimitives(CRuntimeSectorPrimitives):
    def __init__(self, dll):
        super().__init__(dll)
        from runtime_c_force_phase import CForcePhase
        self.force_engine = CForcePhase(dll)
        self.force_phase = self.force_engine.advance

    def bind_scene(self, scene, initial_header=None):
        super().bind_scene(scene)
        if initial_header is not None:
            self.force_engine.bind_scene(scene, initial_header)

    @contextmanager
    def installed(self):
        try:
            with super().installed():
                yield self
        finally:
            self.kernel_calls['force_frames'] = self.force_engine.frames
            self.kernel_calls['force_contacts'] = self.force_engine.contacts


class CRuntimeFrictionPrimitives(CRuntimePoolPrimitives):
    def __init__(self, dll):
        super().__init__(dll)
        from tyres.reconstruction.native_friction_prepare import NativeFrictionPreparation
        self.friction_preparation = NativeFrictionPreparation(dll)

    @contextmanager
    def installed(self):
        from unittest.mock import patch
        from tyres.reconstruction import runtime_bristle_inputs, runtime_first_bristle
        with super().installed(), patch.object(runtime_first_bristle, 'log_speed_coordinate',
                self.friction_preparation.log_speed_coordinate), patch.object(
                runtime_bristle_inputs, 'pressure_factor', self.friction_preparation.pressure_factor):
            yield self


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
