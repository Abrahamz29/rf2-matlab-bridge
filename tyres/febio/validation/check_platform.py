"""Verify FEBio 4.13 and the tyre plugin on a confined rubber block (SI)."""
import argparse
from hashlib import sha256
import json
import math
import os
from pathlib import Path
import re
import subprocess
from xml.etree import ElementTree as ET


HERE = Path(__file__).resolve().parent
NORMAL = re.compile(r"N O R M A L\s+T E R M I N A T I O N")
HOST_VERSION = re.compile(r"^\s*version (\d+\.\d+\.\d+)\s*$", re.M)
DT = 1e-5
AREA = 0.01**2
PENALTY = 2e9
GAP = 2e-5
CONFIG = """<?xml version="1.0" encoding="UTF-8"?>
<febio_config version="3.0">
  <default_linear_solver type="superlu_mt">
    <nprocs>1</nprocs><permc_spec>3</permc_spec>
  </default_linear_solver>
</febio_config>
"""


def require(condition, message):
    if not condition:
        raise ValueError(message)


def add_step(steps, index, mode, count, custom=False):
    step = ET.SubElement(steps, "step", id=str(index))
    control = ET.SubElement(step, "Control")
    ET.SubElement(control, "analysis").text = mode
    ET.SubElement(control, "time_steps").text = str(count)
    ET.SubElement(control, "step_size").text = str(DT)
    solver = ET.SubElement(control, "solver")
    if custom:
        solver.set("type", "tyre-m0-solid")
    for tag, value in (("symmetric_stiffness", 0), ("rtol", 1e-10), ("dtol", 1e-6),
                       ("etol", 1e-6), ("min_residual", 1e-18), ("rhoi", -2)):
        ET.SubElement(solver, tag).text = str(value)
    ET.SubElement(solver, "qn_method", type="full Newton")


def block(*, switch=False, domain=False):
    root = ET.parse(HERE / "block.feb").getroot()
    if domain:
        root.find("MeshDomains/SolidDomain").set("type", "tyre-m0-three-field")
    steps = ET.SubElement(root, "Step")
    add_step(steps, 1, "STATIC", 1)
    add_step(steps, 2, "STATIC", 1, switch)
    add_step(steps, 3, "DYNAMIC", 3)
    add_step(steps, 4, "DYNAMIC", 3)
    return root


def contact_block(custom):
    """Press the 10 mm block onto a fixed flat face through an initial gap."""
    root = ET.parse(HERE / "block.feb").getroot()
    mesh = root.find("Mesh")
    nodes = mesh.find("Nodes")
    faces = [(-0.005, -0.005), (0.015, -0.005), (0.015, 0.015), (-0.005, 0.015)]
    for level, z in enumerate((-0.01 - GAP, -GAP)):
        for i, (x, y) in enumerate(faces, start=9 + 4*level):
            ET.SubElement(nodes, "node", id=str(i)).text = f"{x},{y},{z}"
    plate = ET.SubElement(mesh, "Elements", type="hex8", name="plate")
    ET.SubElement(plate, "elem", id="2").text = "9,10,11,12,13,14,15,16"
    ET.SubElement(mesh, "NodeSet", name="fixed").text = "9,10,11,12,13,14,15,16"
    for name, ids in (("tread", "1,4,3,2"), ("road", "13,14,15,16")):
        ET.SubElement(ET.SubElement(mesh, "Surface", name=name), "quad4", id="1").text = ids
    pair = ET.SubElement(mesh, "SurfacePair", name="tread_road")
    ET.SubElement(pair, "primary").text = "tread"
    ET.SubElement(pair, "secondary").text = "road"
    if custom:
        root.find("MeshDomains/SolidDomain").set("type", "tyre-m0-three-field")
    ET.SubElement(root.find("MeshDomains"), "SolidDomain", name="plate", mat="rubber")
    boundary = root.find("Boundary")
    fixed = ET.SubElement(boundary, "bc", type="zero displacement", node_set="fixed")
    for axis in "xyz":
        ET.SubElement(fixed, axis + "_dof").text = "1"
    movement = boundary.find("bc/value")
    movement.set("lc", "1")
    movement.text = "-0.0001"
    root.remove(root.find("Loads"))
    contact = ET.Element("Contact")
    root.insert(list(root).index(boundary) + 1, contact)
    interface = ET.SubElement(contact, "contact", surface_pair="tread_road",
                              type="tyre-m0-plane" if custom else "sliding-elastic")
    ET.SubElement(interface, "penalty").text = str(PENALTY)
    if not custom:
        for tag in ("laugon", "auto_penalty", "fric_coeff", "symmetric_stiffness"):
            ET.SubElement(interface, tag).text = "0"
        ET.SubElement(interface, "search_radius").text = "0.001"
    steps = ET.SubElement(root, "Step")
    add_step(steps, 1, "STATIC", 1)
    add_step(steps, 2, "STATIC", 1, custom)
    return root


