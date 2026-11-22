import hashlib
from pathlib import Path
import tempfile
import subprocess
import sys
import unittest

from rf2_reconstruction_inventory import inventory


class InventoryTests(unittest.TestCase):
    def test_repeated_cli_excludes_own_output(self):
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            (root / "source.bin").write_bytes(b"test")
            output = root / "inventory.json"
            command = [sys.executable, "-B", str(Path(__file__).with_name("rf2_reconstruction_inventory.py")), str(root), "--out", str(output)]
            subprocess.run(command, check=True, capture_output=True)
            first = output.read_bytes()
            subprocess.run(command, check=True, capture_output=True)
            self.assertEqual(first, output.read_bytes())

    def test_deterministic_deduplication_and_source_preservation(self):
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            path = root / "sample.tgm"
            data = b"[Node]\n[Node]\n[QuasiStaticAnalysis]\nGaugePressure=100000\n[LookupData]\nBin=00000001\n"
            path.write_bytes(data)
            result = inventory([root, path])
            self.assertEqual(result, inventory([path, root]))
            self.assertEqual(len(result["files"]), 1)
            record = result["files"][0]
            self.assertEqual(record["sha256"], hashlib.sha256(data).hexdigest())
            self.assertEqual(record["tgm"]["section_occurrences"]["Node"], 2)
            self.assertEqual(record["tgm"]["payloads"][0]["decoded_bytes"], 4)
            self.assertEqual(path.read_bytes(), data)

    def test_patch_streams_and_missing_axes(self):
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "sample.tgm"
            path.write_text("[PatchV1]\nR=*****\nD=****+\n")
            tgm = inventory([path])["files"][0]["tgm"]
            self.assertEqual([p["stream"] for p in tgm["payloads"]], ["R", "D"])
            self.assertTrue(all(not values for values in tgm["qsa_axis_declarations"].values()))

    def test_invalid_payload_fails(self):
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "bad.tgm"
            path.write_text("[LookupV2]\nP=abcd\n")
            with self.assertRaises(ValueError):
                inventory([path])


if __name__ == "__main__":
    unittest.main()
