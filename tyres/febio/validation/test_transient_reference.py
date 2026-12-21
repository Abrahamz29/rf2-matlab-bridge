"""Verify the time integration and moment shift for native rolling results."""

import json
from pathlib import Path
import sys
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

from compare_transient_rolling import (
    FIELDS, differences, lagrange_wrenches, native_refinement, origin_wrench, pointwise_differences, time_mean, verify,
)

ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(ROOT / "tyres/febio"))

from build_transient import build_deck, build_resume_deck


class TransientReferenceTests(unittest.TestCase):
    def test_native_frictionless_contact_takes_road_normal(self):
        model = json.loads((ROOT / "tyres/scenarios/febio/synthetic_radial.json").read_bytes())
        deck, manifest = build_deck(model, "tiny", frictionless_road_normal=True)
        contact = deck.find("Contact/contact")
        self.assertEqual(contact.get("type"), "sliding-facet-on-facet")
        self.assertIsNone(contact.find("fric_coeff"))
        self.assertEqual(manifest["transient"]["contact"], contact.get("type"))
        with self.assertRaisesRegex(ValueError, "frictionless"):
            build_deck(model, "tiny", mu=0.9, frictionless_road_normal=True)

    def test_native_resume_restores_math_controllers(self):
        model = json.loads((ROOT / "tyres/scenarios/febio/synthetic_radial.json").read_bytes())
        deck, _ = build_deck(model, "tiny", road_x=0.1, camber_deg=2)
        restart = build_resume_deck(deck)
        self.assertEqual(restart.findtext("Archive"), "state.dmp")
        original = {item.get("id"): item.findtext("math")
                    for item in deck.findall("LoadData/load_controller[@type='math']")}
        restored = {item.get("id"): item.findtext("math") for item in restart.findall("LoadData/load_controller")}
        self.assertEqual(restored, original)
        self.assertEqual(len(restored), 4)

    def test_native_friction_can_start_during_spinup(self):
        model = json.loads((ROOT / "tyres/scenarios/febio/synthetic_radial.json").read_bytes())
        deck, manifest = build_deck(model, "tiny", mu=0.9, ramp_friction=True)
        contact = deck.find("Contact/contact/fric_coeff")
        controller = deck.find(f"LoadData/load_controller[@id='{contact.get('lc')}']")
        points = [tuple(map(float, item.text.split(","))) for item in controller.findall("points/pt")]
        self.assertIn((manifest["transient"]["roll_start_s"], 0), points)
        self.assertIn((manifest["transient"]["ramp_end_s"], 1), points)

    def test_lagrange_reference_matches_contact_parameters(self):
        model = json.loads((ROOT / "tyres/scenarios/febio/synthetic_radial.json").read_bytes())
        deck, manifest = build_deck(model, "tiny", mu=0.9, lagrange_plane=True, tangential_penalty=3e8,
                                    contact_angular_subdivisions=8, contact_profile_subdivisions=4)
        contact = deck.find("Contact/contact")
        setup = manifest["transient"]
        self.assertEqual(contact.get("type"), "tyre-lagrange-plane")
        self.assertEqual(setup["friction_activation"], "linear_during_spinup")
        for key in ("angular_subdivisions", "profile_subdivisions"):
            self.assertEqual(int(contact.findtext(key)), setup[key])
        self.assertEqual(float(contact.findtext("tangential_penalty")), setup["tangential_penalty_pa_per_m"])
        self.assertIsNone(deck.find("Output/logfile/surface_data"))
        self.assertIsNone(deck.find("Output/logfile/rigid_body_data[@name='rigid_reactions']"))

    def test_contact_wrench_times_match_the_recorded_increments(self):
        line = "TYRE_LAGRANGE_CONTACT time=0.30000000000000004 Fx=1 Fy=2 Fz=3 Mx=4 My=5 Mz=6 area0=7"
        self.assertEqual(lagrange_wrenches(line, [0.3]), [(1, 2, 3, 4, 5, 6)])
        with self.assertRaisesRegex(ValueError, "every accepted FEBio time"):
            lagrange_wrenches(line, [0.2, 0.3])

    def test_interpolated_complete_windows(self):
        times = [0.0, 0.1, 0.7, 1.5, 2.0, 3.0]
        rows = [(2 * time + 1, 4 - time) for time in times]
        self.assertEqual(time_mean(times, rows, 0.25, 1.25), (2.5, 3.25))
        self.assertEqual(time_mean(times, rows, 1.25, 2.25), (4.5, 2.25))
        with self.assertRaisesRegex(ValueError, "exceeds the logged"):
            time_mean(times, rows, 2.0, 3.1)

    def test_transfer_moment_to_hub_origin(self):
        self.assertEqual(origin_wrench((2, 5, 7, 1, 2, 3), (0, 4, -3)),
                         (2, 5, 7, 44, -4, -5))

    def test_low_signal_uses_absolute_tolerance(self):
        actual = (100.5, 0.5, 3900, 0.02, 10.1, 1.2)
        reference = (100, 0.01, 4000, 0.01, 10, 1)
        errors = differences(actual, reference, 3, 5)
        self.assertIsNone(errors["Fy"]["percent"])
        self.assertTrue(errors["Fy"]["passes"])
        self.assertTrue(errors["Fz"]["passes"])
        self.assertFalse(errors["Mz"]["passes"])

    def test_pointwise_error_keeps_peaks_between_candidate_samples(self):
        def wrench(fz):
            return (0, 0, fz, 0, 0, 0)

        candidate = [(1.0, wrench(100)), (2.0, wrench(100))]
        reference = [(1.0, wrench(100)), (1.25, wrench(110)), (1.75, wrench(90)), (2.0, wrench(100))]
        self.assertEqual(time_mean(*zip(*reference, strict=True), 1.0, 2.0)[2], 100)
        errors = pointwise_differences(candidate, reference)
        self.assertEqual(errors["Fz"]["absolute"], 10)
        self.assertEqual(errors["Fz"]["reference_peak"], 110)
        self.assertAlmostEqual(errors["Fz"]["percent"], 1000 / 110)
        self.assertFalse(errors["Fz"]["passes"])
        self.assertIsNone(errors["Mz"]["percent"])

    def test_native_time_gate_requires_smaller_actual_steps(self):
        with TemporaryDirectory() as output:
            fine, coarse = (Path(output) / name for name in ("fine", "coarse"))
            for path, dt in ((fine, 0.002), (coarse, 0.004)):
                path.mkdir()
                (path / "mesh.json").write_text(json.dumps({
                    "name": "tyre", "operating_point": {}, "angles": [0, 1], "stations": [0, 1],
                    "fractions": [0, 1], "transient": {"dt_s": dt},
                }))
            report = {"status": "settled", "maximum_logged_step_s": 0.002,
                      "second_revolution": dict.fromkeys(FIELDS, 1),
                      "last_revolution_history": [(1.0, (1,)*6), (2.0, (1,)*6)]}
            with patch("compare_transient_rolling.verify", return_value=report):
                self.assertEqual(native_refinement(fine, coarse, report, "time")["status"], "needs_smaller_steps")
                refined = dict(report, maximum_logged_step_s=0.001)
                self.assertEqual(native_refinement(fine, coarse, refined, "time")["status"], "passed")

    def test_native_agreement_requires_matching_model_and_lagrange_quadrature(self):
        with TemporaryDirectory() as output:
            case = Path(output)
            setup = {
                "contact": "tyre-lagrange-plane", "road_id": 1, "rim_id": 2,
                "roll_start_s": 0, "ramp_end_s": 0, "end_s": 3, "period_s": 1, "dt_s": 0.5,
                "angular_speed_rad_s": 20, "road_y_m_s": 6, "mu": 0.9,
                "tangential_penalty_pa_per_m": 2e8, "angular_subdivisions": 8, "profile_subdivisions": 4,
            }
            native = {"name": "tyre", "model_input_sha256": "a" * 64, "operating_point": {}, "transient": setup}
            (case / "mesh.json").write_text(json.dumps(native), encoding="utf-8")
            (case / "console.txt").write_text("N O R M A L   T E R M I N A T I O N\n", encoding="utf-8")
            motion = {t: {1: (0, 0, 0, 0, 6, 0, 0, 0, 0), 2: (0, 0, 0, 0, 0, 0, 20, 0, 0)}
                      for t in (1, 1.5, 2, 2.5, 3)}
            contact = {"model": "coulomb", "mu": 0.9, "road_velocity_m_s": [0, 6],
                       "tangential_penalty_pa_per_m": 2e8, "angular_subdivisions": 8, "profile_subdivisions": 4}
            ale = {"name": "tyre", "model_input_sha256": "b" * 64, "operating_point": {}, "camber_deg": 0,
                   "rolling_contact": contact, "angular_speed_rad_s": 20}
            wrench = (4, 10, 100, 2, 3, 5)
            with (patch("compare_transient_rolling.frames", return_value=motion),
                  patch("compare_transient_rolling.lagrange_wrenches", return_value=[wrench] * len(motion)),
                  patch("compare_transient_rolling.load_case", return_value=(ale, dict(zip(FIELDS, wrench))))):
                with self.assertRaisesRegex(ValueError, "different tyre model inputs"):
                    verify(case, case)
                ale["model_input_sha256"] = native["model_input_sha256"]
                contact["profile_subdivisions"] = 2
                self.assertEqual(verify(case, case)["status"], "needs_matching_contact_inputs")
                contact["profile_subdivisions"] = 4
                report = verify(case, case)
                self.assertEqual(report["status"], "passed")
                self.assertEqual(report["ale_model_input_sha256"], report["model_input_sha256"])


if __name__ == "__main__":
    unittest.main()
