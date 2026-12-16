"""Encode independently completed QSA observations as a calculated TGM."""

from __future__ import annotations

import ctypes as ct
from dataclasses import dataclass
import hashlib
import json
from pathlib import Path
import re


SOURCES = ("rf2_qsa_calculated_output.c", "rf2_qsa_calculated_output.h", "rf2_qsa_reduction.c",
           "rf2_qsa_reduction.h", "rf2_tgm_codec.c", "rf2_tgm_codec.h",
           "rf2_qsa_patch_prepare.c", "rf2_qsa_patch_prepare.h",
           "rf2_lookup_prepare.c", "rf2_lookup_prepare.h")
SOURCE_DIR = Path(__file__).resolve().parents[1] / "tools/native"
# Exact manifest of the released native solver used by the historic V6 chains.
_RELEASE_MANIFEST_SHA256 = "225244868deaf80c3e2236fd61db344bbd745dbeb421c0e099f1fa69a2af87ec"
_FORCE_CODEC_SOURCES = {"rf2_qsa_calculated_output.c", "rf2_tgm_codec.c", "rf2_tgm_codec.h"}
DOUBLE_PTR = ct.POINTER(ct.c_double)
TRIPLE = ct.c_double * 3


@dataclass(frozen=True)
class Completed:
    steps: int
    residual: float
    threshold: float


@dataclass(frozen=True)
class SolvedPoint:
    condition: tuple
    baseline: tuple
    profile: tuple
    observations: tuple
    completion: tuple[Completed, ...]


@dataclass(frozen=True)
class SolvedPatch:
    case: int
    deflection_step: float
    r: tuple
    d: tuple
    load_volume: tuple
    completion: tuple[Completed, ...]


@dataclass(frozen=True)
class CalculatedOutput:
    tgm: bytes
    lookup_f64le: bytes
    patch_r_f64le: tuple[bytes, ...]
    patch_d_f32le: tuple[bytes, ...]
    runtime52_f32le: bytes | None
    axes: tuple[tuple, ...]
    deflection_step: float
    standard_properties: dict
    diagnostic_only: bool


class Layout(ct.Structure):
    _fields_ = [("nodes", ct.c_size_t), ("axis_counts", ct.c_size_t * 3)]


class PatchPayload(ct.Structure):
    _fields_ = [("r", ct.c_void_p), ("r_size", ct.c_size_t), ("d", ct.c_void_p), ("d_size", ct.c_size_t)]


class Payload(ct.Structure):
    _fields_ = [("layout", Layout), ("lookup", ct.c_void_p), ("lookup_size", ct.c_size_t),
                ("deflection_step", ct.c_double), ("patches", PatchPayload * 11)]


class Completion(ct.Structure):
    _fields_ = [("steps", ct.c_uint), ("residual", ct.c_double), ("threshold", ct.c_double)]


class Observation(ct.Structure):
    _fields_ = [("center", TRIPLE), ("rotation", TRIPLE)]


class Point(ct.Structure):
    _fields_ = [("condition", TRIPLE), ("baseline", ct.c_double * 9), ("profile", DOUBLE_PTR),
                ("profile_words", ct.c_size_t), ("test", Observation * 5), ("completion", Completion * 5)]


class Patch(ct.Structure):
    _fields_ = [("index", ct.c_uint), ("deflection_step", ct.c_double), ("r", ct.c_double * 16),
                ("d", ct.POINTER(ct.c_float)), ("d_words", ct.c_size_t), ("load_volume", ct.c_double * 20),
                ("completion", Completion * 10)]


class Properties(ct.Structure):
    _fields_ = [("total_mass", ct.c_double), ("ring_mass", ct.c_double),
                ("total_inertia", TRIPLE), ("ring_inertia", TRIPLE)]


class CodecScales(ct.Structure):
    _fields_ = [("coordinate_scales", ct.c_double * 2), ("inertia_multipliers", TRIPLE),
                ("has_inertia_override", ct.c_int), ("inertia_override", TRIPLE),
                ("source_ring_inertia", TRIPLE), ("source_total_inertia", TRIPLE)]


class LookupScales(ct.Structure):
    _fields_ = [("size", ct.c_double * 2), ("inertia", TRIPLE), ("override_enabled", ct.c_int),
                ("inertia_override", TRIPLE), ("source_ring_inertia", TRIPLE), ("source_total_inertia", TRIPLE)]


