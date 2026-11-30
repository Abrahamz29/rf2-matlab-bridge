"""Bounded packet and code-identity checks for the R1 prefix oracle."""
from __future__ import annotations

import hashlib
import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from tyres.tools.capture_r1_precontact_frame import (
    ANALYSIS_SHA, EXPECTED_SOURCE, R1_SHA, RUNTIME_BYTES,
    expected_config, instrumented_script, validate_directory, verify_static,
)
from tyres.tools.compare_r1_precontact_samecall import validate_provenance


class PrecontactCaptureTests(unittest.TestCase):
    def test_manifest_binds_hook_and_same_preflight_allocation(self):
        before = {"pid": 123, "loaded_image_base": "0x7ff600000000",
                  "runtime_contacts": {"runtime": "0x10000000"},
                  "source_sha256": EXPECTED_SOURCE, "tgm_sha256": R1_SHA}
        config = expected_config(before)
        manifest = {"pid": 123, "configuration": config,
                    "source_sha256": EXPECTED_SOURCE, "tgm_sha256": R1_SHA,
                    "static_gate": {"analysis_sha256": ANALYSIS_SHA},
                    "script_sha256": hashlib.sha256(
                        instrumented_script(config).encode()).hexdigest()}
        self.assertEqual(validate_provenance(before, manifest), config)
        changed = {**manifest, "script_sha256": "0" * 64}
        with self.assertRaisesRegex(ValueError, "script/manifest"):
            validate_provenance(before, changed)
        changed = {**manifest, "configuration": {**config, "runtime": "0x10000008"}}
        with self.assertRaisesRegex(ValueError, "script/manifest"):
            validate_provenance(before, changed)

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
