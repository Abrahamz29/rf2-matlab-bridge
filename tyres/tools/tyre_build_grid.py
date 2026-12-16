"""Source-only structural grid with resident C relaxation and native ordering."""
from dataclasses import asdict, replace
from functools import partial
from itertools import product
import json
import math
from pathlib import Path
from time import monotonic

from tyres.reconstruction.native_axisymmetric import NativeAxisymmetric
from tyres.reconstruction.native_bulk import NativeHexForce
from tyres.reconstruction.native_bulk_batch import NativeBulkBatch
from tyres.reconstruction.native_structural_schedule import (
    CASE_LIMIT, MAX_AXIS_STEPS, MAX_FULL_STEPS, NativeStructuralSchedule,
)
from tyres.reconstruction import native_structural_schedule, qsa_patch_resident, qsa_structural_preparation_cache
from tyres.reconstruction.qsa_source_init import source_mass_scope
from tyres.reconstruction.qsa_automated import AdaptiveHistory
from tyres.reconstruction.qsa_patch_resident import (
    MAX_WORKERS, PatchWorkspaceLibrary, ResidentPatch, StructuralResidentPatch,
)
from tyres.reconstruction.qsa_structural_preparation_cache import StructuralPreparationCache
from tyres.reconstruction.qsa_structural_pipeline import StructuralPipeline
from tyres.reconstruction.tgm_input import AXIS_KEYS, load_tgm
from tyres.tools.run_qsa_relaxation import write_checkpoint
from tyres.tools.tyre_build_backend import (
    NATIVE, admit_source_model, bind_backend, build_provenance,
    prepare_case0_entry, sha, source_calibration, source_controls, vectors_sha,
)
from tyres.tools.tyre_build_checkpoint import finite_tree, restore, settings_digest
from tyres.tools.tyre_build_provenance import matches_source_preparation, matches_structure_provenance


