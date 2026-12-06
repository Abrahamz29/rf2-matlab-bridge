"""One-time R1 force binding smoke: actual C ABI, source tables and no step solve."""
import argparse
import ctypes as ct
import hashlib
import json
import os
from pathlib import Path
import struct
import subprocess
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

from runtime_c_force_config import (ForceShared, ForceMaterial, ForceCachePrimitive,
    ForceTerrainMaterial, ForcePhaseConfig, prepare_force_config, THERMAL_OFFSETS)
from runtime_r1_engine_v4 import from_tgm
from tyres.reconstruction.runtime_contact_geometry import geometry_sample_pairs
from tyres.reconstruction.runtime_source_friction import source_adhesion_material


def sha(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def equal(actual, expected, kind='d'):
    actual, expected = tuple(actual), tuple(expected)
    assert len(actual) == len(expected)
    assert struct.pack('<'+str(len(actual))+kind, *actual) == struct.pack('<'+str(len(expected))+kind, *expected)


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('--tgm', type=Path, required=True)
    p.add_argument('--compiler', type=Path, required=True)
    p.add_argument('--out', type=Path, required=True)
    a = p.parse_args()
    a.out.mkdir(parents=True, exist_ok=False)
    native = Path(__file__).resolve().parent / 'native'
    pairs = ((ForceShared, 'rf2_fc_shared'), (ForceMaterial, 'rf2_fc_material'),
             (ForceCachePrimitive, 'rf2_force_cache_primitive'),
             (ForceTerrainMaterial, 'rf2_force_terrain_material'), (ForcePhaseConfig, 'rf2_force_phase_config'))
    code = ['#include <stdio.h>', '#include <stddef.h>', '#include "rf2_runtime_force_phase.h"', 'int main(void) {']
    for python, c_name in pairs:
        code.append(f'printf("{c_name} size %llu\\n", (unsigned long long)sizeof({c_name}));')
        for field, _ in python._fields_:
            code.append(f'printf("{c_name} {field} %llu\\n", (unsigned long long)offsetof({c_name}, {field}));')
    code.append('return 0;}')
    source = a.out / 'layout.c'
    source.write_text('\n'.join(code)+'\n')
    exe = (a.out / 'layout.exe').resolve()
    compiler = a.compiler.resolve(strict=True)
    env = os.environ.copy()
    env['PATH'] = str(compiler.parent) + os.pathsep + env.get('PATH', '')
    subprocess.run([str(compiler), '-std=c11', '-O2', '-Wall', '-Wextra', '-Werror',
                    '-I', str(native), str(source), '-o', str(exe)], env=env, check=True)
    result = subprocess.run([str(exe)], env=env, check=True, text=True, capture_output=True)
    layouts = {}
    for line in result.stdout.splitlines():
        name, field, value = line.split()
        layouts.setdefault(name, {})[field] = int(value)
    for python, c_name in pairs:
        assert layouts[c_name]['size'] == ct.sizeof(python)
        for field, _ in python._fields_:
            assert layouts[c_name][field] == getattr(python, field).offset
    scene, state = from_tgm(a.tgm)
    config = prepare_force_config(scene, state.header)
    inputs = scene.force.material_inputs
    for cell in range(72):
        for index, pair in enumerate(geometry_sample_pairs(cell)):
            equal(config.geometry_pairs[cell][index], pair)
    for m in range(7):
        equal(config.patch_tables[m], scene.force.patch_material_tables.rows[m], 'f')
        assert not config.material[m].patch_table
        descriptor = inputs['areas']['descriptors'][m]
        fields = inputs['source_thermal']['materials'][m+1]['fields']
        for index, key in enumerate(THERMAL_OFFSETS):
            if '0x'+key in fields:
                equal([config.material[m].thermal[index]], [fields['0x'+key]])
        adhesion = source_adhesion_material(inputs['friction_source'], material_area=descriptor['trace']['area'],
            static_diffusive_adhesion=inputs['friction_source']['source']['StaticDiffusiveAdhesion'],
            sliding_diffusive_adhesion=inputs['friction_source']['source']['SlidingDiffusiveAdhesion'])['fields']
        equal(config.material[m].adhesion, [adhesion[key] for key in ('1b8', '1c0', '1c8', '1d0')])
    equal(config.shared.log_table, scene.log_speed_table, 'f')
    equal(config.shared.pressure_coefficients, [x for row in inputs['pressure']['coefficients'] for x in row], 'f')
    equal(config.shared.degradation, struct.unpack_from('<32d', state.header, 0xb68))
    assert bytes(prepare_force_config(scene, state.header)) == bytes(config)
    wrong = bytearray(state.header)
    struct.pack_into('<Q', wrong, 0x1248, 0x10000)
    try:
        prepare_force_config(scene, wrong)
    except ValueError:
        pass
    else:
        raise AssertionError('Mismatched material allocation accepted')
    report = dict(abi=layouts, sourceSha256=scene.force.model.sha256,
        configSha256=hashlib.sha256(bytes(config)).hexdigest(),
        pythonBindingSha256=sha(Path(__file__).with_name('runtime_c_force_config.py')),
        cHeaders={path.name: sha(path) for path in native.glob('rf2_runtime_force*.h')},
        geometryPairsExact=216, patchFloat32WordsExact=12012, pointerFieldsAllNull=True,
        sourceOverlaysExact=True, repeatBindingByteExact=True, mismatchedAllocationRejected=True,
        scope='Initial immutable config and C layout only; no dynamic trajectory or calculated-policy admission claimed')
    (a.out / 'verification.json').write_text(json.dumps(report, indent=2)+'\n')
    print(json.dumps({key: value for key, value in report.items() if key != 'abi'}))


if __name__ == '__main__':
    main()