class Sample(ct.Structure):
    _fields_ = [("index", ct.c_size_t), ("fraction", ct.c_double)]


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def array(ctype, count, values):
    values = tuple(values)
    if len(values) != count:
        raise ValueError(f"Expected {count} values, received {len(values)}")
    return (ctype * count)(*values)


def _completion(values, count):
    values = tuple(values)
    for row in values:
        if type(row.steps) is not int or not 1 <= row.steps <= 0xffffffff:
            raise ValueError("An actual bounded solver step count is required")
    return array(Completion, count, (Completion(row.steps, row.residual, row.threshold) for row in values))


def _point(row, nodes):
    profile = array(ct.c_double, nodes * 4, row.profile)
    observations = array(Observation, 5, (Observation(array(ct.c_double, 3, center), array(ct.c_double, 3, rotation))
                                         for center, rotation in row.observations))
    return Point(array(ct.c_double, 3, row.condition), array(ct.c_double, 9, row.baseline),
                 profile, len(profile), observations, _completion(row.completion, 5))


def _patch(row, nodes):
    if type(row.case) is not int or not 0 <= row.case < 11:
        raise ValueError("Patch case index must be in native order 0..10")
    data = array(ct.c_float, nodes * 12 * 13, row.d)
    samples = tuple(tuple(pair) for pair in row.load_volume)
    if len(samples) != 10 or any(len(pair) != 2 for pair in samples):
        raise ValueError("Ten normal-force and gas-volume pairs required")
    pairs = array(ct.c_double, 20, (value for pair in samples for value in pair))
    return Patch(row.case, row.deflection_step, array(ct.c_double, 16, row.r), data, len(data),
                 pairs, _completion(row.completion, 10))


