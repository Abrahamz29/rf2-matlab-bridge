"""Seven source-derived descriptor areas for native material initialization."""
import math
from .qsa_geometry import geometry_from_tgm
from .runtime_table import find_tread_crossings, select_seven_nodes
from .thermal_material_regions import _lengths, _widths
from .runtime_source_constants import descriptor_area, resolve_source_constants, source_spring_constants
from .tgm_input import strict_numbers


def source_material_areas(model):
    """Reuse native arc-region widths and source inner geometry, without fitting.

    Requires explicit source RealtimeCamberLimit; no constructor default is
    assumed. Mirror/inlay expansion is not implemented and is rejected.
    """
    model.require_valid()
    camber = []
    for section in model.sections:
        # The native reader treats [MirrorNodesAbove] as a section directive;
        # its ComplementPlyAngles assignment does not contain "Mirror".
        section_name = section.name.casefold()
        if 'mirror' in section_name or 'inlay' in section_name:
            raise ValueError('Mirror/inlay source geometry expansion is not implemented')
        for assignment in section.assignments:
            key = assignment.key.casefold()
            if 'mirror' in key or 'inlay' in key:
                raise ValueError('Mirror/inlay source geometry expansion is not implemented')
            if assignment.key == 'RealtimeCamberLimit':
                camber.append(strict_numbers(assignment.raw_value)[0])
    if len(camber) != 1:
        raise ValueError('Exactly one explicit RealtimeCamberLimit required')
    geometry = geometry_from_tgm(model)
    outer = tuple(node.outer for node in geometry)
    inner = tuple(node.inner for node in geometry)
    crossings = find_tread_crossings(outer, camber[0] * 0.017453292519943295)
    samples = select_seven_nodes(outer, *crossings)
    widths0 = _widths(_lengths(outer), *crossings)[1:8]
    widths_e8 = _widths(_lengths(inner), *crossings)[1:8]
    resolved = resolve_source_constants(model)
    size_y = resolved['source']['SizeMultiplier'][1]
    descriptors = []
    for sample, width98, width_a0 in zip(samples, widths_e8, widths0):
        i = sample.index
        trace = descriptor_area(outer_radii=(outer[i][1], outer[i+1][1]),
                                inner_radii=(inner[i][1], inner[i+1][1]),
                                fraction=sample.fraction, size_y=size_y,
                                width98=width98, width_a0=width_a0)
        constants = source_spring_constants(resolved['source'], material_area=trace['area'],
                                           spring_per_area=resolved['spring_per_area'],
                                           damper_per_area=resolved['damper_per_area'])
        descriptors.append(dict(node_index=i, fraction=sample.fraction,
                                width98=width98, width_a0=width_a0,
                                trace=trace, spring_constants=constants))
    return dict(source_sha256=model.sha256, camber_limit_degrees=camber[0],
                crossings=crossings, source_constants=resolved, descriptors=descriptors,
                evidence='source geometry and native descriptor algorithms; Python libm rounding applies')
