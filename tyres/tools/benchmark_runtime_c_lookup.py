"""Measure the actual source-runtime lookup boundary, not a whole-solver gain."""
from __future__ import annotations
import argparse
import hashlib
import json
from pathlib import Path
import random
import statistics
import struct
import sys
import time

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT),str(ROOT/'tyres/tools')]
from runtime_r1_engine_v4 import from_tgm
from runtime_c_primitives_adapter import CRuntimePrimitives

def measure(dll, out, *, queries=128, repeats=5):
    if out.exists():
        raise FileExistsError('Choose a fresh benchmark report')
    tgm = ROOT/'tyres/cache/tgm/BFGoodrich_g-ForceR1_205-50-R15x7__df045992c91e.tgm'
    reference,_ = from_tgm(tgm)
    adapter = CRuntimePrimitives(dll)
    accelerated,_ = from_tgm(tgm,lookup_factory=adapter.prepare_lookup)
    adapter.bind_scene(accelerated)
    rng = random.Random(9206)
    inputs = [tuple(rng.uniform(lo,hi) for lo,hi in ((100000.,250000.),(290.,380.),(2000.,20000.)))
              for _ in range(queries)]
    def physical(result):
        return (*result['runtime52'],*result['coefficients_float64'])
    for query in inputs:
        a = physical(reference.lookup(query))
        b = physical(accelerated.lookup(query))
        assert struct.pack('<56d',*a) == struct.pack('<56d',*b)
    timings = {'python_boundary':[],'resident_c_boundary':[]}
    checksums = []
    for repeat in range(repeats):
        order = [('python_boundary',reference.lookup),('resident_c_boundary',accelerated.lookup)]
        if repeat%2:
            order.reverse()
        for label, fn in order:
            checksum = 0.
            started = time.perf_counter()
            for query in inputs:
                row = fn(query)
                checksum += row['runtime52'][0] + row['coefficients_float64'][0]
            timings[label].append(time.perf_counter()-started)
            checksums.append(checksum)
    assert all(value == checksums[0] for value in checksums)
    medians = {key:statistics.median(value) for key,value in timings.items()}
    report = dict(queries_per_repeat=queries,repeats=repeats,lookup_scalars_bitwise_exact=queries*56,
        seconds=timings,median_seconds=medians,
        boundary_speed_ratio=medians['python_boundary']/medians['resident_c_boundary'],
        native_library=str(adapter.path),native_library_sha256=adapter.sha256,
        source_hashes={p.name:hashlib.sha256(p.read_bytes()).hexdigest() for p in
            (Path(__file__),Path(__file__).with_name('runtime_c_primitives_adapter.py'),
             ROOT/'tyres/reconstruction/lookup_query.py')},
        includes_ctypes_marshalling=True,includes_initialization=False,
        scope='Actual lookup boundary used by the source runtime. C validates/owns the table once and omits unused diagnostic metadata; the Python reference validates and constructs diagnostics on every query. This measures both routing/preparation savings and C arithmetic, not a pure-language or complete solver speedup.')
    out.write_text(json.dumps(report,indent=2)+'\n')
    print(json.dumps(report,indent=2))

if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--dll',required=True,type=Path)
    parser.add_argument('--out',required=True,type=Path)
    args = parser.parse_args()
    measure(args.dll.resolve(),args.out.resolve())
