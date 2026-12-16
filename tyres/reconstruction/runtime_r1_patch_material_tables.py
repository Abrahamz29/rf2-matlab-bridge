"""TGM PatchV1 D to seven R1 runtime material tables (source candidate)."""

from __future__ import annotations

import math
import struct

from .patch_legacy_expand import expand_payload
from .qsa_geometry import geometry_from_tgm
from .runtime_source_area import source_material_areas
from .thermal_material_regions import _lengths, _widths
from .tgm_input import strict_numbers


def f32(value):
    return struct.unpack('<f', struct.pack('<f', value))[0]


def read_d_cases(tgm_path, nodes):
    from tyres.tools.tgm_lookup_extract import parse_sections, split_assignment, decode_star85
    def native_bytes(transport):
        if len(transport) % 4:
            raise ValueError('Incomplete PatchV1 transport word')
        return b''.join(transport[i:i + 4][::-1]
                        for i in range(0, len(transport), 4))
    cases = {}
    current = None
    for line in parse_sections(tgm_path.read_text(encoding='utf-8',
                                                  errors='replace'))['PatchV1']:
        value = line.strip()
        if value.endswith(':') and '=' not in value:
            current = value[:-1]
            cases[current] = ''
        elif current is not None:
            key, value = split_assignment(line)
            if key == 'D':
                cases[current] += value
    expected = ('MID','LGP','HGP','LCT','HCT','LRS','HRS',
                'NFX','PFX','NFZ','PFZ')
    if tuple(cases) != expected:
        raise ValueError('PatchV1 case order changed')
    return decode_d_payloads((native_bytes(decode_star85(data)) for data in cases.values()), nodes)


def decode_d_payloads(payloads, nodes):
    """Unpack the eleven runtime D tables from admitted little-endian bytes."""
    output = []
    for data in payloads:
        if len(data) == nodes * 12 * 7 * 4:
            data = expand_payload(data, nodes=nodes)
        if len(data) != nodes * 12 * 13 * 4:
            raise ValueError('PatchV1 D shape mismatch')
        output.append(struct.unpack('<' + str(nodes * 156) + 'f', data))
    if len(output) != 11:
        raise ValueError('Eleven PatchV1 D payloads required')
    return tuple(output)


def patch_arc_regions(points, crossings):
    """Split each of the nine material regions by half and profile segment."""
    lengths = _lengths(points)
    widths = _widths(lengths, *crossings)
    node = 0
    fraction = 0.0
    regions = []
    for region, width in enumerate(widths):
        entries = []
        for half in range(2):
            distance = width * 0.5
            while True:
                remaining = (1.0 - fraction) * lengths[node]
                taken = min(distance, remaining)
                step = (taken / remaining) * (1.0 - fraction) if remaining > 0 else 0.0
                midpoint = step * 0.5 + fraction
                entries.append((node, midpoint, taken))
                if distance <= remaining:
                    fraction += step
                    break
                distance -= remaining
                node += 1
                fraction = 0.0
                if node >= len(lengths):
                    # The sums of the nine widths and of the source segments
                    # may round differently at the final sidewall endpoint.
                    if region == 8 and half == 1 and distance <= 1e-12 * sum(lengths):
                        break
                    raise ValueError('Arc traversal exceeded source geometry')
        regions.append((width, tuple(entries)))
    return tuple(regions)


def arc_contributions(points, crossings):
    """Return the seven tread regions of the common PatchV1 traversal."""
    return patch_arc_regions(points, crossings)[1:8]


def load_multiplier(model):
    values = [a.raw_value
              for section in model.sections if section.name == 'Realtime'
              for a in section.assignments
              if a.key == 'LoadVsDeflectionMultiplier']
    if len(values) > 1:
        raise ValueError('Duplicate LoadVsDeflectionMultiplier')
    if not values:
        return 1.0  # 0b2580.c param_1[0x11]
    raw = values[0].strip()
    return strict_numbers(raw, 1 if raw.startswith('(') else None)[0]


def material_tables(model, tgm_path, *, load_vs_deflection_multiplier=None, patch_cases=None):
    """Construct seven 12×13×11 float32 tables without native inputs.

    Each eleven-value runtime row stores MID, then ten case differences to MID.
    The region average is formed on absolute PatchV1 D values first; the
    case differences are rounded after the material-area multiplication.
    """
    model.require_valid()
    geometry = geometry_from_tgm(model)
    areas = source_material_areas(model)
    points = tuple(n.outer[:2] for n in geometry)
    regions = arc_contributions(points, areas['crossings'])
    d = read_d_cases(tgm_path, len(model.nodes)) if patch_cases is None else patch_cases
    multiplier = (load_multiplier(model) if load_vs_deflection_multiplier is None
                  else float(load_vs_deflection_multiplier))
    if not math.isfinite(multiplier) or multiplier < 0:
        raise ValueError('Finite nonnegative load multiplier required')
    result = []
    for descriptor, (width, entries) in zip(areas['descriptors'], regions):
        area = descriptor['trace']['area']
        scale = f32(area * multiplier)
        sums = [0.0] * 1716
        for node, midpoint, length in entries:
            weight = f32(length)
            fraction = f32(midpoint)
            for row in range(156):
                offset = node * 156 + row
                for case, values in enumerate(d):
                    index = row * 11 + case
                    a, b = values[offset], values[offset + 156]
                    interpolated = f32(f32(f32(b - a) * fraction) + a)
                    sums[index] = f32(f32(interpolated * weight) + sums[index])
        reciprocal = f32(1.0 / width)
        averaged = [f32(value * reciprocal) for value in sums]
        scaled = tuple(f32(value * scale) for value in averaged)
        packed = tuple(value if index % 11 == 0
                       else f32(value - scaled[index // 11 * 11])
                       for index, value in enumerate(scaled))
        result.append(packed)
    if len(result) != 7 or any(len(row) != 1716 or
                               not all(math.isfinite(x) for x in row)
                               for row in result):
        raise ValueError('Incomplete finite source PatchV1 material tables')
    return tuple(result)
