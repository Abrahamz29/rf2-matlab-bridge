"""Validate the C TGM codec against the independent Python codec and R1.

Run with RF2_TGM_CODEC_LIBRARY set to the absolute path of a built shared
library that exports the rf2_tgm_codec.h functions.
"""

import ctypes as ct
import os
from pathlib import Path
import struct
import unittest

from tgm_container_schema import native_bytes, inspect as inspect_tgm
from tgm_container_writer import PatchCase, lookup_section, patch_section
from tgm_lookup_extract import decode_lookup_v2, decode_star85, parse_sections, split_assignment


class Layout(ct.Structure):
    _fields_ = [("node_count", ct.c_size_t), ("axis_counts", ct.c_size_t * 3)]


class Patch(ct.Structure):
    _fields_ = [("r", ct.c_void_p), ("r_size", ct.c_size_t),
                ("d", ct.c_void_p), ("d_size", ct.c_size_t)]


class Payload(ct.Structure):
    _fields_ = [("layout", Layout), ("lookup", ct.c_void_p), ("lookup_size", ct.c_size_t),
                ("deflection_step", ct.c_double), ("patches", Patch * 11)]


class LookupScales(ct.Structure):
    _fields_ = [("coordinate_scales", ct.c_double * 2),
                ("inertia_multipliers", ct.c_double * 3), ("has_inertia_override", ct.c_int),
                ("inertia_override", ct.c_double * 3), ("source_ring_inertia", ct.c_double * 3),
                ("source_total_inertia", ct.c_double * 3)]


R1_PATH = (Path(__file__).resolve().parents[1] / "cache/tgm" /
           "BFGoodrich_g-ForceR1_205-50-R15x7__df045992c91e.tgm")
PREFIX = b"""// construction comment
[QuasiStaticAnalysis]
NumNodes = 2 // profile points
GaugePressure = 145000
CarcassTemperature = 348.15
RotationSquared = 0
RotationSquared = 43066.7

[Node] // 0
Geometry=(0.08893,-0.19012,0.0172)
[Node] // 1
Geometry=(0.090401,-0.197036,0.0158)

"""


class NativeCodecTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        path = os.environ.get("RF2_TGM_CODEC_LIBRARY")
        if not path:
            raise unittest.SkipTest("RF2_TGM_CODEC_LIBRARY is not configured")
        cls.dll = ct.CDLL(path)
        cls.dll.rf2_tgm_read_layout.argtypes = [ct.c_char_p, ct.c_size_t, ct.POINTER(Layout)]
        cls.dll.rf2_tgm_read_layout.restype = ct.c_int
        cls.dll.rf2_tgm_read_axes.argtypes = [ct.c_char_p, ct.c_size_t, ct.POINTER(Layout),
                                             ct.POINTER(ct.POINTER(ct.c_double))]
        cls.dll.rf2_tgm_read_axes.restype = ct.c_int
        cls.dll.rf2_tgm_read_profile.argtypes = [ct.c_char_p, ct.c_size_t, ct.c_size_t,
                                                ct.POINTER(ct.c_double), ct.POINTER(ct.c_double)]
        cls.dll.rf2_tgm_read_profile.restype = ct.c_int
        cls.dll.rf2_tgm_read_lookup_scales.argtypes = [ct.c_char_p, ct.c_size_t, ct.POINTER(LookupScales)]
        cls.dll.rf2_tgm_read_lookup_scales.restype = ct.c_int
        cls.dll.rf2_tgm_read_payload.argtypes = [ct.c_char_p, ct.c_size_t, ct.POINTER(Payload)]
        cls.dll.rf2_tgm_read_payload.restype = ct.c_int
        cls.dll.rf2_tgm_replace_payload.argtypes = [ct.c_char_p, ct.c_size_t, ct.POINTER(Payload),
                                                   ct.POINTER(ct.c_void_p), ct.POINTER(ct.c_size_t)]
        cls.dll.rf2_tgm_replace_payload.restype = ct.c_int
        cls.dll.rf2_tgm_payload_free.argtypes = [ct.POINTER(Payload)]
        cls.dll.rf2_tgm_payload_free.restype = None
        cls.dll.rf2_tgm_text_free.argtypes = [ct.c_void_p]
        cls.dll.rf2_tgm_text_free.restype = None

    def read_payload(self, text, expect=0):
        payload = Payload()
        status = self.dll.rf2_tgm_read_payload(text, len(text), ct.byref(payload))
        self.addCleanup(self.dll.rf2_tgm_payload_free, ct.byref(payload))
        self.assertEqual(status, expect)
        return payload

    def write_payload(self, source, payload, expect=0):
        address = ct.c_void_p()
        size = ct.c_size_t()
        status = self.dll.rf2_tgm_replace_payload(source, len(source), ct.byref(payload),
                                                  ct.byref(address), ct.byref(size))
        self.addCleanup(self.dll.rf2_tgm_text_free, address)
        self.assertEqual(status, expect)
        if expect:
            self.assertFalse(address.value)
            self.assertEqual(size.value, 0)
            return None
        self.assertEqual(ct.string_at(address, size.value + 1)[-1:], b"\x00")
        return ct.string_at(address, size.value)

    def test_patch_shapes_and_legacy_section_replacement(self):
        lookup = struct.pack("<64d", *range(64))
        r = struct.pack("<16d", *range(16))
        patch7 = struct.pack("<168f", *range(168))
        patch13 = struct.pack("<312f", *range(312))
        sections = lookup_section(lookup, nodes=2, axis_counts=(1, 1, 2))
        sections += patch_section([PatchCase("PFZ", r, patch13), PatchCase("MID", r, patch7)],
                                  nodes=2, deflection_step=0.001)
        payload = self.read_payload(PREFIX + sections.encode())
        self.assertEqual(payload.layout.node_count, 2)
        self.assertEqual(tuple(payload.layout.axis_counts), (1, 1, 2))
        self.assertEqual(ct.string_at(payload.lookup, payload.lookup_size), lookup)
        self.assertEqual(ct.string_at(payload.patches[0].d, payload.patches[0].d_size), patch7)
        self.assertEqual(ct.string_at(payload.patches[10].d, payload.patches[10].d_size), patch13)
        untouched = b"[Realtime]\nStaticBaseCoefficient=1.6\n"
        old = PREFIX + b"[LookupData]\nBin=remove\n" + untouched + b"[PatchV1]\nD=remove\n"
        result = self.write_payload(old, payload)
        self.assertEqual(result, PREFIX + sections.rstrip("\n").encode() + b"\n" + untouched)
        parsed = self.read_payload(result)
        self.assertEqual(parsed.deflection_step, payload.deflection_step)

    def test_bad_text_sizes_versions_and_checksums(self):
        payload = struct.pack("<64d", *range(64))
        valid = PREFIX + lookup_section(payload, nodes=2, axis_counts=(1, 1, 2)).encode()
        self.read_payload(valid.replace(b"Version=1.103", b"Version=2.103"), expect=3)
        self.read_payload(valid.replace(b"P=*****", b"P=~~~~~", 1), expect=4)
        self.read_payload(valid.replace(b"P=*****", b"P=*****=====", 1), expect=5)
        self.read_payload(valid.replace(b"P=*****", b"P=****+", 1), expect=6)
        self.read_payload(PREFIX, expect=2)
        decoded = self.read_payload(valid)
        changed_count = PREFIX.replace(b"NumNodes = 2", b"NumNodes = 3")
        self.write_payload(changed_count, decoded, expect=5)

    def test_numeric_axes_and_layout_guards(self):
        layout = Layout()
        self.assertEqual(self.dll.rf2_tgm_read_layout(PREFIX, len(PREFIX), ct.byref(layout)), 0)
        rows = [(ct.c_double * count)() for count in layout.axis_counts]
        axes = (ct.POINTER(ct.c_double) * 3)(*rows)
        self.assertEqual(self.dll.rf2_tgm_read_axes(PREFIX, len(PREFIX), ct.byref(layout), axes), 0)
        self.assertEqual(tuple(tuple(row) for row in rows), ((145000.0,), (348.15,), (0.0, 43066.7)))
        for bad in (b"0", b"-1", b"NaN", b"43066,7"):
            data = PREFIX.replace(b"43066.7", bad)
            self.assertEqual(self.dll.rf2_tgm_read_layout(data, len(data), ct.byref(layout)), 4)
        small = Layout(2, (1, 1, 1))
        self.assertEqual(self.dll.rf2_tgm_read_axes(PREFIX, len(PREFIX), ct.byref(small), axes), 5)

    def test_numeric_profile_and_lookup_scales(self):
        tgm = PREFIX.replace(b"NumNodes", b"RealtimeCamberLimit=(15.25)\n"
                             b"TotalInertiaStandard=(7,8,9)\nRingInertiaStandard=(3,4,5)\nNumNodes")
        tgm += (b"[Realtime]\nSizeMultiplier=(1.1, 0.9)\nMassInertiaMultiplier=(1.7,1.3,1.4,1.5)\n"
                b"TemporaryRingMassInertia=(8,9,10,11)\n")
        camber = ct.c_double()
        geometry = (ct.c_double * 6)()
        self.assertEqual(self.dll.rf2_tgm_read_profile(tgm, len(tgm), 2, geometry, ct.byref(camber)), 0)
        self.assertEqual(camber.value, 15.25)
        self.assertEqual(tuple(geometry), (0.08893, -0.19012, 0.0172, 0.090401, -0.197036, 0.0158))
        bad = tgm.replace(b"0.0172", b"1,0172")
        self.assertEqual(self.dll.rf2_tgm_read_profile(bad, len(bad), 2, geometry, ct.byref(camber)), 4)
        scales = LookupScales()
        self.assertEqual(self.dll.rf2_tgm_read_lookup_scales(tgm, len(tgm), ct.byref(scales)), 0)
        self.assertEqual(tuple(scales.coordinate_scales), (1.1, 0.9))
        self.assertEqual(tuple(scales.inertia_multipliers), (1.3, 1.4, 1.5))
        self.assertEqual(scales.has_inertia_override, 1)
        self.assertEqual(tuple(scales.inertia_override), (9, 10, 11))
        self.assertEqual(tuple(scales.source_ring_inertia), (3, 4, 5))
        self.assertEqual(tuple(scales.source_total_inertia), (7, 8, 9))
        bad = tgm.replace(b"RingInertiaStandard", b"UnknownRingInertiaStandard")
        self.assertEqual(self.dll.rf2_tgm_read_lookup_scales(bad, len(bad), ct.byref(scales)), 4)
        ignored = bad.replace(b"(8,9,10,11)", b"(8,9,0,11)")
        self.assertEqual(self.dll.rf2_tgm_read_lookup_scales(ignored, len(ignored), ct.byref(scales)), 0)
        self.assertEqual(scales.has_inertia_override, 0)

    def test_real_r1_roundtrip(self):
        if not R1_PATH.is_file():
            self.skipTest("Local R1 TGM not available")
        original = R1_PATH.read_bytes()
        payload = self.read_payload(original)
        reference = inspect_tgm(R1_PATH)
        self.assertEqual(payload.layout.node_count, 69)
        self.assertEqual(tuple(payload.layout.axis_counts), (5, 3, 4))
        camber = ct.c_double()
        geometry = (ct.c_double * (3 * payload.layout.node_count))()
        self.assertEqual(self.dll.rf2_tgm_read_profile(
            original, len(original), payload.layout.node_count, geometry, ct.byref(camber)), 0)
        self.assertEqual(camber.value, 16.800000000000004)
        self.assertEqual(tuple(geometry[:3]), (0.08893, -0.19012, 0.0172))
        scales = LookupScales()
        self.assertEqual(self.dll.rf2_tgm_read_lookup_scales(original, len(original), ct.byref(scales)), 0)
        self.assertEqual(tuple(scales.coordinate_scales), (1.0, 1.0))
        self.assertEqual(tuple(scales.inertia_multipliers), (1.0, 1.0, 1.0))
        self.assertEqual(scales.has_inertia_override, 0)
        sections = parse_sections(original.decode())
        lookup = native_bytes(decode_lookup_v2(sections["LookupV2"])["payload"])
        self.assertEqual(ct.string_at(payload.lookup, payload.lookup_size), lookup)
        streams = {}
        for line in sections["PatchV1"]:
            if line.endswith(":") and "=" not in line:
                name = line[:-1]
                streams[name] = {"R": [], "D": []}
            else:
                key, value = split_assignment(line)
                if key in ("R", "D"):
                    streams[name][key].append(value)
        for record in reference["patch_cases"]:
            self.assertTrue(record["checksum_matches"])
        for i, name in enumerate(("MID", "LGP", "HGP", "LCT", "HCT", "LRS", "HRS", "NFX", "PFX", "NFZ", "PFZ")):
            actual = payload.patches[i]
            if name in streams:
                self.assertEqual(ct.string_at(actual.r, actual.r_size),
                                 native_bytes(decode_star85("".join(streams[name]["R"]))))
                self.assertEqual(ct.string_at(actual.d, actual.d_size),
                                 native_bytes(decode_star85("".join(streams[name]["D"]))))
            else:
                self.assertEqual(actual.r_size, 0)
                self.assertEqual(actual.d_size, 0)
        self.assertEqual(self.write_payload(original, payload), original)


if __name__ == "__main__":
    unittest.main()