class CalculatedTgmEncoder:
    """Numeric operations and encoding in the native library; output is in memory."""

    def __init__(self, library, *, archived_source=None, short_encoder=None):
        path = Path(library).resolve(strict=True)
        manifest_bytes = path.with_name("manifest.json").read_bytes()
        manifest = json.loads(manifest_bytes)
        changed = {name for name in SOURCES if manifest.get("sources", {}).get(name) != sha(SOURCE_DIR / name)}
        # Before the optional short-encoder entry, the ordinary lookup used the same C100 checks.
        if (changed == {"rf2_qsa_calculated_output.c"} and
                manifest["sources"]["rf2_qsa_calculated_output.c"] in (
                    "ef527fec6c3e0a9999416e9fac56fde5eeb3de7c1637c31a860b301b4a822061",
                    "962f25234c0e7ca4ce7e28846d969c56b4735e11c4d991ed50b22447322483f9")):
            changed.clear()
        self._legacy_force_codec = (changed == _FORCE_CODEC_SOURCES and
                                    hashlib.sha256(manifest_bytes).hexdigest() == _RELEASE_MANIFEST_SHA256)
        self._archived_source = archived_source
        if manifest.get("artifacts", {}).get(path.name) != sha(path) or (changed and not self._legacy_force_codec):
            raise ValueError("Calculated TGM library fingerprint mismatch")
        self.short_patch_confirmation = short_encoder is not None
        self.dll = short_encoder.dll if short_encoder is not None else ct.CDLL(str(path))
        char = ct.c_char_p
        size = ct.c_size_t
        bindings = (
            ("rf2_tgm_read_layout", ct.c_int, (char, size, ct.POINTER(Layout))),
            ("rf2_tgm_read_axes", ct.c_int, (char, size, ct.POINTER(Layout), ct.POINTER(DOUBLE_PTR))),
            ("rf2_tgm_read_profile", ct.c_int, (char, size, size, DOUBLE_PTR, DOUBLE_PTR)),
            ("rf2_tgm_read_lookup_scales", ct.c_int, (char, size, ct.POINTER(CodecScales))),
            ("rf2_calculated_standard_properties", ct.c_int,
             (DOUBLE_PTR, DOUBLE_PTR, size, DOUBLE_PTR, size, ct.POINTER(Properties))),
            ("rf2_calculated_lookup", ct.c_int,
             (char, size, ct.POINTER(Point), size, ct.POINTER(Patch), size, ct.c_double, ct.c_int, ct.POINTER(Payload))),
            ("rf2_tgm_replace_payload", ct.c_int,
             (char, size, ct.POINTER(Payload), ct.POINTER(ct.c_void_p), ct.POINTER(size))),
            ("rf2_tgm_read_payload", ct.c_int, (char, size, ct.POINTER(Payload))),
            ("rf2_tgm_payload_free", None, (ct.POINTER(Payload),)),
            ("rf2_tgm_text_free", None, (ct.c_void_p,)),
            ("rf2_lookup_profile_samples", ct.c_int, (DOUBLE_PTR, size, ct.c_double, ct.POINTER(Sample))),
            ("rf2_lookup_prepare", ct.c_int,
             (ct.c_void_p, size, size, size, ct.POINTER(Sample), ct.POINTER(LookupScales), ct.POINTER(ct.c_float))),
        )
        for name, result, arguments in bindings:
            fn = getattr(self.dll, name)
            fn.restype = result
            fn.argtypes = arguments

    @staticmethod
    def _check(status, context):
        if status != 0:
            raise ValueError(f"{context} failed ({status})")

    def _prepare_runtime52(self, text, payload, count):
        geometry = (ct.c_double * (3 * payload.layout.nodes))()
        camber = ct.c_double()
        scales = CodecScales()
        samples = (Sample * 7)()
        self._check(self.dll.rf2_tgm_read_profile(text, len(text), payload.layout.nodes,
                    geometry, ct.byref(camber)), "TGM runtime profile admission")
        scale_text = text
        if not re.search(rb"(?m)^[ \t\r\v\f]*\[Realtime\]", text.removeprefix(b"\xef\xbb\xbf")):
            # The native constructor initializes these six scale words to one.
            scale_text += b"\r\n[Realtime]\r\nSizeMultiplier=(1,1)\r\nMassInertiaMultiplier=(1,1,1,1)\r\n"
        self._check(self.dll.rf2_tgm_read_lookup_scales(scale_text, len(scale_text), ct.byref(scales)),
                    "TGM lookup scales")
        self._check(self.dll.rf2_lookup_profile_samples(geometry, payload.layout.nodes, camber.value, samples),
                    "TGM runtime profile samples")
        cast_scales = LookupScales(scales.coordinate_scales, scales.inertia_multipliers,
                                  scales.has_inertia_override, scales.inertia_override,
                                  scales.source_ring_inertia, scales.source_total_inertia)
        values = (ct.c_float * (count * 52))()
        self._check(self.dll.rf2_lookup_prepare(payload.lookup, payload.lookup_size, payload.layout.nodes,
                    count, samples, ct.byref(cast_scales), values), "Runtime52 preparation")
        return bytes(values)

    def render(self, template, points, patches, *, reference_positions, masses, ring_factors,
               allow_singleton_diagnostic=False):
        if not isinstance(template, bytes) or type(allow_singleton_diagnostic) is not bool:
            raise ValueError("TGM bytes and explicit Boolean diagnostic policy required")
        layout = Layout()
        self._check(self.dll.rf2_tgm_read_layout(template, len(template), ct.byref(layout)), "TGM layout")
        axes = [(ct.c_double * length)() for length in layout.axis_counts]
        axis_pointers = (DOUBLE_PTR * 3)(*axes)
        self._check(self.dll.rf2_tgm_read_axes(template, len(template), ct.byref(layout), axis_pointers), "TGM axes")
        count = layout.axis_counts[0] * layout.axis_counts[1] * layout.axis_counts[2]
        if len(points) != count or len(patches) != 11:
            raise ValueError("All structural grid points and eleven Patch cases are required")
        if self._legacy_force_codec:
            from .qsa_patch_force_defaults_v2 import patch_test_forces_v2
            from .tgm_input import load_tgm
            if self._archived_source is None:
                raise ValueError("The archived encoder requires its admitted source TGM or a current native build")
            source = load_tgm(self._archived_source).require_valid()
            if source.sha256 != hashlib.sha256(template).hexdigest():
                raise ValueError("Template differs from the archived encoder source TGM")
            fx, fz = patch_test_forces_v2(source)
            if not fx or not fz:
                raise ValueError("Explicit zero Patch loads require a current native encoder")
            expected = ((0., 0.),) * 7 + ((-fx, 0.), (fx, 0.), (0., -fz), (0., fz))
            if any(tuple(row.r[7:9]) != forces for row, forces in zip(patches, expected, strict=True)):
                raise ValueError("Archived Patch forces differ from the source TGM")
        mesh_count = len(masses)
        position_rows = tuple(tuple(row) for row in reference_positions)
        if len(position_rows) != mesh_count or any(len(row) != 3 for row in position_rows):
            raise ValueError("One unloaded XYZ position is required for every node mass")
        positions = array(ct.c_double, 3 * mesh_count, (v for row in position_rows for v in row))
        mass_data = array(ct.c_double, mesh_count, masses)
        factors = array(ct.c_double, layout.nodes, ring_factors)
        standard = Properties()
        self._check(self.dll.rf2_calculated_standard_properties(positions, mass_data, mesh_count,
                    factors, layout.nodes, ct.byref(standard)), "QSA standard inertia and mass")
        c_points = array(Point, count, (_point(row, layout.nodes) for row in points))
        c_patches = array(Patch, 11, (_patch(row, layout.nodes) for row in patches))
        payload = Payload()
        result = self.dll.rf2_calculated_lookup(template, len(template), c_points, count, c_patches, 11,
                                               standard.total_mass, allow_singleton_diagnostic, ct.byref(payload))
        diagnostic = result == 5
        if not diagnostic:
            self._check(result, "Calculated lookup assembly")
        properties = dict(TotalMass=standard.total_mass, RingMass=standard.ring_mass,
                          TotalInertiaStandard=tuple(standard.total_inertia),
                          RingInertiaStandard=tuple(standard.ring_inertia))
        encoded, size = ct.c_void_p(), ct.c_size_t()
        check = Payload()
        try:
            source = _replace_standard_properties(template, properties, diagnostic=diagnostic)
            self._check(self.dll.rf2_tgm_replace_payload(source, len(source), ct.byref(payload),
                        ct.byref(encoded), ct.byref(size)), "TGM encoding")
            text = ct.string_at(encoded, size.value)
            self._check(self.dll.rf2_tgm_read_payload(text, len(text), ct.byref(check)), "TGM integrity verification")
            lookup, r, d = _payload_bytes(payload)
            if (lookup, r, d) != _payload_bytes(check):
                raise ValueError("Calculated TGM payload changed during transport round-trip")
            table = None if diagnostic else self._prepare_runtime52(text, payload, count)
            return CalculatedOutput(text, lookup, r, d, table, tuple(tuple(axis) for axis in axes),
                                    payload.deflection_step, properties, diagnostic)
        finally:
            self.dll.rf2_tgm_text_free(encoded)
            self.dll.rf2_tgm_payload_free(check)
            self.dll.rf2_tgm_payload_free(payload)


