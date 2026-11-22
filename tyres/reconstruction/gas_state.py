"""Observed gas initialization, not the unimplemented heat/pressure time update.

Dedicated SHA256 694a10e444e20a51f10c125c3cdd744c0c68426b1746ba992a013590e6099b66,
FUN_140501be0, state offsets 0x12a0..0x12b8. See the local evidence index.
"""
from dataclasses import dataclass
import math


@dataclass(frozen=True)
class GasState:
    volume_m3: float
    amount_mol: float
    temperature_k: float
    absolute_pressure_pa: float


def initialize_gas(volume_m3, gauge_pressure_pa, temperature_k):
    """Preserve the observed constants and operation order.

Volume must be supplied by the reconstructed volume evaluator. Offline guards
below are deliberately stricter than any native error behavior established so far.
The hardcoded atmospheric reference is observed in this initialization path;
it is not a universal rule for QSA pressure inputs.
"""
    values = (volume_m3, gauge_pressure_pa, temperature_k)
    if not all(math.isfinite(value) for value in values):
        raise ValueError('Gas inputs must be finite')
    absolute_pressure_pa = gauge_pressure_pa + 101325.0
    if volume_m3 <= 0 or temperature_k <= 0 or absolute_pressure_pa <= 0:
        raise ValueError('Positive volume, Kelvin temperature and absolute pressure required')
    amount = (volume_m3 * absolute_pressure_pa) / (temperature_k * 8.31447215)
    return GasState(volume_m3, amount, temperature_k, absolute_pressure_pa)
