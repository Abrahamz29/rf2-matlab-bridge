"""R1 source runtime with TGM degradation table and constructor history.

V3 is retained byte-for-byte as the prospective warm256 failure baseline.
Only the two statically demonstrated warm constructor writes are added here.
The per-step kernel remains the source-only V3 advance function.
"""
from __future__ import annotations

from dataclasses import replace
from pathlib import Path
import math
import struct

from runtime_r1_engine_v3 import (from_tgm as from_tgm_v3, from_prepared as from_prepared_v3,
                                  advance, straight_hub_motion)
from tyres.reconstruction.runtime_r1_scenario import R1OperatingPoint
from tyres.reconstruction.tgm_input import strict_numbers


def _history_table(model) -> tuple[float, ...]:
    rows = [strict_numbers(a.raw_value, 32)
            for section in model.sections if section.name == 'Realtime'
            for a in section.assignments
            if a.key == 'DegradationPerUnitHistory']
    if len(rows) != 1 or len(rows[0]) != 32 or not all(
            math.isfinite(v) for v in rows[0]):
        raise ValueError('One complete 32-value TGM degradation table required')
    return tuple(rows[0])


def from_tgm(tgm: Path, *, scenario: R1OperatingPoint = R1OperatingPoint(),
             **kwargs):
    return _constructor_history(*from_tgm_v3(tgm, scenario=scenario, **kwargs))


def from_prepared(prepared, **kwargs):
    return _constructor_history(*from_prepared_v3(prepared, **kwargs))


def _constructor_history(scene, state):
    """Build from TGM/scene, then perform the native constructor warm writes.

    `9ae430.c:948` first zeros pool history; `:1122–1132` copies the TGM
    degradation table to runtime+0xb68; `:1951` calls eight sector updates.
    `98d510.c:414–424` adds max(0,T−b58)*b60, capped at 30.999999, to
    each of the 72×7 contact histories when wear is enabled. The R1 initial
    sector temperatures are uniform and equal to the declared gas start K.
    """
    scenario = scene.scenario
    table = _history_table(scene.force.model)
    header = bytearray(state.header)
    struct.pack_into('<32d', header, 0xb68, *table)
    origin = struct.unpack_from('<d', header, 0xb58)[0]
    rate = struct.unpack_from('<d', header, 0xb60)[0]
    if not all(math.isfinite(x) for x in (origin, rate)):
        raise ValueError('Finite constructor degradation controls required')
    history = (min(30.999999,
                   max(0.0, scenario.gas_temperature_k - origin) * rate)
               if scenario.wear_enabled else 0.0)
    pool = bytearray(state.pool)
    for cell in range(504):
        struct.pack_into('<d', pool, cell * 0x108 + 0xf0, history)
    return scene, replace(state, header=bytes(header), pool=bytes(pool))
