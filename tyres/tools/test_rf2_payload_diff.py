from pathlib import Path
import tempfile
import unittest

from rf2_payload_diff import compare_files, compare_stream


class DiffTests(unittest.TestCase):
    def test_offsets_and_partial_word(self):
        result = compare_stream(bytes.fromhex("0000000100000002"), bytes.fromhex("000000010000000301"))
        self.assertTrue(result["length_changed"])
        self.assertEqual(result["changes"], [
            {"byte_offset": 4, "word_index": 1, "before_hex": "00000002", "after_hex": "00000003", "before_bytes": 4, "after_bytes": 4},
            {"byte_offset": 8, "word_index": 2, "before_hex": None, "after_hex": "01", "before_bytes": 0, "after_bytes": 1}])

    def test_missing_is_distinct_from_empty(self):
        self.assertEqual(compare_stream(None, b"")["status"], "added")
        self.assertEqual(compare_stream(b"", None)["status"], "removed")
        self.assertEqual(compare_stream(b"", b"")["status"], "identical")

    def test_file_formats_are_not_conflated(self):
        with tempfile.TemporaryDirectory() as folder:
            a, b = Path(folder) / "a.tgm", Path(folder) / "b.tgm"
            a.write_text("[LookupData]\nBin=00000000\n[PatchV1]\nR=*****\n")
            b.write_text("[LookupV2]\nP=*****\n[PatchV1]\nR=****+\n")
            result = compare_files(a, b)
            self.assertEqual(result["streams"]["LookupData"]["status"], "removed")
            self.assertEqual(result["streams"]["LookupV2"]["status"], "added")
            self.assertEqual(result["streams"]["PatchV1.R"]["changes"][0]["after_hex"], "00000001")
            self.assertEqual(compare_files(a, a)["streams"]["LookupData"]["changes"], [])


if __name__ == "__main__":
    unittest.main()
