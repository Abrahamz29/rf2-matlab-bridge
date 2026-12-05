"""TGM-derived material +0x98 bulk-mass weight for sector temperature.

ModMode 9ae430 writes the five-factor product at pdVar28[0x13]. The runtime
sector thermal reducer sums nine surface temperatures weighted by this bulk
mass per angular cell. Tread mass is stored separately at material +0xa0.
"""
from __future__ import annotations

import math

from .qsa_geometry import geometry_from_tgm
from .tgm_input import strict_numbers


def source_sector_bulk_weights(source_thermal: dict) -> tuple[float, ...]:
    rows = source_thermal['materials']
    if len(rows) != 9 or [row['index'] for row in rows] != list(range(9)):
        raise ValueError('Nine ordered TGM-derived material regions required')
    weights = []
    for row in rows:
        fields = row['prepared_inputs']
        descriptor = row['descriptor']
        width = (fields['0x0'] + fields['0x8']) * 0.5
        density = descriptor[0x18]
        arc = (fields['0x28'] + fields['0x30']) * 0.5
        thickness = descriptor[0x10]
        # Native 9ae430.c:1340-1342 groups these multiplications exactly.
        weight = ((width * density) * arc) * thickness
        if not math.isfinite(weight) or weight <= 0:
            raise ValueError('Positive finite bulk-mass weight required')
        weights.append(weight)
    return tuple(weights)


def source_sector_temperature_normalizer(weights: tuple[float, ...]) -> float:
    """Return runtime +0x3f0 from eight sectors of nine material weights.

    Native 9ae430 accumulates each material weight times nine in each of the
    eight sectors. Preserve the left-associated accumulation order.
    """
    if len(weights) != 9 or not all(math.isfinite(x) and x > 0 for x in weights):
        raise ValueError('Nine positive finite bulk-mass weights required')
    total = 0.0
    for _ in range(8):
        for weight in weights:
            total = total + weight * 9.0
    return 1.0 / total


def source_sector_removed_materials(model, source_thermal: dict) -> tuple[dict[str, float], ...]:
    """Produce static +68/a0/a8/b0 for all nine thermal material regions.

    +a0 is mass per remaining tread-depth metre. +a8 and +b0 locate that
    material mass at its native cross-section reference X and radius.
    """
    rows = source_thermal['materials']
    if len(rows) != 9 or [row['index'] for row in rows] != list(range(9)):
        raise ValueError('Nine ordered TGM-derived material regions required')
    geometry = geometry_from_tgm(model)
    sizes = [strict_numbers(assignment.raw_value, 2)
             for section in model.sections for assignment in section.assignments
             if assignment.key == 'SizeMultiplier']
    if len(sizes) != 1:
        raise ValueError('One explicit SizeMultiplier pair required')
    size_x, size_y = sizes[0]
    output = []
    for row in rows:
        d = row['descriptor']
        p = row['prepared_inputs']
        node_index = row['node_index']
        node_fraction = row['fraction']
        total_thickness = d[0x10] + d[0x60]
        inverse = 1.0 / total_thickness
        remaining_depth = (d[0x60] - p['0x78']) - p['0x88']
        depth_fraction = (total_thickness - remaining_depth * 0.5) * inverse
        inner = geometry[node_index].inner
        inner_next = geometry[node_index + 1].inner
        outer = geometry[node_index].outer
        outer_next = geometry[node_index + 1].outer
        inner_x = ((inner_next[0] - inner[0]) * node_fraction + inner[0]) * size_x
        outer_x_unscaled = ((outer_next[0] - outer[0]) * node_fraction + outer[0])
        inner_radius = ((inner_next[1] - inner[1]) * node_fraction + inner[1]) * size_y
        outer_radius = ((outer_next[1] - outer[1]) * node_fraction + outer[1]) * size_y
        inner_arc = p['0x28']
        outer_arc_delta = p['0x48'] - inner_arc
        inner_width = p['0x0']
        outer_width_delta = p['0x20'] - inner_width
        mass_per_depth = ((depth_fraction * outer_arc_delta + inner_arc) *
                          d[0x68] *
                          (outer_width_delta * depth_fraction + inner_width))
        x = ((outer_x_unscaled * size_x - inner_x) * depth_fraction + inner_x)
        radius = (outer_radius - inner_radius) * depth_fraction + inner_radius
        result = {'68': remaining_depth, 'a0': mass_per_depth,
                  'a8': x, 'b0': radius}
        if not all(math.isfinite(value) for value in result.values()):
            raise ValueError('Nonfinite removed-material constants')
        output.append(result)
    return tuple(output)
