"""M1 mesh checks, independent of the FEBio executable and the sweep formulas."""

from collections import Counter
from copy import deepcopy
from itertools import product
import math
from pathlib import Path
import sys
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from mesh import build_mesh


CONFIG = {
    "profile": [
        {"s": 0.00, "inner_m": [-0.073, 0.200], "outer_m": [-0.082, 0.200]},
        {"s": 0.27, "inner_m": [-0.080, 0.274], "outer_m": [-0.091, 0.277]},
        {"s": 0.50, "inner_m": [0.000, 0.310], "outer_m": [0.000, 0.325]},
        {"s": 0.73, "inner_m": [0.080, 0.274], "outer_m": [0.091, 0.277]},
        {"s": 1.00, "inner_m": [0.073, 0.200], "outer_m": [0.082, 0.200]},
    ],
    "layers": [
        {"name": "Body", "thickness_fraction": 0.60, "rubber": "base"},
        {"name": "Belt", "thickness_fraction": 0.12, "rubber": "belt",
         "start_s": 0.29, "end_s": 0.71, "fill_rubber": "base", "subdivisions": 2},
        {"name": "Tread", "thickness_fraction": 0.28, "rubber": "tread"},
    ],
    "mesh": {"sectors": 12, "near_sectors": 6, "near_half_angle_rad": 0.5,
             "profile_intervals": 4},
}
SIGNS = ((-1, -1, -1), (1, -1, -1), (1, 1, -1), (-1, 1, -1),
         (-1, -1, 1), (1, -1, 1), (1, 1, 1), (-1, 1, 1))
FACES = ((3, 2, 1, 0), (4, 5, 6, 7), (0, 1, 5, 4),
         (1, 2, 6, 5), (2, 3, 7, 6), (3, 0, 4, 7))


def subtract(a, b):
    return tuple(x - y for x, y in zip(a, b))


def dot(a, b):
    return sum(x * y for x, y in zip(a, b))


def cross(a, b):
    return (a[1] * b[2] - a[2] * b[1], a[2] * b[0] - a[0] * b[2],
            a[0] * b[1] - a[1] * b[0])


def jacobian(xyz, u, v, w):
    """Direct trilinear shape-function derivatives in the natural cube."""
    derivatives = [(a * (1 + b*v) * (1 + c*w) / 8,
                    b * (1 + a*u) * (1 + c*w) / 8,
                    c * (1 + a*u) * (1 + b*v) / 8) for a, b, c in SIGNS]
    du, dv, dw = ([dot(coord, d) for coord in xyz] for d in zip(*derivatives))
    return dot(du, cross(dv, dw))


class MeshTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.mesh = build_mesh(CONFIG)

    def test_jacobians_and_volume(self):
        mesh = self.mesh
        q = 1 / math.sqrt(3)
        gauss = tuple(product((-q, q), repeat=3))
        minimum = math.inf
        volume = 0.0
        for cell in mesh.elements:
            xyz = tuple(zip(*(mesh.nodes[n - 1] for n in cell.nodes)))
            corners = [jacobian(xyz, *pt) for pt in SIGNS]
            quadrature = [jacobian(xyz, *pt) for pt in gauss]
            minimum = min(minimum, *corners, *quadrature)
            volume += sum(quadrature)
        self.assertGreater(minimum, 0)
        self.assertTrue(math.isclose(minimum, mesh.min_jacobian_m3, rel_tol=1e-11))
        self.assertTrue(math.isclose(volume, mesh.volume_m3, rel_tol=1e-11))

    def test_boundary_and_seam(self):
        m = self.mesh
        self.assertEqual(len(m.nodes), 12 * 9 * 5)
        self.assertEqual(len(m.elements), 12 * 8 * 4)
        count = Counter()
        for ident, cell in enumerate(m.elements, 1):
            self.assertEqual(cell.id, ident)
            self.assertEqual(len(set(cell.nodes)), 8)
            self.assertEqual(cell.nodes[0], m.node_id(cell.i, cell.j, cell.k))
            self.assertEqual(cell.nodes[1], m.node_id(cell.i + 1, cell.j, cell.k))
            for face in FACES:
                count[tuple(sorted(cell.nodes[n] for n in face))] += 1
        self.assertEqual(set(count.values()), {1, 2})
        boundary = {tuple(sorted(face)) for face in m.inside + m.exterior}
        self.assertEqual(len(boundary), 2 * 12 * 8)
        for j, bead in ((0, m.bead_start), (8, m.bead_end)):
            self.assertEqual(set(bead), {m.node_id(i, j, k) for i in range(12) for k in range(5)})
            for i, k in product(range(12), range(4)):
                boundary.add(tuple(sorted(m.node_id(a, j, b)
                                          for a, b in product((i, i + 1), (k, k + 1)))))
        self.assertEqual({face for face, hits in count.items() if hits == 1}, boundary)
        self.assertEqual(m.node_id(-1, 1, 1), m.node_id(11, 1, 1))
        self.assertEqual(m.node_id(12, 1, 1), m.node_id(0, 1, 1))

    def test_axes_and_surface_orientation(self):
        m = self.mesh
        for cell in m.elements:
            a, b = cell.e_circ, cell.e_meridian
            self.assertAlmostEqual(dot(a, a), 1.0)
            self.assertAlmostEqual(dot(b, b), 1.0)
            self.assertAlmostEqual(dot(a, b), 0.0)
            xyz = [m.nodes[n - 1] for n in cell.nodes]
            self.assertGreater(dot(a, subtract(xyz[1], xyz[0])), 0)
            self.assertGreater(dot(b, subtract(xyz[3], xyz[0])), 0)
            self.assertGreater(dot(cross(a, b), subtract(xyz[4], xyz[0])), 0)
        for inner, outer in zip(m.inside, m.exterior, strict=True):
            for face, opposite in ((inner, outer), (outer, inner)):
                a, b, _, d = (m.nodes[n - 1] for n in face)
                outward = cross(subtract(b, a), subtract(d, a))
                self.assertGreater(dot(outward, subtract(a, m.nodes[opposite[-1] - 1])), 0)

    def test_grading_and_layer_boundaries(self):
        m = self.mesh
        widths = [b - a for a, b in zip(m.angles, m.angles[1:] + (m.angles[0] + math.tau,))]
        self.assertAlmostEqual(m.angles[3], 0)
        self.assertAlmostEqual(m.nodes[m.node_id(3, 4, 4) - 1][2], -0.325)
        self.assertAlmostEqual(m.angles[0], -0.5)
        self.assertAlmostEqual(m.angles[6], 0.5)
        for width in widths[:6]:
            self.assertAlmostEqual(width, 1 / 6)
        for w, mirrored in zip(widths[6:9], widths[11:8:-1]):
            self.assertAlmostEqual(w, mirrored)
        self.assertTrue(widths[5] < widths[6] < widths[7] < widths[8])
        self.assertAlmostEqual(sum(widths), math.tau)
        self.assertEqual(m.stations, (0, 0.25, 0.27, 0.29, 0.5, 0.71, 0.73, 0.75, 1))
        for cell in m.elements:
            self.assertEqual(cell.layer, (0, 1, 1, 2)[cell.k])
            self.assertEqual(cell.active, cell.layer != 1 or cell.j in (3, 4))

    def test_uniform_far_arc_if_near_sectors_are_wider(self):
        config = deepcopy(CONFIG)
        config["mesh"].update(near_half_angle_rad=2.0)
        angles = build_mesh(config).angles
        for a, b in zip(angles[6:], angles[7:] + (angles[0] + math.tau,)):
            self.assertAlmostEqual(b - a, (math.tau - 4.0) / 6)

    def test_refine_profile_range_preserves_material_and_geometry(self):
        base = self.mesh
        config = deepcopy(CONFIG)
        config["mesh"]["profile_refinement"] = [0.27, 0.73, 2]
        refined = build_mesh(config)
        self.assertEqual(refined.angles, base.angles)
        self.assertEqual(refined.fractions, base.fractions)
        self.assertTrue(set(base.stations) < set(refined.stations))
        self.assertTrue(all(0.27 < value < 0.73 for value in set(refined.stations) - set(base.stations)))
        self.assertAlmostEqual(refined.volume_m3, base.volume_m3, places=12)
        for cell in refined.elements:
            mid = (refined.stations[cell.j] + refined.stations[cell.j + 1])/2
            self.assertEqual(cell.active, cell.layer != 1 or 0.29 <= mid < 0.71)

    def test_coarsen_profile_outside_preserves_contact_stations_and_anchors(self):
        config = deepcopy(CONFIG)
        config["mesh"]["profile_intervals"] = 24
        base = build_mesh(config)
        config["mesh"]["profile_coarsening"] = [0.35, 0.65, 2]
        coarse = build_mesh(config)
        start = max(s for s in base.stations if s <= 0.35)
        end = min(s for s in base.stations if s >= 0.65)
        self.assertTrue(set(coarse.stations) < set(base.stations))
        self.assertEqual(tuple(s for s in coarse.stations if start <= s <= end),
                         tuple(s for s in base.stations if start <= s <= end))
        anchors = {point["s"] for point in config["profile"]} | {0.29, 0.71}
        self.assertLessEqual(anchors, set(coarse.stations))
        for left, right in zip(coarse.stations, coarse.stations[::-1], strict=True):
            self.assertAlmostEqual(left + right, 1)
        self.assertEqual(coarse.angles, base.angles)
        self.assertEqual(coarse.fractions, base.fractions)
        self.assertAlmostEqual(coarse.volume_m3, base.volume_m3, places=12)
        for cell in coarse.elements:
            mid = (coarse.stations[cell.j] + coarse.stations[cell.j + 1])/2
            self.assertEqual(cell.active, cell.layer != 1 or 0.29 <= mid < 0.71)

    def test_coarsening_retains_explicit_refinement_boundaries(self):
        config = deepcopy(CONFIG)
        config["mesh"].update(profile_intervals=24, profile_refinement=[0.13, 0.87, 2],
                              profile_coarsening=[0.4, 0.6, 8])
        self.assertLessEqual({0.13, 0.87}, set(build_mesh(config).stations))

    def test_uniform_polygonal_shell(self):
        m = build_mesh({
            "profile": [{"s": 0, "inner_m": [-0.1, 0.30], "outer_m": [-0.1, 0.31]},
                        {"s": 1, "inner_m": [0.1, 0.30], "outer_m": [0.1, 0.31]}],
            "layers": [{"name": "Wall", "rubber": "base", "thickness_fraction": 1}],
            "mesh": {"sectors": 8, "profile_intervals": 2},
        })
        expected = 0.2 * 8 / 2 * math.sin(math.tau / 8) * (0.31**2 - 0.30**2)
        self.assertTrue(math.isclose(m.volume_m3, expected, rel_tol=1e-12))

    def test_invalid_inputs(self):
        for section, index, change in (
            ("mesh", None, {"sectors": 2}),
            ("mesh", None, {"near_sectors": 11}),  # one far arc exceeds pi
            ("mesh", None, {"near_half_angle_rad": math.pi}),
            ("mesh", None, {"profile_intervals": 0}),
            ("mesh", None, {"profile_refinement": [0.27, 0.73, 1.5]}),
            ("mesh", None, {"profile_coarsening": [0.27, 0.73, 1.5]}),
            ("profile", 1, {"s": 0.5}),
            ("profile", 1, {"inner_m": [math.nan, 0.3]}),
            ("profile", 2, {"outer_m": [0, -0.3]}),
            ("profile", 2, {"outer_m": [0, 0.25]}),  # crossing profile boundaries
            ("layers", 1, {"thickness_fraction": 0.2}),
            ("layers", 1, {"fill_rubber": ""}),
            ("layers", 1, {"subdivisions": 0}),
            ("layers", 1, {"start_s": 0.8}),
            ("layers", 2, {"name": "Body"}),
        ):
            with self.subTest(section=section, change=change):
                config = deepcopy(CONFIG)
                target = config[section] if index is None else config[section][index]
                target.update(change)
                with self.assertRaises(ValueError):
                    build_mesh(config)
        # A reversed but simple boundary must also fail the signed Jacobian test.
        config = deepcopy(CONFIG)
        for p in config["profile"]:
            p["inner_m"], p["outer_m"] = p["outer_m"], p["inner_m"]
        with self.assertRaisesRegex(ValueError, "Jacobian"):
            build_mesh(config)


if __name__ == "__main__":
    unittest.main()
