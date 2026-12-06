"""Hash-checked C log-speed/WLF and contact pressure preparation."""

import ctypes as ct
import hashlib
import json
from pathlib import Path
import struct

from .runtime_friction import PreparedPressureCoefficients, PressureFactor
from .runtime_logspeed import LogSpeedResult, PreparedLogSpeedTable, load_native_table


NATIVE_SOURCES = ("rf2_runtime_friction_prepare.c", "rf2_runtime_friction_prepare.h")
D = ct.c_double
F = ct.c_float
FP = ct.POINTER(F)


class CLogSpeed(ct.Structure):
    _fields_ = [
        ("speed_squared_double", D), ("speed_squared_float32", F),
        ("speed_word", ct.c_uint32), ("mantissa_word", ct.c_uint32), ("mantissa", F),
        ("segment", ct.c_int32), ("exponent", ct.c_int32),
        ("coefficients", F * 4), ("stages", F * 6),
        ("log_speed", D), ("mixed_temperature", D), ("temperature_delta", D),
        ("shift", D), ("coordinate", D),
    ]


class CPressureFactor(ct.Structure):
    _fields_ = [
        ("x_double", D), ("conversion_input", D), ("x_float32", F),
        ("signed_bin", ct.c_int32), ("unsigned_bin", ct.c_uint32), ("branch", ct.c_int32),
        ("stages", F * 6), ("factor", F),
    ]


_LOG_RESULT = struct.Struct("=dfIIfii4f6f5d")
_PRESSURE_RESULT = struct.Struct("=ddfiIi6ff4x")
if _LOG_RESULT.size != ct.sizeof(CLogSpeed) or _PRESSURE_RESULT.size != ct.sizeof(CPressureFactor):
    raise RuntimeError("Unexpected native friction result alignment")


def _sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


class NativeFrictionPreparation:
    """Prepared table storage is immutable and shared across calls."""

    def __init__(self, path):
        self.path = Path(path).resolve(strict=True)
        stamp = self.path.with_suffix(".build.json")
        if stamp.is_file():
            manifest = json.loads(stamp.read_text())
            expected = manifest["output_sha256"]
        else:
            stamp = self.path.with_name("manifest.json")
            manifest = json.loads(stamp.read_text())
            expected = manifest["artifacts"][self.path.name]
        self.sha256 = _sha(self.path)
        self.manifest_sha256 = _sha(stamp)
        native = Path(__file__).resolve().parents[1] / "tools/native"
        if self.sha256 != expected or any(
                manifest["sources"].get(name) != _sha(native / name) for name in NATIVE_SOURCES):
            raise ValueError("Native friction preparation library or source fingerprint differs")
        self.dll = ct.CDLL(str(self.path))
        self._logspeed = self.dll.rf2_runtime_logspeed_wlf
        self._logspeed.argtypes = [*([D] * 8), FP, ct.POINTER(CLogSpeed)]
        self._logspeed.restype = ct.c_int
        self._pressure = self.dll.rf2_runtime_pressure_factor
        self._pressure.argtypes = [*([D] * 5), FP, ct.POINTER(CPressureFactor)]
        self._pressure.restype = ct.c_int
        self._native_table = load_native_table()
        self._log_table = (self._native_table, (F * 64)(*self._native_table))
        self._pressure_table = (None, None)

    def _log_coefficients(self, table):
        if table is None:
            table = self._native_table
        cached, pointer = self._log_table
        if table is cached:
            return pointer
        prepared = table if isinstance(table, PreparedLogSpeedTable) else PreparedLogSpeedTable(table)
        pointer = (F * 64)(*prepared)
        self._log_table = (prepared, pointer)
        return pointer

    def _pressure_coefficients(self, coefficients):
        cached, pointer = self._pressure_table
        if pointer is not None and coefficients is cached:
            return pointer
        prepared = (coefficients if isinstance(coefficients, PreparedPressureCoefficients)
                    else PreparedPressureCoefficients(coefficients))
        pointer = (F * 28)(*(value for row in prepared for value in row))
        self._pressure_table = (prepared, pointer)
        return pointer

    def log_speed_coordinate(self, velocity0, velocity1, *, contact_temperature,
                             terrain_temperature, temperature_mix, reference_temperature,
                             shift_numerator, shift_denominator, table=None):
        output = CLogSpeed()
        table_storage = self._log_coefficients(table)
        status = self._logspeed(velocity0, velocity1, contact_temperature, terrain_temperature,
                                temperature_mix, reference_temperature, shift_numerator,
                                shift_denominator, table_storage, ct.byref(output))
        if status:
            raise ValueError({
                -1: "Finite prepared inputs required",
                -2: "Float32 overflow outside admitted log-speed domain",
                -3: "Native WLF denominator is zero; exceptional path not emulated",
                -4: "Nonfinite log-speed/WLF coordinate",
            }[status])
        values = _LOG_RESULT.unpack(output)
        return LogSpeedResult(*values[:7], values[7:11], values[11:17], *values[17:])

    def pressure_factor(self, *, effective_load, material_50, runtime_7c8, runtime_7cc,
                        runtime_7d0, coefficients, rounding_mode="nearest_even"):
        if rounding_mode != "nearest_even":
            raise NotImplementedError("Only native default nearest-even MXCSR mode modeled")
        output = CPressureFactor()
        table_storage = self._pressure_coefficients(coefficients)
        status = self._pressure(effective_load, material_50, runtime_7c8, runtime_7cc,
                                runtime_7d0, table_storage, ct.byref(output))
        if status:
            raise ValueError({
                -1: "Finite prepared pressure inputs required",
                -2: "Float32 overflow outside admitted log-speed domain",
                -3: "Zero native pressure fallback denominator",
                -4: "Nonfinite pressure conversion domain",
            }[status])
        x, conversion, rounded, signed, unsigned, branch, *stages, factor = _PRESSURE_RESULT.unpack(output)
        rational = branch == 1
        return PressureFactor(x, rounded, conversion, signed, unsigned, "rational" if rational else "cubic",
                              tuple(stages[:2] if rational else stages), factor)
