"""Bounded packet and code-identity checks for the R1 prefix oracle."""
from __future__ import annotations

import hashlib
import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from tyres.tools.capture_r1_precontact_frame import (RUNTIME_BYTES,
                                                     validate_directory, verify_static)


class PrecontactCaptureTests(unittest.TestCase):
    def test_static_signatures(self):
        report = verify_static()
        self.assertEqual(report["code_signatures"], 7)

    def test_two_packets_same_caller_and_tamper_rejected(self):
        base = "0x7ff600000000"
        runtime = "0x10000000"
        caller = hex(int(base, 16) + 0x7dcff0)
        with TemporaryDirectory() as temp:
            folder = Path(temp)
            for phase in ("entry", "collision"):
                raw = bytes([1 if phase == "entry" else 2]) * RUNTIME_BYTES
                (folder / f"{phase}.bin").write_bytes(raw)
                (folder / f"{phase}-ranges.json").write_text(json.dumps(dict(
                    kind="snapshot", phase=phase, runtime=runtime, address=runtime,
                    thread=123, caller_return=caller, total_bytes=RUNTIME_BYTES,
                    sha256=hashlib.sha256(raw).hexdigest())), encoding="utf-8")
            (folder / "completion.json").write_text(json.dumps(dict(
                kind="complete", runtime=runtime, thread=123, caller_return=caller)),
                encoding="utf-8")
            result = validate_directory(folder, runtime=runtime, base=base)
            self.assertEqual(result["thread"], 123)
            (folder / "collision.bin").write_bytes(b"x" * RUNTIME_BYTES)
            with self.assertRaises(ValueError):
                validate_directory(folder, runtime=runtime, base=base)


if __name__ == "__main__":
    unittest.main()
