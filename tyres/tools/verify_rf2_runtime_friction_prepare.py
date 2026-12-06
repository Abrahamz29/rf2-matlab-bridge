"""Verify prepared C log-speed/WLF and pressure results against the Python reference."""

import argparse
from dataclasses import astuple
import json
import math
from pathlib import Path
import random
from statistics import median
import struct
import sys
from time import perf_counter

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))

from tyres.reconstruction.native_friction_prepare import NativeFrictionPreparation
from tyres.reconstruction.runtime_friction import PreparedPressureCoefficients, pressure_factor
from tyres.reconstruction.runtime_logspeed import PreparedLogSpeedTable, load_native_table, log_speed_coordinate
from tyres.reconstruction.runtime_source_friction import source_friction_inputs
from tyres.reconstruction.runtime_source_pressure import pressure_from_tgm
from tyres.reconstruction.tgm_input import load_tgm


R1 = ROOT / "tyres/cache/tgm/BFGoodrich_g-ForceR1_205-50-R15x7__df045992c91e.tgm"
R1_SHA = "df045992c91ef8b4a930b77081d1c87b0a857bf767910ddc573de2ada73655e1"


def bits(value):
    if isinstance(value, tuple):
        return tuple(bits(item) for item in value)
    if isinstance(value, float):
        return struct.pack("<d", value)
    return value


def compare(reference, native, *args, **kwargs):
    try:
        expected = reference(*args, **kwargs)
    except (ValueError, NotImplementedError) as error:
        try:
            native(*args, **kwargs)
        except type(error):
            return None
        raise AssertionError(f"Native preparation accepted a rejected input {args!r}, {kwargs!r}") from error
    actual = native(*args, **kwargs)
    if bits(astuple(expected)) != bits(astuple(actual)):
        raise AssertionError((expected, actual, args, kwargs))
    return actual


def benchmark(reference, native, inputs, loops):
    data = {"python": [], "c_adapter": []}
    for iteration in range(3):
        order = (("python", reference), ("c_adapter", native))
        if iteration % 2:
            order = tuple(reversed(order))
        for label, fn in order:
            start = perf_counter()
            for _ in range(loops):
                for args, kwargs in inputs:
                    fn(*args, **kwargs)
            data[label].append(perf_counter() - start)
    return dict(calls=loops * len(inputs), python_median_s=median(data["python"]),
                adapter_median_s=median(data["c_adapter"]),
                ratio=median(data["python"]) / median(data["c_adapter"]))


