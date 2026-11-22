"""Bounded native initialization primitives, not a thermal or WLF time solver.

Dedicated 1.1.3.4: reader 0x1404f6300, initializer 0x140501be0.
See docs/tyre/rf2_thermal_initialization_findings.md for provenance and limits.
"""
from dataclasses import dataclass
import math
from pathlib import Path

from tyres.reconstruction.tgm_input import load_tgm, strict_numbers

BINARY_SHA256 = '694a10e444e20a51f10c125c3cdd744c0c68426b1746ba992a013590e6099b66'
WLF_READER_OFFSETS = (0x300, 0x308, 0x310, 0x318)
WLF_RUNTIME_OFFSETS = (0x7F0, 0x7F8, 0x800)


@dataclass(frozen=True)
class PreparedWlf:
    source_values: tuple[float, float, float, float]
    source_line: int | None
    source_sha256: str | None
    runtime_values: tuple[float, float, float]
    status: str = 'partial_reconstruction: constants only; shift-factor evaluation absent'

    @property
    def runtime_fields(self) -> dict[int, float]:
        return dict(zip(WLF_RUNTIME_OFFSETS, self.runtime_values))


def prepare_wlf(values, *, source_line=None, source_sha256=None) -> PreparedWlf:
    """Store w0+w1, w2, w3+w1 in native double order; no physical renaming."""
    values = tuple(float(value) for value in values)
    if len(values) != 4 or not all(math.isfinite(value) for value in values):
        raise ValueError('Exactly four finite WLFParameters values required')
    w0, w1, w2, w3 = values
    runtime_values = (w0 + w1, w2, w3 + w1)
    if not all(math.isfinite(value) for value in runtime_values):
        raise ValueError('Prepared WLF constants overflowed')
    return PreparedWlf(values, source_line, source_sha256, runtime_values)


def prepare_wlf_from_tgm(path: Path | str) -> PreparedWlf:
    model = load_tgm(path).require_valid()
    fields = [field for section in model.sections if section.name == 'Realtime'
              for field in section.assignments if field.key == 'WLFParameters']
    if len(fields) != 1:
        raise ValueError('Expected exactly one explicit Realtime WLFParameters declaration')
    field = fields[0]
    return prepare_wlf(strict_numbers(field.raw_value, 4), source_line=field.line,
                       source_sha256=model.sha256)


@dataclass(frozen=True)
class InitialTemperatureLayers:
    """Temperatures indexed [transverse region][circumferential station][depth]."""
    initial_temperature_k: float
    temperatures_k: tuple[tuple[tuple[float, ...], ...], ...]
    status: str = 'partial_reconstruction: initial temperatures only; coupling and update absent'


def initialize_temperature_layers(initial_temperature_k: float) -> InitialTemperatureLayers:
    """Native sets five doubles to param_7 at each of 9 x 72 states.

    Finite positive Kelvin admission is our API policy; it is not a recovered
    native guard. No geometry, heat capacity or time integration is implied.
    """
    temperature = float(initial_temperature_k)
    if not math.isfinite(temperature) or temperature <= 0:
        raise ValueError('Initial temperature must be finite and positive Kelvin')
    states = tuple(tuple(tuple(temperature for _ in range(5)) for _ in range(72))
                   for _ in range(9))
    return InitialTemperatureLayers(temperature, states)
