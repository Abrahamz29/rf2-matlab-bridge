"""Source-record regression for the Sport225 one-point legacy diagnostic."""
from pathlib import Path
import unittest

from tyres.tools.build_sport225_onepoint_legacy import (
    AXES, LEGACY_STRIDE, SOURCE, derive,
)
from tyres.tools.tgm_container_schema import native_bytes
from tyres.tools.tgm_lookup_extract import decode_lookup_data, parse_qsa_axes, parse_sections


class SportLegacyOnePointTests(unittest.TestCase):
    def test_selected_record_is_bitwise_original_and_axes_match(self):
        if not SOURCE.exists():
            self.skipTest("Sport225 source cache is unavailable")
        source = SOURCE.read_bytes()
        output, report = derive(source)
        original = parse_sections(source.decode("utf-8-sig"))
        derived = parse_sections(output.decode("utf-8-sig"))
        self.assertEqual(parse_qsa_axes(derived["QuasiStaticAnalysis"]),
                         {key: [value] for key, value in AXES.items()})
        original_bytes = native_bytes(decode_lookup_data(original["LookupData"])["payload"])
        derived_bytes = native_bytes(decode_lookup_data(derived["LookupData"])["payload"])
        offset = report["original_record_index"] * LEGACY_STRIDE
        self.assertEqual(derived_bytes, original_bytes[offset:offset + LEGACY_STRIDE])
        self.assertIsNone(decode_lookup_data(derived["LookupData"])["checksum"])


if __name__ == "__main__":
    unittest.main()
