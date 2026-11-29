"""Fail-closed schema checks for a bounded native force-stage packet."""
import hashlib
import struct
import unittest

from tyres.tools.capture_rf2_fy_force_stages import (
    MAX_PACKET, PHASES, SOURCE_SHA, STATE_COUNT, TGM_SHA,
    decode_packet, validate_idle, validate_prologue,
)

QSA = 0x10000000
CONTROLLER = QSA - 0x16a8
STATES = 0x20000000
PROFILE = 0x30000000
STEP = 16


def before():
    return dict(source_sha256=SOURCE_SHA, tgm_sha256=TGM_SHA,
                nodes=69, layers=2, sections=210, step_counter=0xffffffff,
                ui_flags={"0x8": 0, "0x23a4": 0, "0x16a0": 0},
                automatic_scheduler={"adaptive_history_stable": True, "before": {"adaptive_history": {"counter": 0}}},
                states=[{"force": (0., 0., 0.), "velocity": (0., 0., 0.),
                         "previous_force": (0., 0., 0.)}] * STATE_COUNT,
                profile=[{"outer": (0.25+i*.001, 0.1+i*.001, .01)} for i in range(69)],
                qsa=hex(QSA), controller=hex(CONTROLLER))


def packet(phase="entry"):
    b = before()
    header = bytearray(0x2a0)
    header[0x40] = 1
    struct.pack_into("<I", header, 4, STEP-1)
    struct.pack_into("<I", header, 0x258, 3)
    struct.pack_into("<II", header, 0x118, 2, 210)
    struct.pack_into("<QQ", header, 0x150, STATES, STATES+STATE_COUNT*0xb0)
    struct.pack_into("<QQ", header, 0x100, PROFILE, PROFILE+69*0x2d0)
    struct.pack_into("<3d", header, 0xc8, 0., 320., 0.)
    state = struct.pack("<10d", 1., 2., 3., 0., 0., 0., .2, .0, .1, 8./STATE_COUNT)+bytes(0xb0-80)
    profile = bytearray(69*0x2d0)
    for i, p in enumerate(b["profile"]):
        struct.pack_into("<3d", profile, i*0x2d0, *p["outer"])
    entries = [(QSA, bytes(header), "qsa_header"), (STATES, state*STATE_COUNT, "states"),
               (QSA+0xa88, struct.pack("<d", 8.), "total_mass")]
    if phase == "entry":
        entries.append((PROFILE, bytes(profile), "profile"))
    ranges=[]
    offset=0
    for address, data, label in entries:
        ranges.append(dict(address=hex(address), offset=offset, size=len(data), label=label))
        offset += len(data)
    raw=b"".join(data for _, data, _ in entries)
    metadata=dict(kind="stage", phase=phase, qsa=hex(QSA), controller=hex(CONTROLLER),
                  target_step=STEP, thread=42, state_begin=hex(STATES),
                  profile_begin=hex(PROFILE), total_bytes=len(raw), ranges=ranges,
                  sha256=hashlib.sha256(raw).hexdigest())
    return metadata, raw, b


class StageSchemaTests(unittest.TestCase):
    def test_known_prologue_required(self):
        self.assertEqual(validate_prologue("488BC45556574154415541564157"), "488bc45556574154415541564157")
        for bad in ("e9"+"11"*13, "00"*14, "123", "z"*28):
            with self.assertRaises(ValueError):
                validate_prologue(bad)

    def test_virgin_idle_required(self):
        b=before()
        validate_idle(b)
        b["states"][0]={"force": (82., 0., 0.), "velocity": (0., 0., 0.), "previous_force": (0., 0., 0.)}
        with self.assertRaisesRegex(ValueError, "zero force"):
            validate_idle(b)
        b=before()
        b["states"][0]={"force": (0., 0., 0.), "velocity": (0., 0., 0.), "previous_force": (1., 0., 0.)}
        with self.assertRaisesRegex(ValueError, "previous force"):
            validate_idle(b)
        b=before()
        b["automatic_scheduler"]["before"]["adaptive_history"]["counter"]=123000
        with self.assertRaisesRegex(ValueError, "scheduler counter"):
            validate_idle(b)

    def test_entry_payload_and_edges(self):
        meta, raw, b=packet()
        self.assertLess(len(raw), MAX_PACKET)
        r=decode_packet(meta, raw, b, STEP)
        self.assertEqual(r["max_force_n"], (14.)**.5)
        self.assertAlmostEqual(r["mean_force_n"], (14.)**.5, places=10)
        self.assertEqual(len(r["edge_force_xyz_n"]), 8*2*4)

    def test_wrong_hash_and_step_rejected(self):
        meta, raw, b=packet("post_bulk")
        with self.assertRaisesRegex(ValueError, "hash"):
            decode_packet(meta, raw[:-1]+bytes([raw[-1]^1]), b, STEP)
        changed=bytearray(raw)
        struct.pack_into("<I", changed, 4, STEP)
        meta["sha256"]=hashlib.sha256(changed).hexdigest()
        with self.assertRaisesRegex(ValueError, "counter"):
            decode_packet(meta, changed, b, STEP)


if __name__ == "__main__":
    unittest.main()
