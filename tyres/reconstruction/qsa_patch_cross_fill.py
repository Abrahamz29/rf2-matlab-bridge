"""Source-derived cross-profile fill of one completed PatchV1 contact case.

Input is ten test records, each profile x 13 circumferential samples x four
double fields. The routine only fills zero-density samples; it does not
generate the contact tests or the later smoothed D values.
"""

from __future__ import annotations

import math
from typing import Sequence


def fill_patch_contact_records(
    records: Sequence[Sequence[Sequence[Sequence[float]]]],
) -> tuple[tuple[tuple[tuple[float, ...], ...], ...], ...]:
    """Copy missing sample records from the native nearest-direction search.

    The last test's density (+0x18) gates each source. For every zero at the
    target, the source searches the inward profile direction, excluding the
    far endpoint. It tries the target circumferential sample first, then up
    to twelve samples forward for indices 0..5 or backward for 6..12. On a
    hit, all four doubles are copied from that sample in each of ten tests.
    Earlier fills are visible to later searches because traversal is in place.
    """
    if len(records) != 10 or len(records[0]) < 3:
        raise ValueError("Expected ten tests and at least three profile nodes")
    count = len(records[0])
    if any(len(test) != count for test in records):
        raise ValueError("Unequal profile counts")
    if any(len(profile) != 13 or any(len(sample) != 4 for sample in profile)
           for test in records for profile in test):
        raise ValueError("Expected thirteen samples of four doubles per profile")
    if not all(math.isfinite(v) for test in records for profile in test
               for sample in profile for v in sample):
        raise ValueError("Finite sample fields required")

    result = [[[list(sample) for sample in profile] for profile in test]
              for test in records]
    for profile in range(count):
        direction = 1 if profile < count // 2 else -1
        far_endpoint = count - 1 if direction > 0 else 0
        for circum in range(13):
            if result[9][profile][circum][3] != 0.0:
                continue
            for offset in range(13):
                candidate_circum = (circum +
                                    (offset if circum <= 5 else 13 - offset)) % 13
                candidate_profile = profile + direction
                found = False
                while candidate_profile != far_endpoint:
                    if result[9][candidate_profile][candidate_circum][3] > 0.0:
                        for test in range(10):
                            result[test][profile][circum] = list(
                                result[test][candidate_profile][candidate_circum])
                        found = True
                        break
                    candidate_profile += direction
                if found:
                    break
    return tuple(tuple(tuple(tuple(sample) for sample in profile)
                       for profile in test) for test in result)