MAX_GRID_STEPS = 10_000_000
FAST_FULL_MESH_LIMIT = 300_000
CONDITION_KEYS = ("gauge_pressure", "temperature", "rotation_squared")
_PREVIOUS_GRID_ADAPTERS = {
    "gridBackendSha256": {
        "a2f2cae59789c8637e7eac2491af96709ec90654b3e2cf8c87bd06827ff4e31a",
        "b922aedcfd5ab3588e82622c2a755a33024f592b90d329dc44c9cbf8912187d0",
        "54a2e9e8b489f010c923a2d5707f6f4d115d9c2023f6a06c3c09698e6b589f0e",
        "b378b564d91f742962648b887e0840e4b305b9e429fb91223ed79562b65f5bc5",
        "db89783b38049d7192bb86964e4bcd753c602950a02eef04d6ccdbb65aa50650",
        "acd12fb317e525d35a5570ce3b995fecb51bc8959d3ece405679a8c6be4da783",
        "67cf686904983247a86a51567b7cafa099e7b4123aa3568c37e099eb0761445e",
        "fdb67ceb6738f37ed7be3e4ad6bd17cf737a48dcbce42e60f04216ba561c221f",
        "efcd7eb032a66488b4864b6af27f43fa98cdbe8f2e1cf779a8753f82c89ada64",
        "4fc65e2bb1a111bd923c5cdd50e4edf4fdc8d47e043a95373c752b7553547bac",
        "2075200a371a27079cd9bac5681ff40a7fc081db4f2cf917c1dc35ee11a9a919",
        "949d051b8a47d8ce171045e0654bef0cb743f0665777cd03ea5f5dd1aaac3035",
        "fe31c1835b53059f83f9dac6c5fe33aa1ea357be18ad70800fe62296c0576fcb",
        "bf61b086484cc467950c5094abc9e9715d94980d0b9f81e1567c825d44e98e77",
        "d6bb69531aeba4ab25ea6cee3629958809fb2da512dc62964c6618c67690ffbd",
        "5d8c538cb92c0611c30f330b26c6ce6b685ff39c27ef78d83b598a54001e8aae",
        "1f4ccb7ff7108ca833a487eda317b61684fd0d0e0c03c31717ccf55b045b7d55",
        "848c1cf081e94bd11fe133827ace5cf1380c9e38870d533e2404a520d7b0c3b9",
        "3d979e8f7c2617db8e989e57df4c2a7f3e7a72b09dd11641b2fb7bca27faa425",
        "f05bb6c959c00fa21e98e6da1cb1f94e9aa55594d2ebb44aa33f90d2ce912829",
    },
    "preparationAdapterSha256": {
        "291cc6ec1fb3670fe8cda7157d2bae468335b705d49c6d33ee0b75a34ffdff35",
        "c3c3bb59edcfb65989f03870d74194421571ceeb753d5a6253790639c6374112",
    },
    "residentAdapterSha256": {
        "21dab60edd1ab355b59e4626066ac54f4dc0113b5f84d8a39e1d20021b651b24",
        "6164c120f5adcb4d1743d08e55258424b821f8bc09391630b33e28970e6896d2",
        "da22796f8fdb61c9cd868e7bcc4ed027b83e2fd0ffa783e74bcbbd79c0132ab7",
        "ed49f8f379bbd8c9e79c988c9b9e31d40b4938902aa05aee770e6003e18c47fb",
        "aabeefd38438c8cd099e3fd66fc95001cdd593ee6fcad6922c80595f21d5b83f",
        "f39565ca5a3dea6d1219ba5c1a78b8302b10a4e2b3d42f1f52e29b7ed05609df",
        "f29cda4d9a18851ed814da9c1685fa3e24b16b3bd52a062aa9922364d0324237",
        "025c8ecb2c6ed5a2f22d481f1c6195057260cbabd5e02374743e1ddb174d3a38",
    },
    "scheduleAdapterSha256": {
        "d65dc4ef4dd4e2ec804d0fe2f1feb0b4cf71bc72a26fce5131c4d72958926451",
        "276bd9d0a1d81a451b0855d541f1acca9363813a9799d7bf74adde5338c9beb3",
        "a0d7c79cf42222ca674b70f42adbd56b1c96413faba5a66895c0bcacf630184d",
        "2f7f8d306f7ea5abad144bb7958442ea2fcb6e46b97e49f9bfc3353e319a1e9c",
        "47ec39df00d83556470caaa63b06f1518d5a4c0da42fa0450bf52629a0df8be1",
        "5eb6823181b96cfda639e86442baba4b30cfd632530a0c80b79fa2d1b5c087b8",
    },
}
_BEFORE_SOURCE_MASS = frozenset(_PREVIOUS_GRID_ADAPTERS["gridBackendSha256"])
_PREVIOUS_GRID_ADAPTERS["gridBackendSha256"].update({
    "4d3ff15b4f4db10862d9eeff7585d386ae81c2c5ebd7bad86ff4a1ac6f04c5b6",
    "4c69412087977526e8046fde4b638e8332fe0b62e02cb7c760541b1178a08f63",
})
_BEFORE_EXTENDED_AXIS = frozenset(_PREVIOUS_GRID_ADAPTERS["gridBackendSha256"])
_PREVIOUS_GRID_ADAPTERS["gridBackendSha256"].update({
    "809b40306d0610343a503a7dc5aa322ce7eb76ee27b0beb7775a78621b2c5a96",
    "a369808f06baee7f044354c6a1003cc35fa03a6397c1103e78375e508aad7175",
    "e2ef1e9f171966515626e85f5612cb1ec3e5c412a572245f4c6d251acf28076a",
    "fb31944172f992a6206087c038974e49db9b948e2fa31467c7e57f396e14e1da",
})
_BEFORE_STRUCTURAL_RECOVERY = frozenset(_PREVIOUS_GRID_ADAPTERS["gridBackendSha256"])
_PREVIOUS_GRID_ADAPTERS["gridBackendSha256"].update({
    "0412358cac31022831cfdde2bb16bf56cfd03a849b19175fb8949dd14f05a0df",
    "4fdb803e925fe2a9bf729cd9fe19c21c145267569a08545bf7fedbfd3d298c33",
})
_PREVIOUS_GRID_ADAPTERS["scheduleAdapterSha256"].update({
    "b8c08f417593bd6c13172a1ec8dae265636761f160b39e41e1ddc9628eddbb99",
    "54ebb9e981d3a7bf7ec3919db99729af88c76ae15d8a7072352f8a326d0380d4",
})
_PREVIOUS_GRID_ADAPTERS["gridBackendSha256"].update({
    "576391caf581aafe8a4c8cf06bda4126ced3a2c60c638ee8cc3d62492b98d23c",
    "692404e093a9c801db3d82334afe27430fa29bea8f394845d26aa5f2900de19d",
})
_BEFORE_EXTENDED_FULL_MESH = frozenset(_PREVIOUS_GRID_ADAPTERS["gridBackendSha256"])
_PREVIOUS_GRID_ADAPTERS["gridBackendSha256"].update({
    "88253c3b1457e969c5750c7589d3fbe4353904b158b8b24c96ec3590adf5038f",
    "f4c6079fa200cc3dba04840b1129ad5fc89beeb36c54311ba078eb57529925f3",
})
_BEFORE_STRUCTURAL_TIME_SCALE_OVERRIDES = frozenset(_PREVIOUS_GRID_ADAPTERS["gridBackendSha256"])
_PREVIOUS_GRID_ADAPTERS["gridBackendSha256"].update({
    "51cf8e4c750d27784f748955e0dc9a074e29e9e457fbb976d58ea8281de0cf2e",
    "319ad1c7e79df4a4a906fd826db43748ab3e01aeb6bccadd5b4ebb4412bb55cb",
})
_BEFORE_EXPLICIT_FULL_MESH_LIMIT = frozenset(_PREVIOUS_GRID_ADAPTERS["gridBackendSha256"])
_PREVIOUS_GRID_ADAPTERS["scheduleAdapterSha256"].update({
    "4dea1b425f3d3261bdf50238364733a2d6d91033a585955b34cd7c9d39e",
    "964e68b80de8d52086092482c2a340b98fc820fbbc47e8e76fe11dfc26253ecd",
})
_PRE_GENERIC_EQUILIBRIUM = frozenset({
    "e64d2e3983c8d233f96ab8690400b64ca3b6e80523a67ee2ffd6f1db3fcc2773",
    "f6d8d0a1f48ed44b775b7f56af0e06d4d415511e42710b23c09abf2ee65f6107",
    # Formatting-only precursor used for the published 7:12 benchmark.
    "baaee248f11ee0fbd4c642cc97374f610183a207ea297d664e2bde2eb17dd35c",
})
_PRE_STATIC_RESIDUAL_EQUILIBRIUM = frozenset({
    "8a69aa0acecdb809f6354fd1a42fbfb4ffe640ba39a94511c74c5e584880e439",
    "4707e25e316c7668f5c3a7cfb7ddc7b27e0ab47dde092fed10ad76d23a5068f7",
})
_PRE_BUFFER_EQUILIBRIUM = frozenset({
    "d357fb48bdf53e62363b903d73dcb5b2fec3783c8a2333b8071c72cf247d0a59",
    "005a923ec2c2945bad227ee62b33b355506debb6d2aec0d257ed0766f77092e4",
})
_PRE_STORAGE_EQUILIBRIUM = frozenset({
    "be7c2ce41156e2cccce93b99464bc77f07cca6c2c34abe06947313966259f127",
    "339e230d36864fe332ca6015fd7e068478399234fe281c1154e3701024cda4f3",
})
_PRE_OBSERVER_EQUILIBRIUM = frozenset({
    "51998cf77bdfda8df05ad4919e1a9ec9a69da48abacb0e9f47ea80d75efd96de",
    "05d3e9e8e9fe15deb7a150fed2007e37c392de70740b1d0444040c5a8b57dd26",
})
# Reconstruct exactly the fields emitted by each known solver revision.
_ABSENT_SOLVER_FIELDS = {}
for _revisions, _fields in (
    (_PRE_GENERIC_EQUILIBRIUM, ("sourcePreparation", "staticResidual", "buffersSha256", "structuralStorage", "observationSha256")),
    (_PRE_STATIC_RESIDUAL_EQUILIBRIUM, ("staticResidual", "buffersSha256", "structuralStorage", "observationSha256")),
    (_PRE_BUFFER_EQUILIBRIUM, ("buffersSha256", "structuralStorage", "observationSha256")),
    (_PRE_STORAGE_EQUILIBRIUM, ("structuralStorage", "observationSha256")),
    (_PRE_OBSERVER_EQUILIBRIUM, ("observationSha256",)),
):
    _ABSENT_SOLVER_FIELDS.update(dict.fromkeys(_revisions, _fields))


