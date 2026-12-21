"""Verify sharing, controller replacement and isolation of loaded FEBio cases."""
from contextlib import redirect_stderr
import csv
from io import StringIO
import json
import math
from pathlib import Path
import sys
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch
from xml.etree import ElementTree as ET


ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(ROOT / "tyres/febio"))

from build_rolling import build_rolling_deck
from run_handling import footprint_groups, main, operating_conditions
from run_rolling import write_restart


MODEL = ROOT / "tyres/scenarios/febio/synthetic_radial.json"


class FootprintReuseTests(unittest.TestCase):
    def test_group_only_identical_static_states(self):
        tyre = json.loads(MODEL.read_bytes())
        op = tyre["operating_point"]
        first = dict(name="first", slip_ratio=0.1)
        same = dict(name="same", camber_deg=0, temperature_k=op["temperature_k"], slip_angle_deg=2)
        tilted = dict(name="tilted", camber_deg=-2)
        tilted_again = dict(name="tilted_again", camber_deg=-2, speed_m_s=12)
        points = [first, tilted, same, tilted_again, dict(name="opposite", camber_deg=2)]
        for key in ("gauge_pressure_pa", "temperature_k", "plate_travel_m"):
            points.append({"name": key, key: op[key]*1.01})
        self.assertEqual(footprint_groups(tyre, points), [[first, same], [tilted, tilted_again]])

    def test_inflation_path_remains_separate(self):
        tyre = json.loads(MODEL.read_bytes())
        deck, _ = build_rolling_deck(tyre, "tiny", 20, -0.5, 6, 0.6, 2e8)
        ramp = deck.find("Step/step[last()]/Control/solver/angular_speed").get("lc")
        for axis, target in (("road_x", -0.5), ("road_y", 6)):
            node = deck.find(f"Contact/contact/{axis}")
            self.assertEqual((node.get("lc"), float(node.text)), (ramp, target))
        with TemporaryDirectory() as output:
            path = Path(output)
            case = path / "case"
            case.mkdir()
            for name in ("model.log", "model.xplt", "state.dmp", "nodes.csv"):
                (path / name).touch()
            write_restart(case, deck, path)
            restart = ET.parse(case / "restart.feb")
            self.assertIsNone(restart.find("LoadData"))
            self.assertEqual(len(restart.findall("Step/step")), 2)

    def test_shared_checkpoint_and_independent_workers(self):
        points = [dict(name="first", speed_m_s=6), dict(name="second", speed_m_s=7,
                  slip_angle_deg=-3, slip_ratio=0.1), dict(name="alone", speed_m_s=8, camber_deg=2),
                  dict(name="first-copy", curve="another-curve", speed_m_s=6),
                  dict(name="second-copy", speed_m_s=7, slip_angle_deg=-3, slip_ratio=0.1)]
        with TemporaryDirectory() as directory:
            root = Path(directory)
            out = root / "batch"
            scenario = root / "scenario.json"
            scenario.write_text(json.dumps({"schema_version": 1, "points": points}))
            binary = root / "native-build/bin/febio4.exe"
            binary.parent.mkdir(parents=True)
            binary.touch()
            calls = []
            interrupt_second = True

            def finish(case, args, exe, env, inputs):
                calls.append(case.name)
                if "-dump=2" in inputs:
                    deck = ET.parse(case / "model.feb")
                    self.assertEqual(deck.find("Step/step[last()]").get("name"), "Footprint")
                    for axis in ("road_x", "road_y"):
                        node = deck.find(f"Contact/contact/{axis}")
                        self.assertEqual(float(node.text), 1)
                        curve = deck.find(f"LoadData/load_controller[@id='{node.get('lc')}']")
                        self.assertEqual(float(curve.findtext("points/pt[last()]").split(",")[1]), 0)
                    for name in ("model.log", "model.xplt", "state.dmp", "nodes.csv"):
                        (case / name).write_text("loaded")
                    return ""
                if case.name == "alone":
                    self.assertEqual(inputs[:2], ["-i", "model.feb"])
                else:
                    self.assertEqual(inputs[:2], ["-r", "restart.feb"])
                    self.assertEqual((case / "nodes.csv").read_text(), "loaded")
                    self.assertEqual((case / "state.dmp").read_text(), "loaded")
                    (case / "state.dmp").write_text(case.name)
                if case.name == "second" and interrupt_second:
                    raise RuntimeError("Stopped before the rolling point completed")
                return ("TYRE_ALE_CONTACT_RESIDUAL Fx=0 Fy=0 Fz=100 Mx=0 My=0 Mz=0 area0=1 "
                        "max_penetration=0.001 stick=1 slip=0 dissipation_W=0 time=3\n"
                        "N O R M A L   T E R M I N A T I O N\n")

            command = ["run_handling.py", "--toolchain", str(root), "--plugin", str(binary),
                       "--model", str(MODEL), "--scenario", str(scenario), "--reference-radius-m", "0.3",
                       "--reuse-footprint", "--jobs", "2"]
            balance = {"force_error_n": 0.0, "moment_error_nm": 0.0}
            with patch("run_handling.build_cache_value", return_value=sys.executable), \
                    patch("run_rolling.run_febio", side_effect=finish), patch("run_rolling.bead_balance", return_value=balance):
                with patch.object(sys, "argv", [*command, "--out", str(out)]), self.assertRaises(SystemExit) as failed:
                    main()
                self.assertEqual(failed.exception.code, 1)
                self.assertCountEqual(calls, ["group-001", "first", "second", "alone", "second-copy"])
                self.assertTrue((out / "second/state.dmp").is_file())
                self.assertFalse((out / "second/report.json").exists())

                resumed = root / "resumed"
                calls.clear()
                interrupt_second = False
                restart_command = [*command, "--out", str(resumed), "--resume-from", str(out)]
                with patch.object(sys, "argv", restart_command):
                    main()
                self.assertEqual(calls, ["second"])
                self.assertFalse((out / "second/report.json").exists())

                wrong = root / "wrong"
                changed = [*command, "--out", str(wrong), "--resume-from", str(out), "--profile-intervals", "9"]
                with patch.object(sys, "argv", changed), redirect_stderr(StringIO()) as errors, \
                        self.assertRaises(SystemExit) as rejected:
                    main()
                self.assertEqual(rejected.exception.code, 2)
                self.assertIn("must match the source batch", errors.getvalue())
                self.assertFalse(wrong.exists())

            out = resumed
            report = json.loads((out / "report.json").read_text())
            self.assertEqual(report["reused_points"], ["first", "alone", "first-copy", "second-copy"])
            self.assertEqual(report["completed"], len(points))
            self.assertEqual(report["curves"]["first-copy"], "another-curve")
            with (out / "handling.csv").open(newline="", encoding="utf-8") as stream:
                rows = {row.pop("name"): row for row in csv.DictReader(stream)}
            self.assertEqual(set(rows), {point["name"] for point in points})
            self.assertEqual(rows["first"], rows["first-copy"])
            duplicate = json.loads((out / "first-copy/report.json").read_text())
            self.assertEqual(duplicate["case"], "first-copy")
            self.assertEqual(duplicate["equivalent_case"], "first")
            independently_run = json.loads((out / "second-copy/report.json").read_text())
            self.assertNotIn("equivalent_case", independently_run)
            (out / "first-copy/state.dmp").write_text("changed only this case")
            self.assertEqual((out / "first/state.dmp").read_text(), "first")
            source = "_footprints/group-001"
            self.assertEqual(report["footprint_checkpoints"], {
                "first": source, "second": source, "first-copy": source, "second-copy": source,
            })
            self.assertEqual((out / source / "state.dmp").read_text(), "loaded")
            self.assertFalse((out / "alone/restart.feb").exists())
            for point in points[:2]:
                expected = operating_conditions(dict(point, reference_rolling_radius_m=0.3))
                case = out / point["name"]
                restart = ET.parse(case / "restart.feb")
                self.assertEqual(len(restart.findall("Step/step")), 1)
                self.assertEqual(restart.findtext("Step/step/Control/plot_level"), "PLOT_NEVER")
                omega = restart.find("Step/step/Control/solver/angular_speed")
                self.assertAlmostEqual(float(omega.text), expected["angular_speed_rad_s"])
                road = ET.parse(case / "model.feb").find("Contact/contact")
                curves = restart.findall("LoadData/load_controller")
                self.assertEqual(len(curves), 2)
                self.assertEqual(len({curve.get("id") for curve in curves} | {omega.get("lc")}), 3)
                for axis, curve in zip(("road_x", "road_y"), curves, strict=True):
                    self.assertEqual(road.find(axis).get("lc"), curve.get("id"))
                    values = [tuple(map(float, item.text.split(","))) for item in curve.findall("points/pt")]
                    self.assertEqual(values[:2], [(0, 0), (2, 0)])
                    self.assertEqual(values[-1][0], 3)
                    self.assertTrue(math.isclose(values[-1][1], expected[axis]))


if __name__ == "__main__":
    unittest.main()
