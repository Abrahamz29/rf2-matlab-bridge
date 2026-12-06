"""Regressions for construction-independent QSA source admission."""

from dataclasses import replace
from pathlib import Path
import struct
import sys
import unittest


ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))

from tyres.reconstruction.qsa_geometry import geometry_from_tgm
from tyres.reconstruction.qsa_initialization import build_mesh
from tyres.reconstruction.qsa_lookup_profile_direction import lookup_profile_from_solved_state
from tyres.reconstruction.tgm_input import Assignment, load_tgm
from tyres.tools.tyre_build_backend import admit_source_model, source_controls
from tyres.tools.tyre_build_grid import source_grid


FIXTURES = ROOT / "tyres/scenarios/qsa_matrix_validation"


def qsa_with(model, **values):
    sections = []
    for section in model.sections:
        if section.name == "QuasiStaticAnalysis":
            fields = tuple(field for field in section.assignments if field.key not in values)
            overrides = tuple(Assignment(section.line, key, str(value)) for key, value in values.items())
            section = replace(section, assignments=fields + overrides)
        sections.append(section)
    return replace(model, sections=tuple(sections))


class SourceAdmissionTests(unittest.TestCase):
    def test_grid_reads_each_construction_and_its_actual_axes(self):
        sport, single = source_grid(FIXTURES / "sport225_onepoint_legacy.tgm")
        r1, grid = source_grid(FIXTURES / "r1_axes_full_nolookup.tgm")
        self.assertEqual(len(single), 1)
        self.assertEqual(len(sport.nodes), 49)
        self.assertEqual(len(r1.nodes), 69)
        self.assertEqual(len(grid), 5 * 3 * 4)
        self.assertEqual(grid[-1], dict(gauge_pressure=r1.axes["GaugePressure"][-1],
                                       temperature=r1.axes["CarcassTemperature"][-1],
                                       rotation_squared=r1.axes["RotationSquared"][-1]))
        self.assertNotEqual(source_controls(sport)[1], source_controls(r1)[1])

    def test_source_controls_use_the_actual_dt_and_acceleration(self):
        r1 = load_tgm(FIXTURES / "r1_210k_348k_0omega.tgm")
        base, _ = source_controls(r1)
        self.assertEqual(base["step_factor"], .13)
        self.assertEqual(base["gas"]["rim_volume"], .01572)
        altered = qsa_with(r1, CalcPointAccel=.5, RimVolume=0)
        different, _ = source_controls(altered)
        self.assertEqual(different["rotational_blend"], .5)
        self.assertEqual(different["gas"]["rim_volume"], 0.)
        self.assertGreater(different["gas"]["moles"], base["gas"]["moles"])

    def test_lookup_profile_follows_outer_mesh_independent_of_layer_count(self):
        model = load_tgm(FIXTURES / "r1_210k_348k_0omega.tgm")
        geometry = geometry_from_tgm(model)
        inner = tuple(node.inner for node in geometry)
        outer = tuple(node.outer for node in geometry)
        admitted = []
        for layers in (2, 3):
            admit_source_model(qsa_with(model, NumLayers=layers, NumSections=14), patch_sweep=True)
            options = dict(section_count=14, layer_count=layers)
            mesh = build_mesh(inner, outer, **options)
            values = lookup_profile_from_solved_state((node.position for node in mesh), inner, outer, **options)
            admitted.append(struct.pack(f"<{len(values)}d", *values))
        self.assertEqual(admitted[0], admitted[1])


if __name__ == "__main__":
    unittest.main()
