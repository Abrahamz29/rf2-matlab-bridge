"""Verify the M5 input and output coordinate conventions independently of FEBio."""

import json
import math
from pathlib import Path
import sys
import unittest


ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(ROOT / "tyres/febio"))

from build_rolling import build_rolling_deck
from run_handling import operating_conditions, read_scenario
from run_rolling import road_frame


class HandlingDriverTests(unittest.TestCase):
    def test_slip_definitions(self):
        state = operating_conditions({
            "speed_m_s": 9.0, "slip_angle_deg": 10.0, "slip_ratio": -0.02,
            "reference_rolling_radius_m": 0.3,
        })
        self.assertAlmostEqual(math.hypot(state["road_x"], state["road_y"]), 9.0)
        self.assertAlmostEqual(math.degrees(math.atan2(state["road_x"], state["road_y"])), 10.0)
        self.assertAlmostEqual(0.3 * state["angular_speed_rad_s"] / state["road_y"] - 1, -0.02)

    def test_cambered_plane_and_plate_travel(self):
        points = ROOT / "tyres/scenarios/febio"
        tyre = json.loads((points / "synthetic_radial.json").read_bytes())
        deck, mesh = build_rolling_deck(tyre, "tiny", 20, 0, 6, 0.9, 2e8, camber_deg=7.0)
        road = [tuple(map(float, item.text.split(",")))
                for item in deck.findall('Mesh/Nodes[@name="RoadNodes"]/node')]
        normal = mesh["road_normal"]
        dot = lambda coord: sum(a * b for a, b in zip(normal, coord, strict=True))
        height = mesh["road_initial_normal_offset_m"]
        for node in road[4:]:
            self.assertAlmostEqual(dot(node), height, places=12)
        original_gap = min(map(dot, mesh["nodes"])) - height
        self.assertAlmostEqual(original_gap, tyre["operating_point"]["plate_gap_m"], places=12)
        travel = float(deck.find("Step/step[last()]/Rigid/rigid_bc/value").text)
        self.assertAlmostEqual(travel * normal[2], tyre["operating_point"]["plate_travel_m"], places=12)
        self.assertAlmostEqual(mesh["road_final_normal_offset_m"], height + travel * normal[2], places=12)
        planned, _ = read_scenario(points / "synthetic_handling.json")
        self.assertEqual(len(planned), 8)

    def test_forces_and_moments_in_road_coordinates(self):
        theta = math.radians(3.0)
        s, c = math.sin(theta), math.cos(theta)
        # A purely normal road force and a pure axle-frame torque.
        original = {"Fx": s*4000, "Fy": -140, "Fz": c*4000, "Mx": 2, "My": 5, "Mz": 7}
        transformed = road_frame(original, (s, 0, c))
        self.assertEqual(transformed["Fx"], 140)
        self.assertAlmostEqual(transformed["Fy"], 0)
        self.assertAlmostEqual(transformed["Fz"], 4000)
        self.assertEqual(transformed["Mx"], -5)
        self.assertAlmostEqual(transformed["My"], 2*c - 7*s)
        self.assertAlmostEqual(transformed["Mz"], 2*s + 7*c)
        self.assertAlmostEqual(math.hypot(transformed["Mx"], transformed["My"], transformed["Mz"]),
                               math.hypot(2, 5, 7))


if __name__ == "__main__":
    unittest.main()
