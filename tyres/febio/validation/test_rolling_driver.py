"""Verify the bracketing and result handling used by the rolling CLI."""

import json
from pathlib import Path
import sys
from tempfile import TemporaryDirectory
from types import SimpleNamespace
import unittest
from unittest.mock import patch


ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(ROOT / "tyres/febio"))

from build_rolling import build_rolling_deck, load_friction_table
from run_rolling import bracketed_root, contact_result, run_febio


class RollingDriverTests(unittest.TestCase):
    def test_force_and_torque_brackets(self):
        solved_speed = bracketed_root(lambda speed: 500.0 * (19.01 - speed), 17.0, 21.0, 0.01, 12)
        solved_distance = bracketed_root(lambda distance: 200000.0 * (distance - 0.035),
                                         0.02, 0.04, 0.01, 12, "vertical force")
        self.assertAlmostEqual(solved_speed, 19.01)
        self.assertAlmostEqual(solved_distance, 0.035)
        near_endpoint = bracketed_root(lambda speed: (speed**3 - 1.01**3), 1.0, 3.0, 1e-8, 16)
        self.assertAlmostEqual(near_endpoint, 1.01)
        with self.assertRaisesRegex(ValueError, "No axle torque bracket"):
            bracketed_root(lambda speed: speed, 1.0, 2.0, 0.01, 10)
        with self.assertRaisesRegex(ValueError, "does not identify"):
            bracketed_root(lambda speed: 0.0, 1.0, 2.0, 0.01, 10, reject_indeterminate=True)

    def test_last_contact_result(self):
        start = "TYRE_ALE_CONTACT_RESIDUAL Fx=0 Fy=0 Fz=0 Mx=0 area0=0 max_penetration=0 stick=0 slip=0 dissipation_W=0"
        loaded = "TYRE_ALE_CONTACT_RESIDUAL Fx=1 Fy=-200 Fz=4000 Mx=-50 area0=0.01 max_penetration=0.0005 stick=8 slip=12 dissipation_W=8"
        ending = "N O R M A L   T E R M I N A T I O N"
        text = f"{start} time=0 limited=0\n{loaded} time=2.99999999999999 limited=2\n{ending}\n"
        self.assertEqual(contact_result(text, 3)["Mx"], -50.0)
        self.assertEqual(contact_result(text, 3)["limited"], 2)
        with self.assertRaisesRegex(ValueError, "missing at the final"):
            contact_result(text, 4)
        with self.assertRaisesRegex(ValueError, "normal termination"):
            contact_result(text.replace(ending, ""), 3)

    def test_linear_thread_count_reaches_openmp(self):
        def finish(command, **kwargs):
            self.assertEqual(kwargs["env"]["OMP_NUM_THREADS"], "4")
            self.assertEqual(kwargs["env"]["OPENBLAS_NUM_THREADS"], "1")
            kwargs["stdout"].write(b"N O R M A L   T E R M I N A T I O N\n")
            return SimpleNamespace(returncode=0)

        with TemporaryDirectory() as output:
            case = Path(output)
            plugin = case / "tyre_m0.dll"
            plugin.touch()
            args = SimpleNamespace(plugin=plugin, linear_threads=4)
            with patch("run_rolling.subprocess.run", side_effect=finish):
                run_febio(case, args, Path("febio4.exe"), {"OMP_NUM_THREADS": "1"}, ["-i", "model.feb"])
            self.assertIn("<nprocs>4</nprocs>", (case / "config.xml").read_text())

    def test_table_export_and_material_geometry(self):
        fixtures = ROOT / "tyres/scenarios/febio"
        tyre = json.loads((fixtures / "synthetic_radial.json").read_bytes())
        table = load_friction_table(fixtures / "synthetic_friction_table.json")
        deck, manifest = build_rolling_deck(tyre, "tiny", 20, 0, 6, None, 2e8, table)
        contact = deck.find("Contact/contact")
        self.assertEqual(contact.get("type"), "tyre-ale-plane")
        self.assertIsNone(contact.find("fric_coeff"))
        coefficients = list(map(float, contact.findtext("friction_coefficients").split(",")))
        self.assertEqual(coefficients, table["coefficients"])
        self.assertEqual(manifest["rolling_contact"]["model"], "tabulated_coulomb")
        self.assertEqual({bc.findtext("dof") for bc in deck.findall("Boundary/bc")}, {"x", "y", "z"})
        self.assertIsNone(deck.find("Output/logfile/rigid_body_data"))

        refined, refined_manifest = build_rolling_deck(tyre, "tiny", 20, 0, 6, 0.9, 2e8,
                                                       contact_angular_subdivisions=3, contact_profile_subdivisions=4)
        for key, n in (("angular_subdivisions", 3), ("profile_subdivisions", 4)):
            self.assertEqual(refined.findtext(f"Contact/contact/{key}"), str(n))
            self.assertEqual(refined_manifest["rolling_contact"][key], n)
        self.assertEqual(refined_manifest["angles"], manifest["angles"])
        self.assertEqual(refined_manifest["stations"], manifest["stations"])


if __name__ == "__main__":
    unittest.main()