def grid_solver_identity(model, workspace, accelerator=None, *, source_preparation=None):
    identity = dict(schemaVersion=1, sourceSha256=model.sha256, sourceOnly=True,
        nativeLibrarySha256=workspace.binary_sha256, gridBackendSha256=sha(__file__),
        residentAdapterSha256=sha(qsa_patch_resident.__file__),
        scheduleAdapterSha256=sha(native_structural_schedule.__file__),
        preparationAdapterSha256=sha(qsa_structural_preparation_cache.__file__),
        provenance=build_provenance("native", workspace.path))
    if accelerator is not None:
        accelerator.configure_source(workspace.path)
        identity["structuralEquilibrium"] = accelerator.identity
        if getattr(accelerator, "source", None) is not None:
            from tyres.tools.tyre_build_source_mass import load_source_mass
            accelerator.source_mass = load_source_mass(model, workspace.path)
            if accelerator.source_mass is not None:
                identity["structuralSourceMass"] = accelerator.source_mass.identity
    if source_preparation is not None:
        identity["structuralSourcePreparation"] = source_preparation.identity
    return identity


def matches_solver_identity(actual, expected):
    if actual == expected:
        return True
    if not isinstance(actual, dict):
        return False
    if expected.get("structuralRecovery") is True and actual.get("gridBackendSha256") in _BEFORE_STRUCTURAL_RECOVERY:
        return False
    provenance = actual.get("provenance")
    if not matches_structure_provenance(provenance, expected["provenance"]):
        return False
    previous = dict(expected, provenance=provenance)
    if ("structuralSourceMass" not in actual
            and actual.get("gridBackendSha256") in _BEFORE_SOURCE_MASS):
        previous.pop("structuralSourceMass", None)
    for key, revisions in _PREVIOUS_GRID_ADAPTERS.items():
        value = actual.get(key)
        if not isinstance(value, str) or (value != expected[key] and value not in revisions):
            return False
        previous[key] = value
    if "structuralSourcePreparation" in expected:
        preparation = actual.get("structuralSourcePreparation")
        if not matches_source_preparation(preparation, expected["structuralSourcePreparation"]):
            return False
        previous["structuralSourcePreparation"] = preparation
    if "structuralEquilibrium" in expected:
        equilibrium = actual.get("structuralEquilibrium")
        solver = equilibrium.get("solverSha256") if isinstance(equilibrium, dict) else None
        if not isinstance(solver, str):
            return False
        archived_solver = dict(expected["structuralEquilibrium"], solverSha256=solver)
        if solver != expected["structuralEquilibrium"]["solverSha256"]:
            if solver not in _ABSENT_SOLVER_FIELDS:
                return False
            for field in _ABSENT_SOLVER_FIELDS[solver]:
                archived_solver.pop(field, None)
        if "sourcePreparation" in archived_solver:
            preparation = equilibrium.get("sourcePreparation")
            if not matches_source_preparation(preparation, archived_solver["sourcePreparation"]):
                return False
            archived_solver["sourcePreparation"] = preparation
        previous["structuralEquilibrium"] = archived_solver
    return actual == previous


