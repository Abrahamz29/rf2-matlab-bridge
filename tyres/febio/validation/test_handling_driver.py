"""Verify the M5 input and output coordinate conventions independently of FEBio."""

import json
import math
from pathlib import Path
import sys
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch


ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(ROOT / "tyres/febio"))

from build_rolling import build_rolling_deck
from check_m5 import verify, verify_native, verify_tyre
from compare_rolling_mesh import COMPONENTS, batch_fingerprint, compare, compare_batches, inspect_batch_progress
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

    def test_batch_refinement_uses_peak_over_the_curve(self):
        with TemporaryDirectory() as output:
            coarse, fine = (Path(output) / name for name in ("coarse", "fine"))
            for folder, angles, loads in ((coarse, [0, 1], (98, 3)), (fine, [0, 0.5, 1, 1.5], (100, 0))):
                folder.mkdir()
                (folder / "handling.csv").write_text("name\nleft\ncentre\n")
                (folder / "report.json").write_text(json.dumps({
                    "status": "passed", "completed": 2, "model_input_sha256": "tyre",
                    "scenario_sha256": "scenario", "plugin_sha256": "plugin",
                }))
                for name, load in zip(("left", "centre"), loads, strict=True):
                    case = folder / name
                    case.mkdir()
                    (case / "mesh.json").write_text(json.dumps({
                        "name": "tyre", "operating_point": {}, "camber_deg": 0, "mesh_profile": len(angles),
                        "angles": angles, "stations": [0, 1], "fractions": [0, 1], "angular_speed_rad_s": 20,
                        "rolling_contact": {"road_velocity_m_s": [0, 6]},
                    }))
                    wrench = dict.fromkeys(COMPONENTS, 0)
                    wrench.update(Fy=load, Fz=4000)
                    (case / "report.json").write_text(json.dumps({"road_frame": wrench}))
            report = compare_batches(coarse, fine, axis="angular")
            lateral = report["curves"]["handling"]["components"]["Fy"]
            self.assertEqual(lateral["worst_point"], "centre")
            self.assertEqual(lateral["difference_percent"], 3)
            self.assertEqual(report["status"], "passed")

            request = {"model_input_sha256": "tyre", "scenario_sha256": "scenario", "plugin_sha256": "plugin"}
            for folder, count in ((coarse, 2), (fine, 4)):
                path = folder / "handling-request.json"
                path.write_text(json.dumps(dict(request, mesh_overrides={"sectors": count})))
            first = coarse / "left/report.json"
            saved = first.read_bytes()
            first.unlink()
            progress = inspect_batch_progress(coarse, fine, axis="angular")
            self.assertEqual(progress["status"], "pending")
            self.assertEqual(progress["compared_points"], ["centre"])
            self.assertEqual(progress["expected_points"], 2)

            centre = coarse / "centre/report.json"
            original = json.loads(centre.read_bytes())
            changed = dict(original, road_frame=dict(original["road_frame"], Fy=3.1, Mz=0.06))
            centre.write_text(json.dumps(changed))
            progress = inspect_batch_progress(coarse, fine, axis="angular")
            self.assertEqual(progress["status"], "needs_refinement")
            first.write_bytes(saved)
            full = compare_batches(coarse, fine, axis="angular")
            self.assertEqual(progress["finer_batch_sha256"], full["finer_batch_sha256"])
            self.assertEqual(full["status"], "needs_refinement")
            self.assertEqual({row["component"] for row in progress["breaches"]}, {"Fy", "Mz"})
            for breach in progress["breaches"]:
                final = full["curves"]["handling"]["components"][breach["component"]]
                for field in ("peak_reference", "absolute_difference", "difference_percent"):
                    self.assertEqual(breach[field], final[field])
            centre.write_text(json.dumps(original))
            (coarse / "handling-request.json").write_text(json.dumps(dict(request, scenario_sha256="other",
                                                                          mesh_overrides={"sectors": 2})))
            with self.assertRaisesRegex(ValueError, "same scenario, tyre and solver request"):
                inspect_batch_progress(coarse, fine, axis="angular")
            with self.assertRaisesRegex(ValueError, "only the profile mesh axis"):
                compare_batches(coarse, fine, axis="profile")
            for folder, travel in ((coarse, 0.031), (fine, 0.033)):
                path = folder / "centre/mesh.json"
                manifest = json.loads(path.read_text())
                manifest["operating_point"] = {"plate_travel_m": travel, "gauge_pressure_pa": 190000}
                path.write_text(json.dumps(manifest))
            with self.assertRaisesRegex(ValueError, "identical operating inputs"):
                compare(coarse / "centre", fine / "centre")
            controlled = compare(coarse / "centre", fine / "centre", vertical_load=4000)
            self.assertEqual(controlled["vertical_load_target_n"], 4000)
            with self.assertRaisesRegex(ValueError, "reach the target normal load"):
                compare(coarse / "centre", fine / "centre", vertical_load=3900)
            fine_manifest = fine / "centre/mesh.json"
            coarse_manifest = coarse / "centre/mesh.json"
            identities = {"model_input_sha256": "tyre", "plugin_sha256": "plugin"}
            integration = json.loads(coarse_manifest.read_text()) | identities
            coarse_manifest.write_text(json.dumps(integration))
            integration["rolling_contact"]["angular_subdivisions"] = 2
            fine_manifest.write_text(json.dumps(integration))
            quadrature = compare(coarse / "centre", fine / "centre", axis="contact")
            self.assertEqual(quadrature["changed_axes"], ["contact"])
            self.assertEqual(quadrature["angular_contact_subdivisions"], {"coarser": 1, "finer": 2})
            self.assertEqual({key: quadrature[key] for key in identities}, identities)
            integration["rolling_contact"]["angular_subdivisions"] = 1
            integration["rolling_contact"]["profile_subdivisions"] = 3
            integration["plugin_sha256"] = "other"
            fine_manifest.write_text(json.dumps(integration))
            transverse = compare(coarse / "centre", fine / "centre", axis="contact-profile")
            self.assertEqual(transverse["profile_contact_subdivisions"], {"coarser": 1, "finer": 3})
            self.assertNotIn("plugin_sha256", transverse)

    def test_m5_requires_verified_contact_setting_in_both_mesh_checks(self):
        with TemporaryDirectory() as output:
            folder = Path(output)
            identities = {"model_input_sha256": "tyre", "plugin_sha256": "plugin"}
            curves = {"centre": "handling"}
            expected_scenario = "scenario", curves
            (folder / "report.json").write_text(json.dumps({
                "status": "passed", "model": "tyre", "scenario_sha256": "scenario",
                "completed": 1, "curves": curves, **identities,
            }))
            (folder / "handling.csv").write_text("name\ncentre\n")
            fingerprint = batch_fingerprint(folder)
            reports = [{"status": "passed", "model": "tyre", "changed_axes": [axis],
                        "angular_contact_subdivisions": {"finer": n}, "finer_batch_sha256": fingerprint, **identities}
                       for axis, n in (("angular", 1), ("profile", 8), ("contact", 8))]
            def qualified(scenario=expected_scenario):
                return verify_tyre(folder, reports, scenario)["passed"]

            with patch("check_m5.handling_coverage", return_value={"multiple_loads": True}):
                self.assertFalse(qualified())
                reports[0]["angular_contact_subdivisions"]["finer"] = 8
                self.assertTrue(qualified())
                with patch("check_m5.m5_scenario_identity", return_value=expected_scenario):
                    self.assertTrue(verify_tyre(folder, reports)["passed"])
                self.assertFalse(qualified(("different scenario", curves)))
                self.assertFalse(qualified(("scenario", {**curves, "other": "handling"})))
                self.assertFalse(qualified(("scenario", {"centre": "lateral"})))
                for report in reports:
                    report["profile_contact_subdivisions"] = {"finer": 3}
                self.assertFalse(qualified())
                reports.append(dict(reports[-1], changed_axes=["contact-profile"]))
                self.assertTrue(qualified())
                reports[-1]["plugin_sha256"] = "different plugin"
                self.assertFalse(qualified())
                reports[-1]["plugin_sha256"] = identities["plugin_sha256"]
                reports[-2].pop("model_input_sha256")
                self.assertFalse(qualified())
                reports[-2].update(identities)
                (folder / "handling.csv").write_text("name\ncentre\n\n")
                self.assertFalse(qualified())

    def test_m5_requires_independent_native_refinement(self):
        with TemporaryDirectory() as output:
            report = Path(output) / "reference-verification.json"
            components = {key: {"passes": True} for key in ("Fx", "Fy", "Fz", "Mx", "My", "Mz")}
            refinement = {"status": "passed", "deviations": components, "pointwise_deviations": components}
            result = {"status": "passed", "ale_vs_native": components, "ale_vs_native_pointwise": components,
                      "time_refinement": refinement}
            report.write_text(json.dumps(result))
            self.assertFalse(verify_native(report)["passed"])
            result["mesh_refinement"] = {"status": "passed"}
            report.write_text(json.dumps(result))
            self.assertFalse(verify_native(report)["passed"])
            result["mesh_refinement"] = refinement
            report.write_text(json.dumps(result))
            self.assertTrue(verify_native(report)["passed"])

    def test_m5_native_reference_must_belong_to_a_verified_construction(self):
        with TemporaryDirectory() as output:
            folder = Path(output)
            manifest = folder / "evidence.json"
            manifest.write_text(json.dumps({
                "tyres": [{"handling": name, "mesh": []} for name in ("radial", "compact")],
                "native": ["native.json"],
            }))
            radial = {"model": "radial", "model_input_sha256": "a" * 64, "passed": True}
            compact = {"model": "compact", "model_input_sha256": "b" * 64, "passed": True}
            components = {key: {"passes": True} for key in ("Fx", "Fy", "Fz", "Mx", "My", "Mz")}
            refinement = {"status": "passed", "deviations": components, "pointwise_deviations": components}
            result = {"status": "passed", "model": "radial", "ale_vs_native": components,
                      "ale_vs_native_pointwise": components, "time_refinement": refinement, "mesh_refinement": refinement}
            native = folder / "native.json"

            def gate():
                native.write_text(json.dumps(result))
                with patch("check_m5.verify_tyre", side_effect=[radial, compact]):
                    return verify(manifest)

            self.assertEqual(gate()["status"], "needs_evidence")
            result.update(model_input_sha256="c" * 64, ale_model_input_sha256="c" * 64)
            self.assertEqual(gate()["status"], "needs_evidence")
            result["model_input_sha256"] = radial["model_input_sha256"]
            self.assertEqual(gate()["status"], "needs_evidence")
            result["ale_model_input_sha256"] = radial["model_input_sha256"]
            self.assertEqual(gate()["status"], "passed")
            compact["model_input_sha256"] = radial["model_input_sha256"]
            self.assertEqual(gate()["verified_constructions"], 1)


if __name__ == "__main__":
    unittest.main()