def verify(library, loops):
    model = load_tgm(R1).require_valid()
    if model.sha256 != R1_SHA:
        raise ValueError("Pinned R1 source TGM changed")
    native = NativeFrictionPreparation(library)
    rng = random.Random(730065)
    table = load_native_table()
    log_options = dict(**source_friction_inputs(model)["log_speed_kwargs"], table=table)
    log = dict(**log_options, contact_temperature=300., terrain_temperature=315.)
    segments = set()
    valid_logs = 0
    for exponent in (-126, -15, 0, 27, 126):
        for segment in range(16):
            word = (exponent + 127) * 0x800000 + segment * 0x80000
            for offset in (-1, 0, 1):
                squared = struct.unpack("<f", struct.pack("<I", word + offset))[0]
                result = compare(log_speed_coordinate, native.log_speed_coordinate, math.sqrt(squared), 0., **log)
                segments.add(result.segment)
                valid_logs += 1
    assert segments == set(range(16))
    log_samples = []
    for _ in range(2048):
        args = (rng.uniform(-1., 1.) * 2. ** rng.uniform(-70., 30.),
                rng.uniform(-1., 1.) * 2. ** rng.uniform(-70., 30.))
        kwargs = dict(log_options, contact_temperature=rng.uniform(185., 430.),
                      terrain_temperature=rng.uniform(190., 390.))
        assert compare(log_speed_coordinate, native.log_speed_coordinate, *args, **kwargs) is not None
        log_samples.append((args, kwargs))
        valid_logs += 1
    assert compare(log_speed_coordinate, native.log_speed_coordinate, -0., 0., **log).speed_word == 0x00800000
    valid_logs += 1
    max_float = float.fromhex("0x1.fffffep127")
    overflow_table = PreparedLogSpeedTable([max_float] * 64)
    log_rejections = [(1e300, log), (float("nan"), log), (1., dict(log, terrain_temperature=float("inf"))),
                      (1., dict(log, contact_temperature=288.15, terrain_temperature=288.15, shift_denominator=0.)),
                      (2. ** 100, log), (math.sqrt(1.75), dict(log, table=overflow_table)),
                      (1., dict(log, contact_temperature=-1e308, terrain_temperature=1e308))]
    assert all(compare(log_speed_coordinate, native.log_speed_coordinate, value, 0., **options) is None
               for value, options in log_rejections)

    source_pressure = pressure_from_tgm(model)
    pressure_options = dict(runtime_7c8=source_pressure["runtime_7c8"],
        runtime_7cc=source_pressure["runtime_7cc"], runtime_7d0=source_pressure["runtime_7d0"],
        coefficients=PreparedPressureCoefficients(source_pressure["coefficients"]))
    exact_binning_options = dict(pressure_options, runtime_7c8=1., runtime_7cc=20., runtime_7d0=100.)
    pressure_cases = []
    for transition in [i + .5 for i in range(-2, 8)] + [-2147483648.5, 2147483647.5]:
        for x in (math.nextafter(transition, -math.inf), transition, math.nextafter(transition, math.inf)):
            pressure_cases.append(dict(exact_binning_options, effective_load=x, material_50=.5))
    upper = float.fromhex("0x1.ffffffp127")
    for x in (-0., float.fromhex("0x1p-149"), -float.fromhex("0x1p-149"), math.nextafter(upper, 0.), 2. ** 35):
        pressure_cases.append(dict(exact_binning_options, effective_load=x, material_50=.5,
                                   runtime_7d0=0., runtime_7cc=0.))
    pressure_samples = []
    for _ in range(2048):
        values = dict(pressure_options, effective_load=rng.uniform(-1e-4, 20.),
                      material_50=2. ** rng.uniform(4., 17.))
        pressure_samples.append(((), values))
        pressure_cases.append(values)
    counts = {"cubic": 0, "rational": 0}
    for options in pressure_cases:
        actual = compare(pressure_factor, native.pressure_factor, **options)
        assert actual is not None
        counts[actual.branch] += 1
    pressure_default = dict(exact_binning_options, effective_load=0., material_50=.5)
    pressure_rejections = [dict(pressure_default, effective_load=float("nan")),
        dict(pressure_default, effective_load=-2., runtime_7d0=2.),
        dict(pressure_default, effective_load=upper),
        dict(pressure_default, effective_load=1., runtime_7c8=1e299),
        dict(pressure_default, effective_load=8., runtime_7d0=1e299),
        dict(pressure_default, effective_load=8., runtime_7cc=1e299),
        dict(pressure_default, effective_load=1., rounding_mode="toward_zero"),
        dict(pressure_default, effective_load=2., coefficients=((max_float, 0., 0., 0.),) * 7)]
    assert all(compare(pressure_factor, native.pressure_factor, **options) is None for options in pressure_rejections)
    # Tail fields remain unused and unrounded on a cubic branch.
    assert compare(pressure_factor, native.pressure_factor,
                   **dict(pressure_default, runtime_7cc=1e299, runtime_7d0=1e299)).branch == "cubic"
    result = dict(library_sha256=native.sha256, r1_source_sha256=model.sha256, log_speed_exact=valid_logs,
        log_speed_segments=len(segments), log_speed_rejections_exact=len(log_rejections),
        pressure_exact={**counts, "cubic": counts["cubic"] + 1},
        pressure_rejections_exact=len(pressure_rejections), compared_values="All fields bitwise")
    if loops:
        result["timing"] = dict(log_speed=benchmark(log_speed_coordinate, native.log_speed_coordinate, log_samples, loops),
            pressure=benchmark(pressure_factor, native.pressure_factor, pressure_samples, loops))
    return result


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--dll", type=Path, required=True)
    parser.add_argument("--out", type=Path)
    parser.add_argument("--benchmark-loops", type=int, default=0)
    args = parser.parse_args()
    if args.benchmark_loops < 0:
        parser.error("Benchmark loops must be nonnegative")
    result = verify(args.dll, args.benchmark_loops)
    if args.out:
        with args.out.open("x", encoding="utf-8") as file:
            json.dump(result, file, indent=2)
            file.write("\n")
    print(json.dumps(result, indent=2))