def source_grid(path):
    model = admit_source_model(load_tgm(path))
    axes = tuple(model.axes[key] for key in AXIS_KEYS)
    return model, tuple(dict(zip(CONDITION_KEYS, condition)) for condition in product(*axes))


def axis_limit(options):
    value = options.get("axisymmetricStepLimit", CASE_LIMIT)
    if type(value) is not int or not CASE_LIMIT <= value <= MAX_AXIS_STEPS:
        raise ValueError(f"axisymmetricStepLimit must be an integer in {CASE_LIMIT}..{MAX_AXIS_STEPS}")
    return value


def _case_limit(index, axis_steps, recovery=False, full_mesh_limit=FAST_FULL_MESH_LIMIT, *, override=None):
    if index % 5 < 3:
        return axis_steps
    if recovery and override is not None:
        return override.get("stepLimit", full_mesh_limit)
    return full_mesh_limit if recovery else CASE_LIMIT


def structural_recovery(record):
    if "structuralRecovery" not in record:
        return False
    if record["structuralRecovery"] is not True:
        raise ValueError("Invalid structuralRecovery policy")
    return True


def validate_structure_resume_time_scale(factor):
    if type(factor) not in (int, float) or not 0.25 < factor <= 1:
        raise ValueError("structureResumeTimeScaleFactor must be greater than 0.25 and at most 1")
    return float(factor)


def validate_structure_resume_step_limit(value):
    if type(value) is not int or not FAST_FULL_MESH_LIMIT < value <= MAX_GRID_STEPS or value % 100:
        raise ValueError(f"structureResumeStepLimit must be a multiple of 100 in "
                         f"{FAST_FULL_MESH_LIMIT + 100}..{MAX_GRID_STEPS}")
    return value


def structural_time_scale_overrides(identity):
    if "structuralTimeScaleOverrides" not in identity:
        return {}
    events = identity["structuralTimeScaleOverrides"]
    if (not structural_recovery(identity) or type(events) is not list or not events or
            identity["gridBackendSha256"] in _BEFORE_STRUCTURAL_TIME_SCALE_OVERRIDES):
        raise ValueError("Structural time-scale overrides require regular Fast provenance")
    overrides = {}
    previous = -1
    required = {"autoTest", "fromStep", "factor"}
    allowed = required | {"stepLimit"}
    for event in events:
        if type(event) is not dict or not required <= event.keys() <= allowed:
            raise ValueError("Invalid structural time-scale override")
        limit = FAST_FULL_MESH_LIMIT
        if "stepLimit" in event:
            if identity["gridBackendSha256"] in _BEFORE_EXPLICIT_FULL_MESH_LIMIT:
                raise ValueError("The archived structural solver does not support a per-test step limit")
            limit = validate_structure_resume_step_limit(event["stepLimit"])
        index, step = event["autoTest"], event["fromStep"]
        if (type(index) is not int or index <= previous or index % 5 < 3 or
                type(step) is not int or not 2 * CASE_LIMIT <= step < limit or step % 100):
            raise ValueError("Structural time-scale overrides must identify ordered late Fy/My test gates")
        validate_structure_resume_time_scale(event["factor"])
        overrides[index] = event
        previous = index
    return overrides


