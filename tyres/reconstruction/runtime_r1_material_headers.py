"""Source-derived scalar header fields of nine R1 runtime materials.

Each material record has a 0x228-byte scalar/header prefix before PatchV1 D.
All 69 binary64 slots are independently derived for each of the nine regions.
"""

from __future__ import annotations

from .runtime_contact_load import source_normal_damping_from_tgm
from .runtime_source_area import source_material_areas
from .runtime_source_constants import source_spring_constants
from .runtime_source_friction import source_adhesion_material, source_friction_inputs
from .runtime_source_sector_weight import (source_sector_bulk_weights,
    source_sector_removed_materials)
from .runtime_source_thermal import source_thermal_materials


def material_header_fields(model):
    """Return nine maps offset→source binary64 value, no native inputs."""
    thermal = source_thermal_materials(model)
    weights = source_sector_bulk_weights(thermal)
    removed = source_sector_removed_materials(model, thermal)
    areas = source_material_areas(model)
    friction = source_friction_inputs(model)
    damping = source_normal_damping_from_tgm(model)
    resolved = areas['source_constants']
    rows = []
    for index, row in enumerate(thermal['materials']):
        values = {int(key, 16): value for key, value in
                  row['prepared_inputs'].items()}
        values.update({int(key, 16): value for key, value in
                       row['fields'].items()})
        values[0x98] = weights[index]
        values.update({int(key, 16): value for key, value in
                       removed[index].items()})
        if 1 <= index <= 7:
            descriptor = areas['descriptors'][index - 1]
            spring = descriptor['spring_constants']
            area = descriptor['trace']['area']
            normal_damping = damping['materials'][index - 1]['material_220']
        else:
            # Sidewalls bypass the seven-element vertical damping multiplier.
            # Their separate D tables are built by runtime_r1_patch_sidewalls.
            area = values[0x20] * values[0x48]
            spring = source_spring_constants(
                resolved['source'], material_area=area,
                spring_per_area=resolved['spring_per_area'],
                damper_per_area=resolved['damper_per_area'])
            damper_middle = resolved['source']['BaseDamperPerUnitArea'][1]
            normal_damping = max(1e-9, damper_middle *
                                 (area if resolved['damper_per_area'] else 1.0)) * 0.5
        for key in ('1d8', '1e0', '1e8'):
            values[int(key, 16)] = spring['material_' + key]
        adhesion = source_adhesion_material(
            friction, material_area=area,
            static_diffusive_adhesion=friction['source']['StaticDiffusiveAdhesion'],
            sliding_diffusive_adhesion=friction['source']['SlidingDiffusiveAdhesion'])
        values.update({int(key, 16): value for key, value in
                       adhesion['fields'].items()})
        values[0x220] = normal_damping
        for offset in range(0x1f0, 0x220, 8):
            values[offset] = 0.0  # 9ae430.c:1422–1427 constructor writes
        if any(offset < 0 or offset + 8 > 0x228 or offset % 8
               for offset in values):
            raise ValueError('Material scalar outside 0x228 header')
        rows.append(values)
    if len(rows) != 9:
        raise ValueError('Nine source material headers required')
    return tuple(rows)