def _payload_bytes(payload):
    return (ct.string_at(payload.lookup, payload.lookup_size),
            tuple(ct.string_at(p.r, p.r_size) for p in payload.patches),
            tuple(ct.string_at(p.d, p.d_size) for p in payload.patches))


def _replace_standard_properties(template, properties, *, diagnostic):
    lines = template.splitlines(keepends=True)
    newline = b"\r\n" if b"\r\n" in template else b"\n"
    result = []
    in_qsa = False
    inserted = False
    keys = {key.encode("ascii") for key in properties}
    seen = set()
    for index, line in enumerate(lines):
        viewed = line.removeprefix(b"\xef\xbb\xbf") if index == 0 else line
        section = re.match(rb"^[ \t]*\[([^]]+)\]", viewed)
        if section:
            in_qsa = section[1] == b"QuasiStaticAnalysis"
        key = viewed.split(b"=", 1)[0].strip()
        if in_qsa and key in keys:
            if key in seen:
                raise ValueError("Duplicate standard QSA property in construction template")
            seen.add(key)
            continue
        result.append(line)
        if in_qsa and key == b"NumNodes":
            inserted = True
            if not line.endswith(b"\n"):
                result.append(newline)
            for name in ("TotalMass", "TotalInertiaStandard", "RingMass", "RingInertiaStandard"):
                value = properties[name]
                literal = "(" + ",".join(repr(word) for word in value) + ")" if isinstance(value, tuple) else repr(value)
                result.append((name + "=" + literal).encode("ascii") + newline)
    if not inserted:
        raise ValueError("QSA standard-property insertion point missing")
    if diagnostic:
        offset = 1 if result and result[0].removeprefix(b"\xef\xbb\xbf").startswith(b"//[[gMa") else 0
        result.insert(offset, b"// Diagnostic singleton. LookupV2 volume fields contain IEEE NaNs." + newline)
    return b"".join(result)
