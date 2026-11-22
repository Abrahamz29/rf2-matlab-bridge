"""Build a six-case stationary R1 baseline from observed ODS test keys."""
from pathlib import Path
import hashlib
import json
import re

from extract_ttool_realtime_ini_from_ods import iter_realtime_blocks, select_block
from tgm_lookup_extract import parse_sections, parse_qsa_axes

ROOT = Path(__file__).resolve().parents[2]


def first_case(block):
    return dict(re.findall(r"^([A-Za-z][A-Za-z0-9]*)=([^\r\n]+)",
                          block["content"].split("[CustomRealtimeTest]", 2)[1], re.M))


def main():
    ods = ROOT / "tyres/input/ods/Realtime tTool Batch Tester V0.20 - Brabham BT44B Rears.ods"
    tgm = ROOT / "tyres/cache/tgm/BFGoodrich_g-ForceR1_205-50-R15x7__df045992c91e.tgm"
    target = ROOT / "tyres/scenarios/ttool/reconstruction"
    text = tgm.read_text()
    geometry = [tuple(map(float, value.split(','))) for value in re.findall(r"^Geometry=\(([^)]+)\)", text, re.M)]
    if len(geometry) != 69 or any(len(values) != 3 for values in geometry):
        raise ValueError("Reference geometry changed or malformed")
    axes = parse_qsa_axes(parse_sections(text)["QuasiStaticAnalysis"])
    pressure, temperature = 210000, 348.15
    if pressure not in axes["GaugePressure"] or temperature not in axes["CarcassTemperature"]:
        raise ValueError("Requested condition absent from QSA declarations")
    allowed = set()
    for block in iter_realtime_blocks(ods):
        allowed.update(re.findall(r"^([A-Za-z][A-Za-z0-9]*)=", block["content"], re.M))
    initial = first_case(select_block(ods, "0_Initial-Tests"))
    loaded = first_case(select_block(ods, "1_Deflection-Tests"))
    sweep = first_case(select_block(ods, "3_Sweep-Tests"))
    loaded.update(Load=sweep["Load"], Deflection="0.01", FreeRolling="0")
    cases, lines = [], ["// Reconstruction R1 stationary baseline; six independent cases"]
    for label, base in (("unloaded", initial), ("loaded", loaded)):
        for repeat in range(3):
            values = dict(base)
            values.update(PressurePa=str(pressure), TemperatureK=str(temperature),
                          NominalRadius="0.2875", Reinitialize="1", Wear="0",
                          LongVel="0", LatVel="0", RotAngular="0", Camber="0",
                          SampleRate="2400", FirstStep="7200", LastStep="13200")
            if label == "unloaded":
                # InitialTests omits Load; preserve that rather than inventing a sentinel.
                values.pop("Load", None)
                values["Deflection"] = "-2"
            if not set(values) <= allowed:
                raise ValueError("Unobserved ODS key")
            ordinal = len(cases)
            cases.append({"ordinal": ordinal, "repeat": repeat + 1, "condition": label, "inputs": values})
            lines.extend(["", f"[CustomRealtimeTest] // {ordinal} {label} repeat {repeat + 1}"])
            lines.extend(f"{key}={value}" for key, value in values.items())
    target.mkdir(parents=True, exist_ok=True)
    ini = target / "r1_stationary_baseline.ini"
    ini.write_text("\n".join(lines) + "\n", encoding="ascii")
    manifest = {"schema_version": 1,
                "sources": [{"path": str(p.relative_to(ROOT)), "sha256": hashlib.sha256(p.read_bytes()).hexdigest()} for p in (ods, tgm)],
                "ini": ini.name, "ini_sha256": hashlib.sha256(ini.read_bytes()).hexdigest(),
                "cases": cases,
                "purpose": "Unloaded radius and stationary positive load, not rolling or slip validation",
                "nominal_radius_basis": "0.2875 m is the magnitude of the central Geometry second component; provisional geometric seed, not measured dynamic radius",
                "load_basis": "3725 N copied from ODS 3_Sweep-Tests first case; Load overrides Deflection per ODS column note",
                "timing_basis": "2400 Hz and steps 7200..13200 copied from ODS 1_Deflection-Tests",
                "limitations": ["Thermodynamics/UI states not independently disabled by this INI", "Convergence requires observed load and repeatability checks", "Case matching must preserve raw CSV indices; never round fractional index", "Unloaded case omits Load per InitialTests; verify preceding loaded goal does not persist despite Reinitialize", "GY source f668b0a5ab53 is excluded: all 75 Geometry tuples malformed"]}
    (target / "r1_stationary_baseline.manifest.json").write_text(json.dumps(manifest, indent=2) + "\n", encoding="utf-8")
    print(ini)
    print("Validated 69 Geometry tuples, QSA conditions and all INI keys against ODS")


if __name__ == "__main__":
    main()