def full_mesh_time_scale(steps, override):
    if override is not None and steps >= override["fromStep"]:
        return override["factor"]
    return 0.5 ** min(2, steps // CASE_LIMIT)


def completed_time_scale_matches(entry, recovery, override=None):
    if recovery and entry["test_index"] >= 3:
        factor = full_mesh_time_scale(entry["steps"] - 1, override)
        if factor < 1:
            return entry.get("structuralTimeScaleFactor") == factor
    return "structuralTimeScaleFactor" not in entry


def _read_resume(folder, *, identity, base, total_cases, allow_legacy=False, extend_axis_limit=False):
    folder = Path(folder).resolve(strict=True)
    manifest_path = folder / "manifest.json"
    manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    actual = manifest["identity"]
    if extend_axis_limit and structural_recovery(identity) and axis_limit(actual) < axis_limit(identity):
        identity = dict(identity)
        identity.pop("axisymmetricStepLimit", None)
        if "axisymmetricStepLimit" in actual:
            identity["axisymmetricStepLimit"] = actual["axisymmetricStepLimit"]
    if actual != identity and not (allow_legacy and matches_solver_identity(actual, identity)):
        raise ValueError("Grid checkpoint source or solver differs")
    for name in ("control.json", "state.json.gz"):
        if manifest["files"][name] != sha(folder / name):
            raise ValueError(f"Grid checkpoint hash differs for {name}")
    controls = json.loads((folder / "control.json").read_text(encoding="utf-8"))
    if not finite_tree(controls):
        raise ValueError("Nonfinite grid checkpoint controls")
    calibration = controls["calibration"]
    time_scale = calibration["timeScaleSeconds"]
    if (not 0 < time_scale <= 1e-5 or len(calibration["trials"]) != 13 or
            controls["settingsSha256"] != settings_digest({**base, "time_scale_s": time_scale})):
        raise ValueError("Invalid grid checkpoint calibration or base settings")
    entries = controls["gridTests"]
    initialized = controls["initialized"]
    current = len(entries)
    total = controls["structuralSteps"]
    case_steps = controls["currentTestSteps"]
    history = controls["adaptiveHistory"]
    overrides = structural_time_scale_overrides(actual)
    axis_steps = axis_limit(controls)
    if axis_limit(actual) != axis_steps or (axis_steps != CASE_LIMIT and
            actual["gridBackendSha256"] in _BEFORE_EXTENDED_AXIS):
        raise ValueError("Grid checkpoint axisymmetricStepLimit differs from solver identity")
    recovery = structural_recovery(controls)
    if (recovery != structural_recovery(actual) or
            (recovery and actual["gridBackendSha256"] in _BEFORE_STRUCTURAL_RECOVERY)):
        raise ValueError("Grid checkpoint structuralRecovery differs from solver identity")
    full_mesh_limit = (MAX_FULL_STEPS if actual["gridBackendSha256"] in _BEFORE_EXTENDED_FULL_MESH
                       else FAST_FULL_MESH_LIMIT)
    retained_index = current if initialized else current - 1
    retained_limit = _case_limit(retained_index, axis_steps, recovery, full_mesh_limit,
                                 override=overrides.get(retained_index))
    if (type(initialized) is not bool or not 1 <= current + int(initialized) <= total_cases or
            type(total) is not int or type(case_steps) is not int or not 1 <= case_steps <= min(total, retained_limit) or
            type(controls["displayCounter"]) is not int or not 0 <= controls["displayCounter"] <= 0xffffffff or
            type(history["counter"]) is not int or history["counter"] != total & 0xffffffff or
            type(history["stagnant_samples"]) is not int or not 0 <= history["stagnant_samples"] <= 0xffffffff or
            any(entry["autoTest"] != i or entry["pointIndex"] != i // 5 or
                entry["test_index"] != i % 5 or entry["completion"]["complete"] is not True or
                type(entry["steps"]) is not int
                or not 0 < entry["steps"] <= _case_limit(i, axis_steps, recovery, full_mesh_limit,
                                                         override=overrides.get(i)) or
                entry["steps"] % (1000 if i % 5 < 3 else 100) or
                not completed_time_scale_matches(entry, recovery, overrides.get(i))
                for i, entry in enumerate(entries)) or
            sum(entry["steps"] for entry in entries) + (case_steps if initialized else 0) != total or
            (not initialized and entries[-1]["steps"] != case_steps)):
        raise ValueError("Grid checkpoint integration counters or test sequence differ")
    if any((entries[index]["steps"] <= event["fromStep"] if index < current else
            index != current or not initialized or case_steps < event["fromStep"])
           for index, event in overrides.items()):
        raise ValueError("Structural time-scale override is outside the retained test history")
    return controls, sha(manifest_path)


def _save_checkpoint(folder, *, identity, base, pipeline, calibration, completed, steps, case_steps,
                     writer=write_checkpoint, axis_steps=CASE_LIMIT):
    folder = Path(folder)
    folder.mkdir(parents=True, exist_ok=False)
    digest = settings_digest(base)
    writer(folder / "state.json.gz", pipeline.state, iteration=steps,
        source_sha256=identity["sourceSha256"], settings_sha256=digest,
        observation_mode="tyre_build_fresh_structure")
    controls = dict(settingsSha256=digest, currentSettings=pipeline.current_settings,
        currentTestSteps=case_steps, initialized=pipeline.initialized, structuralSteps=steps,
        adaptiveHistory=asdict(pipeline.history), displayCounter=pipeline.display_counter,
        contact=pipeline.contact, gridTests=completed, calibration=calibration)
    if axis_steps != CASE_LIMIT:
        controls["axisymmetricStepLimit"] = axis_steps
    if structural_recovery(identity):
        controls["structuralRecovery"] = True
    (folder / "control.json").write_text(json.dumps(controls, allow_nan=False) + "\n", encoding="utf-8")
    files = {name: sha(folder / name) for name in ("control.json", "state.json.gz")}
    (folder / "manifest.json").write_text(
        json.dumps(dict(identity=identity, files=files), indent=2) + "\n", encoding="utf-8")
    return str(folder.resolve())


class FullMeshStructuralWorkspace(StructuralResidentPatch):
    """Regular Fast structural workspace with a case-specific step budget."""

    step_limit = FAST_FULL_MESH_LIMIT

    def __init__(self, library, *, step_limit=FAST_FULL_MESH_LIMIT, **binding):
        self.step_limit = step_limit
        super().__init__(library, **binding)


def run_grid(request, *, checkpoint_dir, progress=None, accelerator=None, source_preparation=None,
             convergence_recovery=False, prior_time_scale_overrides=None, resume_time_scale=None,
             resume_step_limit=None):
    started = monotonic()
    if request.get("kind") != "qsa_grid_structure" or set(request) - {
            "kind", "tgm", "nativeLibrary", "maxSteps", "maxSeconds", "resumeCheckpoint", "structureWorkers",
            "axisymmetricStepLimit"}:
        raise ValueError("Unsupported grid-structure request")
    workers = request.get("structureWorkers", 4)
    if type(workers) is not int or not 1 <= workers <= MAX_WORKERS:
        raise ValueError(f"structureWorkers must be an integer in 1..{MAX_WORKERS}")
    max_steps = request.get("maxSteps", 1000000)
    max_seconds = request.get("maxSeconds", 21600)
    axis_steps = axis_limit(request)
    if (type(max_steps) is not int or not 1 <= max_steps <= MAX_GRID_STEPS or
            type(max_seconds) not in (int, float) or not math.isfinite(max_seconds) or
            not 1 <= max_seconds <= 86400):
        raise ValueError(f"Require integer maxSteps=1..{MAX_GRID_STEPS} and maxSeconds=1..86400")
    model, conditions = source_grid(request["tgm"])
    library = Path(request["nativeLibrary"]).resolve(strict=True)
    workspace = PatchWorkspaceLibrary(library)
    if workers > workspace.max_workers:
        raise ValueError(f"structureWorkers exceeds this native library's limit of {workspace.max_workers}")
    schedule = NativeStructuralSchedule(library)
    if accelerator is not None and source_preparation is not None:
        raise ValueError("An equilibrium experiment owns its source preparation")
    if convergence_recovery and (source_preparation is None or accelerator is not None):
        raise ValueError("Structural convergence recovery requires regular Fast preparation")
    identity = grid_solver_identity(model, workspace, accelerator, source_preparation=source_preparation)
    if axis_steps != CASE_LIMIT:
        identity["axisymmetricStepLimit"] = axis_steps
    if convergence_recovery:
        identity["structuralRecovery"] = True
    if prior_time_scale_overrides is not None:
        identity["structuralTimeScaleOverrides"] = prior_time_scale_overrides
    constructor = accelerator.source_mass if "structuralSourceMass" in identity else None
    with source_mass_scope(model, constructor):
        base, mass = source_controls(model)
    resume = request.get("resumeCheckpoint")
    total_cases = 5 * len(conditions)
    controls, parent = _read_resume(resume, identity=identity, base=base, total_cases=total_cases,
        allow_legacy=True, extend_axis_limit=convergence_recovery) if resume else (None, None)
    overrides = structural_time_scale_overrides(identity)
    if resume_step_limit is not None and resume_time_scale is None:
        raise ValueError("structureResumeStepLimit requires structureResumeTimeScaleFactor")
    if resume_time_scale is not None:
        factor = validate_structure_resume_time_scale(resume_time_scale)
        if not convergence_recovery or not controls or not controls["initialized"]:
            raise ValueError("A structural time-scale override requires an active regular Fast checkpoint")
        index, step = len(controls["gridTests"]), controls["currentTestSteps"]
        if index in overrides:
            raise ValueError("The active structural test already has a time-scale override")
        event = dict(autoTest=index, fromStep=step, factor=factor)
        if resume_step_limit is not None:
            event["stepLimit"] = resume_step_limit
        identity["structuralTimeScaleOverrides"] = [*overrides.values(), event]
        overrides = structural_time_scale_overrides(identity)
    native_preparation = source_preparation or accelerator
    calibrate_source = native_preparation.calibrate if native_preparation is not None else source_calibration
    with source_mass_scope(model, constructor):
        calibration = controls["calibration"] if controls else calibrate_source(model, base)
    base["time_scale_s"] = calibration["timeScaleSeconds"]
    completed = controls["gridTests"] if controls else []
    if accelerator is not None:
        preparation = accelerator.preparation_cache(min(4, 2 * len({c["temperature"] for c in conditions})))
        bind_structure = accelerator.bind_backend
    elif source_preparation is not None:
        preparation = source_preparation.cache(min(4, 2 * len({c["temperature"] for c in conditions})))
        bind_structure = source_preparation.bind
    else:
        preparation = StructuralPreparationCache()
        bind_structure = bind_backend
    pipeline = StructuralPipeline(model, base, total_mass=mass, condition=conditions[0], prepare=preparation,
        adaptive_history=AdaptiveHistory(0, 0., 0., 0., 0), display_counter=0,
        rounding_policy="nearest_even", bulk_force_kernel=NativeHexForce(NATIVE / "rf2_bulk.dll"))
    observe = partial(accelerator.observe, pipeline) if hasattr(accelerator, "observe") else pipeline.observe
    steps = case_steps = 0
    metric = None
    if controls:
        retained = len(completed) if controls["initialized"] else len(completed) - 1
        pipeline.condition = conditions[retained // 5]
        steps, case_steps, metric = restore(pipeline, dict(controls, completedTests=[],
            currentTestIndex=retained % 5 + int(not controls["initialized"])), resume, model=model)
    initial_steps = steps
    bulk = NativeBulkBatch(NATIVE / "rf2_bulk_batch.dll")
    trace = []
    preparation_seconds = monotonic() - started
    solver_seconds = observation_seconds = 0.
    while (len(completed) < total_cases and steps - initial_steps < max_steps and
            monotonic() - started < max_seconds):
        auto_test = len(completed)
        point, case = divmod(auto_test, 5)
        prepare_started = monotonic()
        if not pipeline.initialized:
            pipeline.condition = conditions[point]
            pipeline.case_index = case
            with source_mass_scope(model, constructor):
                pipeline.advance()
            case_steps = 0
            if auto_test == 0:
                pipeline.state, pipeline.contact = prepare_case0_entry(pipeline.prepared)
            trace.append(dict(event="initialized", autoTest=auto_test, structuralSteps=steps,
                ramp=pipeline.state.ramp, damping=pipeline.state.damping,
                adaptiveHistory=asdict(pipeline.history), displayCounter=pipeline.display_counter))
        settings = pipeline.current_settings
        initial_case_steps = case_steps
        override = overrides.get(auto_test)
        case_limit = _case_limit(auto_test, axis_steps, convergence_recovery, override=override)
        limit = min(case_limit, case_steps + max_steps - (steps - initial_steps))
        if limit == case_steps:
            break
        gate_steps = 1000 if pipeline.symmetric else 100
        time_scale_factor = 1.
        trial = None
        if accelerator is not None:
            trial = dict(status="fallback", reason="boundary budget or continued native state")
        can_try = trial is not None and case_steps == 0 and limit >= gate_steps
        if pipeline.symmetric:
            if not can_try:
                solver = NativeAxisymmetric(library, pipeline.prepared, pipeline.state, pipeline.contact)
            solve_started = monotonic()
            preparation_seconds += solve_started - prepare_started
            options = dict(step_factor=settings["step_factor"], time_scale=settings["time_scale_s"],
                           total_mass=mass, display_counter=pipeline.display_counter)
            if can_try:
                candidate = accelerator.try_axis(point, case, pipeline, schedule, library, options, trial,
                                                 deadline=started + max_seconds)
                if candidate is not None:
                    solver, stage = candidate
            else:
                candidate = None
            if candidate is None:
                if can_try:
                    solver = NativeAxisymmetric(library, pipeline.prepared, pipeline.state, pipeline.contact)
                stage = schedule.axis(solver, pipeline.history, **options, max_steps=limit-case_steps,
                    case_limit=axis_steps,
                    max_seconds=max(1e-9, max_seconds - ((monotonic() if can_try else solve_started) - started)))
            observe_started = monotonic()
            solver_seconds += observe_started - solve_started
            case_steps, metric = stage.steps, stage.metric
            pipeline.history, pipeline.display_counter = stage.history, stage.display_counter
            if stage.stopped == "converged_block":
                read_state = (partial(accelerator.axis_observation_state, solver)
                              if candidate is not None and hasattr(accelerator, "axis_observation_state")
                              else solver.get_state)
                pipeline.state, pipeline.contact = read_state()
                pipeline.last_completion = metric
                observation = observe(case)
                expanded = schedule.finish_display(solver, stage)
                if candidate is None or expanded:
                    pipeline.state, pipeline.contact = read_state()
            else:
                pipeline.state, pipeline.contact = solver.get_state()
        else:
            workspace_type = ResidentPatch
            workspace_options = {}
            if convergence_recovery:
                # The case-local count defines the retry stage even after a checkpoint resume.
                stage_index = min(2, case_steps // CASE_LIMIT)
                time_scale_factor = full_mesh_time_scale(case_steps, override)
                if stage_index < 2:
                    limit = min(limit, (stage_index + 1) * CASE_LIMIT)
                workspace_type = FullMeshStructuralWorkspace
                workspace_options["step_limit"] = case_limit
            _, fast = bind_structure(pipeline, bulk)
            binding = dict(fast=fast, state=pipeline.state, contact=pipeline.contact,
                    history=pipeline.history, steps=case_steps, gas=pipeline.prepared.gas,
                    step_factor=settings["step_factor"], time_scale_s=settings["time_scale_s"] * time_scale_factor,
                    goal_load_n=settings["goal_load_n"], getters_per_block=2)
            with workspace_type(workspace, **binding, **workspace_options) as solver:
                solver.set_worker_count(workers)
                solve_started = monotonic()
                preparation_seconds += solve_started - prepare_started
                candidate = accelerator.try_full(point, solver, workspace, binding, schedule, workers, trial,
                    deadline=started + max_seconds, max_steps=limit-case_steps) if can_try else None
                if candidate is None:
                    stage = schedule.workspace(solver, max_steps=limit-case_steps,
                        max_seconds=max(1e-9, max_seconds - ((monotonic() if can_try else solve_started) - started)))
                else:
                    stage, result = candidate
                observe_started = monotonic()
                solver_seconds += observe_started - solve_started
                case_steps, metric = stage.steps, stage.last_metric
                if candidate is None:
                    result = solver.materialize()
            pipeline.state, pipeline.contact, pipeline.history = result.state, result.contact, result.history
            if metric and metric.complete:
                pipeline.last_completion = metric
                observation = observe(case)
        observation_seconds += monotonic() - observe_started
        steps += case_steps - initial_case_steps
        if case_steps % gate_steps == 0 and metric and metric.complete:
            entry = dict(observation, autoTest=auto_test, pointIndex=point, steps=case_steps)
            if time_scale_factor < 1.:
                entry["structuralTimeScaleFactor"] = time_scale_factor
            if trial is not None:
                entry["structuralEquilibrium"] = dict(trial, solverSeconds=observe_started - solve_started)
            completed.append(entry)
            pipeline.initialized = False
        if progress:
            progress(dict(completedTestCount=len(completed), totalTestCount=total_cases,
                structuralSteps=steps, elapsedSeconds=monotonic() - started,
                sourceSha256=model.sha256, completedTests=completed,
                trace=trace, displayCounter=pipeline.display_counter, currentTestSteps=case_steps))
        if pipeline.initialized and case_steps == case_limit:
            break

    status = "grid_structure_complete" if len(completed) == total_cases else (
        "structure_unconverged" if pipeline.initialized and
        case_steps == _case_limit(len(completed), axis_steps, convergence_recovery,
                                  override=overrides.get(len(completed))) else "bounded_partial")
    state = pipeline.state
    report = dict(schemaVersion=1, kind=request["kind"], status=status, runtimeReady=False,
        engine=("native_case_scheduler_resident_c_structure" if accelerator is None else
                "native_verified_equilibrium_structure"), axisymmetricEngine="native", fullStructuralEngine="resident",
        structuralController="native_display_phase_two_force_getters",
        sourceTgm=model.source, sourceSha256=model.sha256, nativeSolvedInputUsed=False,
        calibration=calibration, calibrationReused=controls is not None, provenance=identity,
        resumedFromManifestSha256=parent, gridAxes=model.axes, pointCount=len(conditions),
        conditions=conditions, completedTests=completed, structuralSteps=steps, invocationSteps=steps-initial_steps,
        currentTestIndex=len(completed), currentTestSteps=case_steps, displayCounter=pipeline.display_counter,
        latestCompletion=None if metric is None else asdict(metric), trace=trace,
        stateDigest=None if state is None else dict(positions=vectors_sha(state.positions),
            velocities=vectors_sha(state.velocities), forces=vectors_sha(state.forces),
            ramp=state.ramp, damping=state.damping, adaptiveHistory=asdict(pipeline.history)),
        validationScope="Source-only TGM structural grid with native controller cadence",
        limitations=["Patch relaxation and model export are separate stages."],
        structureWorkers=workers,
        structuralPreparationCache=dict(hits=preparation.hits, misses=preparation.misses))
    report["computeSeconds"] = monotonic() - started
    if axis_steps != CASE_LIMIT:
        report["axisymmetricStepLimit"] = axis_steps
    if convergence_recovery:
        report["structuralRecovery"] = True
    if accelerator is not None:
        accepted = sum(row["structuralEquilibrium"]["status"] == "accepted" for row in completed)
        report["structuralEquilibrium"] = dict(identity=accelerator.identity, accepted=accepted,
                                               fallback=len(completed) - accepted)
    if state is not None and steps:
        checkpoint_started = monotonic()
        report["checkpointDirectory"] = _save_checkpoint(checkpoint_dir, identity=identity, base=base,
            pipeline=pipeline, calibration=calibration, completed=completed, steps=steps, case_steps=case_steps,
            writer=getattr(accelerator, "write_checkpoint", write_checkpoint), axis_steps=axis_steps)
        checkpoint_seconds = monotonic() - checkpoint_started
    else:
        checkpoint_seconds = 0.
    report["structuralTiming"] = dict(setupSeconds=preparation_seconds, solverSeconds=solver_seconds,
        observationSeconds=observation_seconds, checkpointSeconds=checkpoint_seconds)
    report["elapsedSeconds"] = monotonic() - started
    return report
