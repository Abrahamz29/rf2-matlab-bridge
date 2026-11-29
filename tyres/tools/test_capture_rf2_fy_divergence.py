import hashlib
import json
import struct
import tempfile
import unittest
from pathlib import Path

from tyres.tools.capture_rf2_fy_divergence import MAX_PACKET, PHASES, ORDINALS, decode_snapshot, validate_directory


QSA = 0x10000000
CONTROLLER = QSA - 0x16a8
BASE = 0x140000000
STATES = 0x20000000
PROFILE = 0x30000000
SECTIONS = 3
EXPECTED = [(0.25 + i * 0.001, 0.1 + i * 0.001, 0.01) for i in range(69)]


def packet(phase):
    ordinal = ORDINALS[PHASES.index(phase)]
    header = bytearray(0x2a0)
    struct.pack_into("<I", header, 4, (ordinal - 1) & 0xffffffff)
    header[0x40] = 1
    struct.pack_into("<QQ", header, 0x100, PROFILE, PROFILE + 69 * 0x2d0)
    struct.pack_into("<II", header, 0x118, 2, SECTIONS)
    struct.pack_into("<QQ", header, 0x150, STATES, STATES + 69 * 2 * SECTIONS * 0xb0)
    struct.pack_into("<I", header, 0x258, 3)
    struct.pack_into("<3d", header, 0xc8, 0.0, 8.0 * 40.0, 0.0)
    struct.pack_into("<d", header, 0x18, 0.5)
    struct.pack_into("<d", header, 0x28, 0.99)
    for offset,value in ((0x8,7e-6),(0x10,0.13),(0x48,101325.0),(0x60,273.15),(0x68,0.0)):
        struct.pack_into("<d",header,offset,value)
    states = bytearray(69 * 2 * SECTIONS * 0xb0)
    for i in range(69 * 2 * SECTIONS):
        struct.pack_into("<10d", states, i * 0xb0, 1.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.2, 0.0, 0.0, 8.0/(69*2*SECTIONS))
    profile = bytearray(69 * 0x2d0)
    for i, xyz in enumerate(EXPECTED):
        struct.pack_into("<3d", profile, i * 0x2d0, *xyz)
    entries = [(QSA, bytes(header), "qsa_header"), (QSA + 0xa88, struct.pack("<d", 8.0), "total_mass"),
               (QSA + 0xaa8, struct.pack("<d", 6.0), "ring_mass"), (STATES, bytes(states), "states"),
               (CONTROLLER + 0x169c, struct.pack("<I", 9), "display_counter")]
    for i, name in enumerate(("previous_mean", "previous_previous_mean", "reference_mean", "counter", "stagnant_samples")):
        entries.append((BASE + (0x4d1bfb0,0x4d1bfb8,0x4d1bfc0,0x4d1bfc8,0x4d1bfd0)[i],
                        struct.pack("<d" if i < 3 else "<I", 0.0 if i < 3 else 0), name))
    if phase == "start":
        entries.append((PROFILE, bytes(profile), "profile"))
    raw = b"".join(data for _, data, _ in entries)
    ranges = []
    offset = 0
    for address, data, label in entries:
        ranges.append(dict(address=hex(address),offset=offset,size=len(data),label=label))
        offset += len(data)
    meta = dict(kind="snapshot",phase=phase,ordinal=ordinal,thread=17,qsa=hex(QSA),controller=hex(CONTROLLER),
                state_begin=hex(STATES),profile_begin=hex(PROFILE),total_bytes=len(raw),ranges=ranges,
                sha256=hashlib.sha256(raw).hexdigest())
    return meta, raw


class FyDivergenceSchemaTests(unittest.TestCase):
    def test_eight_bound_snapshots(self):
        with tempfile.TemporaryDirectory() as name:
            folder = Path(name)
            for phase in PHASES:
                meta, raw = packet(phase)
                (folder / (phase + "-ranges.json")).write_text(json.dumps(meta))
                (folder / (phase + ".bin")).write_bytes(raw)
            (folder / "completion.json").write_text(json.dumps(dict(kind="complete",qsa=hex(QSA),thread=17,steps_observed=32)))
            before = dict(qsa=hex(QSA),controller=hex(CONTROLLER),loaded_image_base=hex(BASE),profile=[dict(outer=p) for p in EXPECTED],sections=SECTIONS)
            result = validate_directory(folder, before)
            self.assertEqual([x["step_counter"] for x in result["snapshots"]], [0xffffffff, 0, 3, 4, 7, 15, 23, 31])
            self.assertEqual([x["phase"] for x in result["snapshots"]], list(PHASES))
            self.assertEqual(result["snapshots"][0]["max_force_n"], 1.0)

    def test_hash_tamper_rejected(self):
        meta, raw = packet("start")
        with self.assertRaisesRegex(ValueError, "hash"):
            decode_snapshot(meta, raw[:-1] + bytes([raw[-1] ^ 1]), expected_base=hex(BASE), expected_qsa=hex(QSA),
                            expected_controller=hex(CONTROLLER), expected_profile=EXPECTED, sections=SECTIONS)

    def test_phase_ordinal_and_packet_bound(self):
        meta, raw = packet("after16")
        meta["ordinal"] = 24
        with self.assertRaisesRegex(ValueError, "phase/ordinal"):
            decode_snapshot(meta, raw, expected_base=hex(BASE), expected_qsa=hex(QSA),
                            expected_controller=hex(CONTROLLER), expected_profile=EXPECTED, sections=SECTIONS)
        meta, raw = packet("after16")
        oversized = raw + bytes(MAX_PACKET + 1 - len(raw))
        with self.assertRaisesRegex(ValueError, "budget"):
            decode_snapshot(meta, oversized, expected_base=hex(BASE), expected_qsa=hex(QSA),
                            expected_controller=hex(CONTROLLER), expected_profile=EXPECTED, sections=SECTIONS)

    def test_step_and_load_gates(self):
        meta, raw = packet("after5")
        offset = meta["ranges"][0]["offset"]
        changed = bytearray(raw)
        struct.pack_into("<I", changed, offset + 4, 5)
        meta["sha256"] = hashlib.sha256(changed).hexdigest()
        with self.assertRaisesRegex(ValueError, "counter"):
            decode_snapshot(meta, changed, expected_base=hex(BASE),expected_qsa=hex(QSA),expected_controller=hex(CONTROLLER),
                            expected_profile=EXPECTED,sections=SECTIONS)

    def test_operating_point_change_rejected(self):
        with tempfile.TemporaryDirectory() as name:
            folder = Path(name)
            for phase in PHASES:
                meta, raw = packet(phase)
                if phase == "after16":
                    changed = bytearray(raw)
                    struct.pack_into("<d", changed, 0x48, 102000.0)
                    raw = bytes(changed)
                    meta["sha256"] = hashlib.sha256(raw).hexdigest()
                (folder / (phase + "-ranges.json")).write_text(json.dumps(meta))
                (folder / (phase + ".bin")).write_bytes(raw)
            (folder / "completion.json").write_text(json.dumps(dict(kind="complete",qsa=hex(QSA),thread=17,steps_observed=32)))
            before = dict(qsa=hex(QSA),controller=hex(CONTROLLER),loaded_image_base=hex(BASE),profile=[dict(outer=p) for p in EXPECTED],sections=SECTIONS)
            with self.assertRaisesRegex(ValueError, "operating point"):
                validate_directory(folder, before)


if __name__ == "__main__":
    unittest.main()
