"""Source construction of the two outer material PatchV1 D tables."""

from __future__ import annotations

from .qsa_geometry import geometry_from_tgm
from .runtime_r1_patch_material_tables import f32, read_d_cases, load_multiplier
from .runtime_source_area import source_material_areas
from .runtime_source_thermal import source_thermal_materials
from .thermal_material_regions import _lengths, _widths


def _all_regions(points, crossings):
    lengths = _lengths(points)
    widths = _widths(lengths, *crossings)
    node, fraction = 0, 0.0
    result = []
    for width in widths:
        entries = []
        for _half in range(2):
            distance = width * 0.5
            while True:
                remaining = (1.0 - fraction) * lengths[node]
                taken = min(distance, remaining)
                step = (taken / remaining) * (1.0 - fraction)
                entries.append((node, f32(step * 0.5 + fraction), f32(taken)))
                if distance <= remaining:
                    fraction += step
                    break
                distance -= remaining
                node += 1
                fraction = 0.0
                if node >= len(lengths):
                    raise ValueError('Arc traversal exceeded TGM geometry')
        result.append((width, entries))
    return result


def sidewall_tables(model, tgm_path, *, patch_cases=None):
    """Produce both 1716-float sidewall tables without native inputs."""
    areas = source_material_areas(model)
    geometry = geometry_from_tgm(model)
    points = tuple(n.outer[:2] for n in geometry)
    regions = _all_regions(points, areas['crossings'])
    thermal = source_thermal_materials(model)['materials']
    d = read_d_cases(tgm_path, len(model.nodes)) if patch_cases is None else patch_cases
    multiplier = load_multiplier(model)
    output = []
    for material in (0, 8):
        width, entries = regions[material]
        p = thermal[material]['prepared_inputs']
        area = p['0x20'] * p['0x48']
        scale = f32(area * multiplier)
        values = [0.0] * 1716
        for node, midpoint, length in entries:
            for row in range(156):
                at = node * 156 + row
                for case, dcase in enumerate(d):
                    index = row * 11 + case
                    a, b = dcase[at], dcase[at + 156]
                    interp = f32(f32(f32(b - a) * midpoint) + a)
                    values[index] = f32(f32(interp * length) + values[index])
        reciprocal = f32(1.0 / width)
        scaled = tuple(f32(f32(value * reciprocal) * scale)
                       for value in values)
        output.append(tuple(value if i % 11 == 0
                            else f32(value - scaled[i // 11 * 11])
                            for i, value in enumerate(scaled)))
    return tuple(output)
