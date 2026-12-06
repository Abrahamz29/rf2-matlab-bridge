"""Build and compare the ordered C force tail against both Python references.

No tyre solve or native process access. An optional retained replay supplies
real bristle diagnostics; frame inputs for that replay are declared test values.
"""
import argparse
import ctypes as ct
import hashlib
import json
import math
import os
from pathlib import Path
import random
import re
import struct
import subprocess
import sys
from types import SimpleNamespace

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
from tyres.reconstruction.runtime_force_feedback import force_feedback
from tyres.reconstruction.runtime_contact_torque_tail import apply_contact_torque_tail

D3 = ct.c_double * 3
D9 = ct.c_double * 9
PTR = ct.POINTER(ct.c_double)


class Acc(ct.Structure):
    _fields_ = [('f88', ct.c_uint32), ('load', ct.c_double),
                ('damped_load', ct.c_double), ('normal_torque', D3)]


class Result(ct.Structure):
    _fields_ = [('f88', ct.c_uint32), ('load', ct.c_double),
                ('damped_load', ct.c_double), ('axial_force', ct.c_double),
                ('third_force', ct.c_double), ('normal_torque', D3),
                ('axial_normal_torque', ct.c_double), ('torque_after_tail', D3)]


def sha(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def words(values):
    return struct.pack(f'<{len(values)}d', *values)


def compare(dll, replay, orientation, initial_force, axis, center):
    acc = Acc()
    for contact in replay['contacts']:
        for bristle in contact['result']['bristles']:
            phase = bristle['replay']
            normal = phase.get('stages', {}).get('normal')
            history = phase.get('stages', {}).get('initial_history')
            dispatch = phase['dispatch']
            include = dispatch is not None and dispatch.branch != 'nonpositive_load_state_clear'
            status = dll.rf2_rt_force_tail_add(ct.byref(acc), int(normal is not None),
                normal['diagnostic_12d8'] if normal else math.nan,
                normal['diagnostic_12e0'] if normal else math.nan,
                int(history.increments_f88) if history else 0, int(include),
                history.auxiliary_normal if include else math.nan,
                D3(*contact['result']['geometry'].normal) if include else None,
                D3(*dispatch.state.anchor) if include else None,
                D3(*center) if include else None)
            assert status == 0, status
    result = Result()
    assert dll.rf2_rt_force_tail_finish(ct.byref(acc), D9(*orientation), D3(*initial_force),
        D3(*replay['force_before_tail']), D3(*replay['torque_before_tail']),
        D3(*axis), ct.byref(result)) == 0
    feedback = force_feedback(replay, orientation=orientation, initial_force=initial_force)
    tail = apply_contact_torque_tail(replay, axis_a=axis, ring_center=center)
    actual = [result.load, result.damped_load, result.axial_force, result.third_force,
              *result.normal_torque, result.axial_normal_torque, *result.torque_after_tail]
    expected = [feedback[key] for key in ('12d8', '12e0', '12e8', '12f0')]
    expected += [*tail['normal_torque'], tail['axial_projection'], *tail['torque_after_tail']]
    assert result.f88 == feedback['f88']
    assert words(actual) == words(expected), (actual, expected)
    return len(actual)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--compiler', type=Path, required=True)
    parser.add_argument('--out', type=Path, required=True)
    parser.add_argument('--replay', type=Path)
    args = parser.parse_args()
    args.out.mkdir(parents=True, exist_ok=False)
    native = ROOT / 'tyres/tools/native'
    sources = [native / ('rf2_runtime_force_tail' + suffix) for suffix in ('.c', '.h')]
    sources += [native / 'rf2_runtime_core.h']
    pinned = {str(path.relative_to(ROOT)): sha(path) for path in sources}
    dll_path = args.out.resolve() / 'rf2_runtime_force_tail.dll'
    compiler = args.compiler.resolve(strict=True)
    command = [str(compiler), '-std=c11', '-O2', '-Wall', '-Wextra', '-Wpedantic', '-Werror',
        '-fno-fast-math', '-ffp-contract=off', '-fexcess-precision=standard',
        '-fno-tree-vectorize', '-msse2', '-mno-avx', '-shared', str(sources[0]), '-o', str(dll_path)]
    env = os.environ.copy()
    env['PATH'] = str(compiler.parent) + os.pathsep + env.get('PATH', '')
    subprocess.run(command, env=env, check=True)
    assembly = subprocess.run([str(compiler.with_name('objdump.exe')), '-d', str(dll_path)],
        env=env, capture_output=True, text=True, check=True).stdout
    assert not re.search(r'\bvfn?m(?:add|sub)', assembly)
    assert pinned == {str(path.relative_to(ROOT)): sha(path) for path in sources}
    dll = ct.CDLL(str(dll_path))
    dll.rf2_rt_force_tail_add.argtypes = [ct.POINTER(Acc), ct.c_int, ct.c_double,
        ct.c_double, ct.c_int, ct.c_int, ct.c_double, PTR, PTR, PTR]
    dll.rf2_rt_force_tail_add.restype = ct.c_int
    dll.rf2_rt_force_tail_finish.argtypes = [ct.POINTER(Acc), PTR, PTR, PTR, PTR, PTR, ct.POINTER(Result)]
    dll.rf2_rt_force_tail_finish.restype = ct.c_int
    rng = random.Random(989870)
    vec = lambda n: tuple(rng.uniform(-10, 10) for _ in range(n))
    checked = 0
    branches = ('activation', 'nonpositive_load_state_clear', 'stick', 'stick_to_slide', 'slide', 'slide_to_stick')
    for case in range(512):
        contacts = []
        for _ in range(case % 17):
            bristles = []
            for index in range(2):
                stages = {}
                dispatch = None
                if rng.randrange(5):
                    stages['normal'] = dict(diagnostic_12d8=rng.uniform(-1e8, 1e8),
                        diagnostic_12e0=rng.uniform(-1e8, 1e8))
                    if rng.randrange(4):
                        accepted = bool(rng.randrange(2))
                        stages['initial_history'] = SimpleNamespace(increments_f88=accepted,
                            auxiliary_normal=rng.uniform(-1e5, 1e5) if accepted else 0.)
                        dispatch = SimpleNamespace(branch=rng.choice(branches), state=SimpleNamespace(anchor=vec(3)))
                bristles.append(dict(bristle=index, replay=dict(stages=stages, dispatch=dispatch)))
            contacts.append(dict(pool_index=len(contacts), result=dict(bristles=bristles,
                geometry=SimpleNamespace(normal=vec(3)))))
        replay = dict(contacts=contacts, force_before_tail=vec(3), torque_before_tail=vec(3))
        checked += compare(dll, replay, vec(9), vec(3), vec(3), vec(3))
    replay_evidence = None
    if args.replay:
        document = json.loads(args.replay.read_text())
        replay = document['replay']
        count = 0
        for contact in replay['contacts']:
            contact['result']['geometry'] = SimpleNamespace(**contact['result']['geometry'])
            for bristle in contact['result']['bristles']:
                count += 1
                phase = bristle['replay']
                if 'initial_history' in phase.get('stages', {}):
                    phase['stages']['initial_history'] = SimpleNamespace(**phase['stages']['initial_history'])
                if phase['dispatch'] is not None:
                    phase['dispatch']['state'] = SimpleNamespace(**phase['dispatch']['state'])
                    phase['dispatch'] = SimpleNamespace(**phase['dispatch'])
        checked += compare(dll, replay, vec(9), vec(3), vec(3), vec(3))
        replay_evidence = dict(path=str(args.replay), sha256=sha(args.replay), bristles=count,
            scope='Retained real diagnostics/dispatch; declared synthetic frame and seed inputs, Python equivalence only')
    # Invalid input and overflow must preserve the caller-owned accumulator.
    acc = Acc()
    before = bytes(acc)
    assert dll.rf2_rt_force_tail_add(ct.byref(acc), 1, math.nan, 0., 0, 0, 0., None, None, None) == -1
    assert bytes(acc) == before
    acc.load = sys.float_info.max
    before = bytes(acc)
    assert dll.rf2_rt_force_tail_add(ct.byref(acc), 1, sys.float_info.max, 0., 0, 0, 0., None, None, None) == -2
    assert bytes(acc) == before
    result = dict(checkedDoubleWords=checked, randomCases=512, bitwiseExact=True,
        retainedReplay=replay_evidence, sources=pinned, compiler=str(compiler), compilerSha256=sha(compiler),
        command=command, binarySha256=sha(dll_path), fmaInDisassembly=False,
        scope='Feedback and normal-torque tail arithmetic, not complete R1/native trajectory parity')
    (args.out / 'verification.json').write_text(json.dumps(result, indent=2) + '\n')
    print(json.dumps(result, indent=2))


if __name__ == '__main__':
    main()
