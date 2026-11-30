"""Small packet field checks; a first native Case-1 entry is not yet present."""
import struct
import unittest

from tyres.tools.compare_sport_case1_entry_candidates import (
    COUNT, OFFSET, STRIDE, _scalars, _vectors,
)


class Case1EntryCandidateFieldsTest(unittest.TestCase):
    def test_vector_and_contact_word_difference(self):
        raw = bytearray(OFFSET + COUNT*STRIDE)
        vectors = ((0., 0., 0.),) * COUNT
        scalars = (0.,) * COUNT
        self.assertEqual(_vectors(vectors, raw, 0)["exact"], COUNT*3)
        self.assertEqual(_scalars(scalars, raw, 0x90)["exact"], COUNT)
        struct.pack_into("<d", raw, OFFSET + 4*STRIDE + 8, 0.25)
        struct.pack_into("<d", raw, OFFSET + 7*STRIDE + 0x90, 2.)
        force = _vectors(vectors, raw, 0)
        contact = _scalars(scalars, raw, 0x90)
        self.assertEqual((force["exact"], force["first_mismatch"]["node"],
                          force["first_mismatch"]["axis"]), (COUNT*3-1, 4, 1))
        self.assertEqual((contact["exact"], contact["first_mismatch"]["node"]),
                         (COUNT-1, 7))

    def test_nonfinite_native_word_rejected(self):
        raw = bytearray(OFFSET + COUNT*STRIDE)
        struct.pack_into("<d", raw, OFFSET + 0x90, float("nan"))
        with self.assertRaisesRegex(ValueError, "Nonfinite"):
            _scalars((0.,)*COUNT, raw, 0x90)


if __name__ == "__main__":
    unittest.main()
