"""Opt-in single-call sector orchestration over the actual byte-state buffers."""
from contextlib import contextmanager
import ctypes as ct
import hashlib
import json
from pathlib import Path

D = ct.c_double
U = ct.c_uint32
B = ct.c_ubyte
KEYS = ('0', '20', '28', '48', '68', '98', 'f8', '100', '108', '120', '128', '130', '138',
        '140', '148', '160', '168', '170', '178', '1a0', '1a8', '1b0', 'a0', 'a8', 'b0')
HEADER = 0x1408
POOL = 504 * 0x108
SIDE = 72 * 0x60


class Input(ct.Structure):
    _fields_ = [('material', (D * 25) * 9), ('angle', (D * 2) * 72)] + [
        (name, D) for name in ('dt', 'gas_temperature', 'gas_amount', 'gas_cp', 'gas_factor')]


class Output(ct.Structure):
    _fields_ = [('header', B * HEADER), ('pool', B * POOL), ('left', B * SIDE),
        ('right', B * SIDE), ('gas_temperature', D), ('initial_phase', U), ('increment', U),
        ('final_phase', U), ('selected_count', U), ('selected', U * 8), ('affected_count', U),
        ('affected', U * 72)]


class CSectorFrame:
    def __init__(self, dll):
        self.path = Path(dll).resolve(strict=True)
        manifest = json.loads(self.path.with_name('manifest.json').read_text())
        if manifest['artifacts'].get(self.path.name) != hashlib.sha256(self.path.read_bytes()).hexdigest():
            raise ValueError('Sector DLL artifact differs from its manifest')
        native = Path(__file__).parent / 'native'
        for name in ('rf2_runtime_sector_frame.c', 'rf2_runtime_sector_frame.h'):
            if manifest['sources'].get(name) != hashlib.sha256((native / name).read_bytes()).hexdigest():
                raise ValueError(f'Sector DLL source is stale: {name}')
        self.lib = ct.CDLL(str(self.path))
        self.call = self.lib.rf2_rt_sector_frame
        self.call.argtypes = [ct.POINTER(Input), *([ct.c_void_p] * 5), ct.POINTER(Output)]
        self.call.restype = ct.c_int
        self.power = self.lib.rf2_rt_sector_power
        self.power.argtypes = [D, D, ct.POINTER(D)]
        self.power.restype = ct.c_int
        self.inputs = {}
        self.calls = 0
        self.sectors = 0

    def bind_scene(self, scene):
        params = Input()
        for index, material in enumerate(scene.materials):
            params.material[index][:] = tuple(material[key] for key in KEYS)
        for index, pair in enumerate(scene.angles):
            params.angle[index][:] = pair
        params.dt = scene.force.dt
        params.gas_factor = scene.gas_factor
        self.inputs[id(scene)] = (scene, params)
        return params

    def frame(self, scene, header, pool, sides, prior_header, gas):
        left, right = sides['left'], sides['right']
        sizes = (len(header), len(pool), len(left), len(right), len(prior_header))
        if sizes != (HEADER, POOL, SIDE, SIDE, HEADER):
            raise ValueError('Complete runtime header, pool and side buffers required')
        cached = self.inputs.get(id(scene))
        params = self.bind_scene(scene) if cached is None else cached[1]
        params.gas_temperature = gas.temperature_k
        params.gas_amount = gas.amount_mol
        params.gas_cp = scene.cp.evaluate(gas.temperature_k)
        out = Output()
        status = self.call(ct.byref(params), bytes(header), pool, left, right, prior_header, ct.byref(out))
        if status:
            raise ValueError(f'C sector frame rejected state: {status}')
        header[:] = bytes(out.header)
        self.calls += 1
        self.sectors += out.selected_count
        schedule = dict(initial_phase=out.initial_phase, increment=out.increment, final_phase=out.final_phase,
                        selected_sectors=tuple(out.selected[:out.selected_count]),
                        affected_cells=tuple(out.affected[:out.affected_count]),
                        limitation='Selection only; 98d510 sector heat update is not emulated')
        return bytes(out.pool), dict(left=bytes(out.left), right=bytes(out.right)), out.gas_temperature, schedule

    @contextmanager
    def installed(self):
        """Use the frame in a diagnostic run with an existing adapter."""
        import runtime_r1_engine
        from unittest.mock import patch
        with patch.object(runtime_r1_engine, '_sector', self.frame):
            yield self
