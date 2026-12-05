"""Build the ten runtime PatchV1 axis reciprocals from TGM R headers."""

from __future__ import annotations

import math


AXES = (
    ('LGP', 'MID', 'HGP', 2, '11d8', '11e0', '11e8'),
    ('LCT', 'MID', 'HCT', 3, '11f0', '11f8', '1200'),
    ('LRS', 'MID', 'HRS', 4, '1208', '1210', '1218'),
    ('NFX', 'MID', 'PFX', 7, None, '1220', '1228'),
    ('NFZ', 'MID', 'PFZ', 8, None, '1230', '1238'),
)


def patch_axis_controls(cases) -> dict[str, float]:
    """Return 9ae430 +11d8..1238 scales, preserving native divisions.

    `cases` are the eleven decoded PatchV1 cases from TGM container schema.
    Force-axis centres are zero, so their centre is consumed by the runtime
    diagnostics +12e8/+12f0 rather than stored in this control block.
    """
    indexed = {case['name']: case for case in cases}
    required = {'MID','LGP','HGP','LCT','HCT','LRS','HRS',
                'NFX','PFX','NFZ','PFZ'}
    if set(indexed) != required or len(cases) != len(required):
        raise ValueError('Eleven unique PatchV1 R cases required')
    output = {}
    for (low_name, center_name, high_name, column, center_key,
         low_key, high_key) in AXES:
        low, center, high = (indexed[name]['r_f64'][column]
                             for name in (low_name, center_name, high_name))
        if not all(math.isfinite(x) for x in (low, center, high)) or \
                not low < center < high:
            raise ValueError('Ordered finite PatchV1 axis required')
        if center_key is not None:
            output[center_key] = center
        output[low_key] = 1.0 / (low - center)
        output[high_key] = 1.0 / (high - center)
    return output