def run(case, root, exe, env, plugin=None, *, dump=False, negative=False):
    restart = root.tag == "febio_restart"
    case.mkdir(parents=True, exist_ok=restart)
    name = "restart" if restart else "block"
    deck = name + ".feb"
    ET.indent(root)
    ET.ElementTree(root).write(case / deck, encoding="utf-8", xml_declaration=True)
    (case / "config.xml").write_text(CONFIG, encoding="utf-8")
    command = [str(exe), "-config", "config.xml", "-o", "block.log", "-r" if restart else "-i", deck]
    if plugin:
        command.extend(["-import", str(plugin)])
    if dump:
        command.extend(["-dump=2", "state.dmp"])
    console = case / (name + "-console.txt")
    print(f"Running {case.name}/{deck}", flush=True)
    with console.open("xb") as stream:
        result = subprocess.run(command, cwd=case, env=env, stdin=subprocess.DEVNULL,
                                stdout=stream, stderr=subprocess.STDOUT, timeout=90)
    text = console.read_text(encoding="utf-8", errors="replace")
    if negative:
        require(not NORMAL.search(text) and 'tag "solver"' in text
                and 'invalid value for attribute "type"' in text, f"Unexpected error in {console}")
    else:
        require(result.returncode == 0 and NORMAL.search(text), f"FEBio failed, see {console}")
        version = HOST_VERSION.search(text)
        require(version and version[1] == "4.13.0" and "Default linear solver: superlu_mt" in text,
                f"Expected FEBio 4.13.0 with SuperLU_MT in {console}")
        if plugin:
            require("Success loading plugin" in text, f"Plugin missing in {console}")
    return text


def records(path, columns, rows, end):
    """Reject missing, repeated, non-finite, or truncated FEBio log records."""
    data = []
    for frame in path.read_text().split("*Step")[1:]:
        lines = frame.strip().splitlines()
        require(len(lines) == rows + 3 and lines[2].split("=")[1].strip() == columns,
                f"Wrong data layout in {path}")
        time = float(lines[1].split("=")[1])
        require(math.isclose(time, len(data)*DT, abs_tol=1e-14), f"Unexpected t={time} in {path}")
        frame_data = []
        for i, line in enumerate(lines[3:], 1):
            number, *values = line.split()
            values = tuple(map(float, values))
            require(int(number) == i and len(values) == columns.count(";") + 1
                    and all(map(math.isfinite, values)), f"Invalid data in {path} at t={time}")
            frame_data.append(values)
        data.append(frame_data)
    require(len(data) == end + 1, f"Expected {end + 1} records in {path}")
    return data


def history(case, end):
    nodes = records(case / "states.txt", "uz;vz;az;Rz", 8, end)
    stress = records(case / "stress.txt", "Pzz", 1, end)
    # Each entry contains all 8 nodes, followed by element Pzz.
    return [frame + element for frame, element in zip(nodes, stress, strict=True)]


def compare(actual, reference, name):
    differences = dict.fromkeys(("uz_m", "vz_m_s", "az_m_s2", "Rz_N", "Pzz_Pa"), 0.0)
    for index, (frame, base) in enumerate(zip(actual, reference, strict=True)):
        for row, (entries, values) in enumerate(zip(frame, base, strict=True)):
            keys = ("Pzz_Pa",) if row == 8 else tuple(differences)[:4]
            for key, x, y in zip(keys, entries, values, strict=True):
                require(math.isclose(x, y, rel_tol=1e-8, abs_tol=1e-12),
                        f"{name}, frame {index}, row {row+1}, {key}: {x} vs {y}")
                differences[key] = max(differences[key], abs(x - y))
    return differences


def check_contact(frame, console):
    for token in ("CONTACT_ACTIVE", "CONTACT_TANGENT", "DOMAIN_TANGENT",
                  "DOMAIN_RESIDUAL", "SOLVER_RESIDUAL"):
        require("TYRE_M0_" + token in console, f"Missing callback {token}")
    rows = re.findall(r"TYRE_M0_CONTACT_RESIDUAL Fz=(\S+) area0=(\S+) max_penetration=(\S+)", console)
    require(rows and tuple(map(float, rows[0])) == (0, 0, 0), "Expected initial clearance")
    force, area, depth = map(float, rows[-1])
    require(force > 0 and math.isclose(area, AREA) and math.isclose(depth, -GAP - frame[0][0]),
            "Contact gap or area mismatch")
    for reference in (depth * PENALTY * AREA, sum(node[3] for node in frame[4:8]), -AREA * frame[8][0]):
        require(math.isclose(force, reference, rel_tol=1e-8), f"Contact force {force} vs {reference}")
    return {"Fz_N": force, "penetration_m": depth, "area_m2": area}


