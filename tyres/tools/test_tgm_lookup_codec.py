"""Lossless codec checks, including original encoded TGM streams."""
import csv
import tempfile
import random
import unittest
from pathlib import Path

from tgm_lookup_extract import (
    decode_star85, encode_star85, decode_word_views, parse_sections,
    split_assignment, export_lookup, write_words_csv, write_matrix_csv,
)


class Star85Tests(unittest.TestCase):
    def test_known_vectors(self):
        for word, encoded in [(0, "*****"), (1, "****+"), (85, "***+*")]:
            payload = word.to_bytes(4, "big")
            self.assertEqual(decode_star85(encoded), payload)
            self.assertEqual(encode_star85(payload), encoded)
        self.assertEqual(encode_star85(b""), "")
        self.assertEqual(decode_star85(""), b"")

    def test_bit_patterns(self):
        rng = random.Random(397)
        words = [0, 0xffffffff, 0x80000000, 0x7fc00000, 0x7f800000]
        words += [rng.getrandbits(32) for _ in range(1000)]
        payload = b"".join(word.to_bytes(4, "big") for word in words)
        self.assertEqual(decode_star85(encode_star85(payload)), payload)

    def test_invalid_encoded_data(self):
        for encoded in ["*", "****", "******", "!****", "****\x7f", "~~~~~"]:
            with self.subTest(encoded=encoded), self.assertRaises(ValueError):
                decode_star85(encoded)

    def test_truncated_words_rejected(self):
        for size in [1, 2, 3, 5, 6, 7]:
            for function in [encode_star85, decode_word_views]:
                with self.subTest(size=size, function=function.__name__), self.assertRaises(ValueError):
                    function(bytes(size))

    def test_word_views_preserve_special_bits(self):
        payload = bytes.fromhex("800000007fc000007f800000ffffffff")
        views = decode_word_views(payload)
        self.assertEqual(b"".join(bytes.fromhex(row["hex"]) for row in views), payload)
        self.assertEqual([row["byte_offset"] for row in views], [0, 4, 8, 12])

    def test_qsa_mapping_requires_opt_in(self):
        axes = {"GaugePressure": [100000, 200000], "CarcassTemperature": [300], "RotationSquared": [0]}
        payload = bytes.fromhex("3f80000040000000")
        sections = {"LookupV2": ["P=" + encode_star85(payload)]}
        for assumed in [False, True]:
            with self.subTest(assumed=assumed), tempfile.TemporaryDirectory() as temp:
                root = Path(temp)
                result = export_lookup(root / "source.tgm", root, sections, axes, assumed)
                self.assertEqual(result["qsa_record_order_status"], "assumed" if assumed else "unknown")
                self.assertEqual(result["matrix_csv"] is not None, assumed)
                self.assertEqual((root / "lookup_matrix_float32_be.csv").exists(), assumed)
                with (root / "lookup_words.csv").open(newline="") as handle:
                    rows = list(csv.DictReader(handle))
                self.assertEqual(rows[0]["gauge_pressure_pa"], "100000" if assumed else "")
                self.assertEqual(rows[0]["record_index"], "0" if assumed else "")
                self.assertEqual(rows[1]["byte_offset"], "4")

    def test_patch_words_have_no_qsa_labels(self):
        with tempfile.TemporaryDirectory() as temp:
            path = Path(temp) / "patch.csv"
            write_words_csv(path, decode_word_views(bytes(8)), {})
            with path.open(newline="") as handle:
                rows = list(csv.DictReader(handle))
            self.assertTrue(all(row["record_index"] == "" for row in rows))
            self.assertFalse(write_matrix_csv(Path(temp) / "matrix.csv", decode_word_views(bytes(8)), {}))

    def test_real_tgm_streams(self):
        source = Path(__file__).resolve().parents[1] / "input/tgm/G_9.2-20.0-13x10_Soft_Slick_1975.tgm"
        sections = parse_sections(source.read_text(encoding="utf-8"))
        for section, key in [("LookupV2", "P"), ("PatchV1", "R"), ("PatchV1", "D")]:
            with self.subTest(section=section, key=key):
                encoded = "".join(value for line in sections[section]
                                  for field, value in [split_assignment(line)] if field == key)
                self.assertTrue(encoded)
                self.assertEqual(encode_star85(decode_star85(encoded)), encoded)


if __name__ == "__main__":
    unittest.main()