def verify(out, checkpoint_hash):
    stock = history(out / "stock", 8)
    switched = history(out / "switched", 8)
    contact = history(out / "contact", 2)
    case = out / "checkpoint"
    restarted = history(case, 8)
    require(sha256((case / "state.dmp").read_bytes()).hexdigest() == checkpoint_hash,
            "Restart changed its input checkpoint")
    text = (case / "restart-console.txt").read_text()
    require("Restarting from time 5e-05" in text and "TYRE_M0_DOMAIN_RESIDUAL" in text,
            "Missing dynamic restart or plugin domain")
    require("TYRE_M0_" not in (out / "loaded/block-console.txt").read_text(),
            "A stock calculation called the loaded plugin")
    text = (out / "switched/block-console.txt").read_text()
    marker = text.index("TYRE_M0_SOLVER_RESIDUAL")
    require(text.index("beginning time step 1 : 2e-05") < marker <
            text.index("beginning time step 1 : 3e-05"), "Wrong solver activation time")
    for i, force in ((1, 2.0), (2, 4.0)):
        require(math.isclose(sum(row[3] for row in stock[i][4:8]), force, rel_tol=1e-8)
                and math.isclose(-stock[i][8][0]*AREA, force, rel_tol=1e-8), "Preload mismatch")
    require(0 < stock[2][0][0] < stock[5][0][0] < stock[8][0][0]
            and stock[5][0][1] > 0 and stock[8][0][2] < 0, "Missing transient response")
    return {
        "preload_uz_m": stock[2][0][0],
        "checkpoint_sha256": checkpoint_hash,
        "checkpoint_vz_m_s": restarted[5][0][1],
        "end_uz_m": restarted[8][0][0],
        "end_Pzz_Pa": restarted[8][8][0],
        "plane": check_contact(contact[-1], (out / "contact/block-console.txt").read_text()),
        "max_absolute_differences": {
            "loaded_vs_stock": compare(history(out / "loaded", 8), stock, "loaded"),
            "solver_switch_vs_stock": compare(switched, stock, "switched"),
            "restart_vs_continuous": compare(restarted, switched, "restart"),
            "plane_vs_sliding_elastic": compare(contact, history(out / "native-contact", 2), "plane"),
        },
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--toolchain", type=Path, required=True)
    parser.add_argument("--plugin", type=Path, required=True)
    parser.add_argument("--out", type=Path, required=True, help="New or empty result directory")
    args = parser.parse_args()
    build = args.toolchain.resolve(strict=True) / "native-build"
    exe = (build / "bin/febio4.exe").resolve(strict=True)
    cache = (build / "CMakeCache.txt").read_text(encoding="utf-8")
    compiler = re.search(r"^CMAKE_CXX_COMPILER:[^=]+=(.+)$", cache, re.M)
    require(compiler, f"Missing CMAKE_CXX_COMPILER in {build}")
    mingw = Path(compiler[1].strip()).parent
    env = dict(os.environ, OMP_NUM_THREADS="1", OMP_DYNAMIC="FALSE", OPENBLAS_NUM_THREADS="1")
    env["PATH"] = os.pathsep.join([str(mingw), str(exe.parent), env["PATH"]])
    out = args.out.resolve()
    if out.exists() and (not out.is_dir() or any(out.iterdir())):
        parser.error(f"Choose an empty output directory to avoid mixing runs: {out}")
    plugin = args.plugin.resolve(strict=True)
    plugin_hash = sha256(plugin.read_bytes()).hexdigest()
    exe_hash = sha256(exe.read_bytes()).hexdigest()
    run(out / "switched", block(switch=True, domain=True), exe, env, plugin)
    run(out / "contact", contact_block(True), exe, env, plugin)
    stock_log = run(out / "stock", block(), exe, env)
    run(out / "loaded", block(), exe, env, plugin)
    run(out / "native-contact", contact_block(False), exe, env)
    run(out / "missing", block(switch=True), exe, env, negative=True)
    case = out / "checkpoint"
    split = block(switch=True, domain=True)
    steps = split.find("Step")
    last = steps[-1]
    steps.remove(last)
    run(case, split, exe, env, plugin, dump=True)
    history(case, 5)
    checkpoint_hash = sha256((case / "state.dmp").read_bytes()).hexdigest()
    restart = ET.Element("febio_restart", version="4.0")
    ET.SubElement(restart, "Archive").text = "state.dmp"
    ET.SubElement(restart, "Step").append(last)
    run(case, restart, exe, env, plugin)
    report = verify(out, checkpoint_hash)
    require(plugin_hash == sha256(plugin.read_bytes()).hexdigest(), "Plugin changed during validation")
    require(exe_hash == sha256(exe.read_bytes()).hexdigest(), "FEBio changed during validation")
    report.update(febio_version=HOST_VERSION.search(stock_log)[1], febio_executable_sha256=exe_hash,
                  plugin_sha256=plugin_hash, status="passed")
    encoded = json.dumps(report, indent=2, allow_nan=False)
    (out / "report.json").write_text(encoded + "\n", encoding="utf-8")
    print(encoded)


if __name__ == "__main__":
    main()
