"""Integrity and state reconstruction for fresh-source tyreBuild continuation."""
import hashlib
import json
import math
from pathlib import Path

from tyres.reconstruction.qsa_automated import AdaptiveHistory, structural_settings, prepare_structural_test
from tyres.reconstruction.qsa_convergence import completion_metric
from tyres.tools.run_qsa_relaxation import read_checkpoint
from tyres.tools.tyre_build_provenance import matches_legacy_physics_digest, matches_structure_provenance

# These are the two completed source-only jobs predating resumable schema 2.
# No general legacy checkpoint import or native snapshot conversion is allowed.
LEGACY_FRESH_MANIFESTS = frozenset((
    '796142e3fd0bde086965de5924cb7ef35088884937bcf6af6d70967956e16401',
    '1081ead03e59047ce52c251b58d82f9cc10ad3784fc2614148c55a045ed2d416',
))
LEGACY_PHYSICS_SHA = '1ab02272f484a0c659a47f116063ac50e3b5fa5ade07a03d2879f89c92d8a76d'


def sha(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def settings_digest(base):
    return hashlib.sha256(json.dumps(base, sort_keys=True,
        separators=(',', ':'), allow_nan=False).encode()).hexdigest()


def finite_tree(value):
    if isinstance(value, dict):
        return all(finite_tree(v) for v in value.values())
    if isinstance(value, list):
        return all(finite_tree(v) for v in value)
    return not isinstance(value, float) or math.isfinite(value)


def admit(folder, *, model, construction_sha, fresh_base, provenance):
    folder = Path(folder).resolve()
    manifest_path = folder / 'manifest.json'
    manifest_digest = sha(manifest_path)
    manifest = json.loads(manifest_path.read_text())
    schema = manifest.get('schemaVersion')
    if schema == 1:
        if manifest_digest not in LEGACY_FRESH_MANIFESTS:
            raise ValueError('Uncertified legacy tyreBuild checkpoint')
        previous = manifest['provenance']
        if (previous['scenarioSha256'] != provenance['scenarioSha256'] or
                previous['nativeBinaries'] != provenance['nativeBinaries']):
            raise ValueError('Legacy checkpoint scenario/native binaries changed')
        if not matches_legacy_physics_digest(provenance['physics'], LEGACY_PHYSICS_SHA):
            raise ValueError('Legacy checkpoint reconstruction physics/runtime changed')
    elif schema == 2:
        if (manifest.get('nativeSolvedInputUsed') is not False or
                manifest.get('origin') != 'fresh_tgm_source' or
                not matches_structure_provenance(manifest.get('provenance'), provenance)):
            raise ValueError('Checkpoint implementation/runtime/provenance mismatch')
    else:
        raise ValueError('Unsupported tyreBuild checkpoint schema')
    if (manifest.get('sourceSha256') != model.sha256 or
            manifest.get('constructionSha256') != construction_sha):
        raise ValueError('Checkpoint TGM/source construction mismatch')
    for name, key in (('state.json.gz', 'stateSha256'), ('control.json', 'controlSha256')):
        if sha(folder / name) != manifest.get(key):
            raise ValueError('Checkpoint file hash mismatch: ' + name)
    controls = json.loads((folder / 'control.json').read_text())
    if not finite_tree(controls):
        raise ValueError('Nonfinite checkpoint controls')
    calibration = controls['calibration']
    timestep = calibration['timeScaleSeconds']
    if (type(timestep) not in (int, float) or not 0 < timestep <= 1e-5 or
            len(calibration['trials']) != 13):
        raise ValueError('Invalid source calibration checkpoint')
    expected_base = {**fresh_base, 'time_scale_s': timestep}
    if (controls['base'] != expected_base or
            settings_digest(expected_base) != controls['settingsSha256']):
        raise ValueError('Checkpoint base settings differ from fresh source')
    for key in ('currentTestIndex', 'currentTestSteps', 'structuralSteps', 'displayCounter'):
        if type(controls[key]) is not int or controls[key] < 0:
            raise ValueError('Invalid checkpoint integer: ' + key)
    case = controls['currentTestIndex']
    initialized = controls['initialized']
    steps = controls['structuralSteps']
    case_steps = controls['currentTestSteps']
    history = controls['adaptiveHistory']
    if (case > 5 or type(initialized) is not bool or
            case_steps < 1 or case_steps > steps or
            controls['displayCounter'] > 0xffffffff or
            (case == 5 and initialized) or (case == 0 and not initialized) or
            type(history['counter']) is not int or history['counter'] != steps & 0xffffffff or
            type(history['stagnant_samples']) is not int or
            not 0 <= history['stagnant_samples'] <= 0xffffffff):
        raise ValueError('Checkpoint controller counters/phase mismatch')
    complete = controls['completedTests']
    if (len(complete) != case or any(row['test_index'] != i or
            row['completion']['complete'] is not True for i, row in enumerate(complete))):
        raise ValueError('Checkpoint completed-test sequence mismatch')
    return controls, manifest_digest, schema


def restore(pipeline, controls, folder, *, model):
    """Rebuild the last prepared case, then overlay only verified dynamic state.

    At a completion boundary the retained state belongs to the previous test;
    the next normal initialization still has to execute its display update.
    """
    case = controls['currentTestIndex']
    initialized = controls['initialized']
    prepared_case = case if initialized else case - 1
    stored_settings = controls['currentSettings']
    settings, symmetric = structural_settings(pipeline.base,
        test_index=prepared_case, total_mass=pipeline.total_mass, **pipeline.condition)
    for name in ('ramp', 'damping'):
        value = stored_settings[name]
        if type(value) not in (int, float) or not 0 <= value <= 1:
            raise ValueError('Invalid retained initialization ' + name)
        settings[name] = value
    if settings != stored_settings:
        raise ValueError('Checkpoint current settings differ from structural test')
    prepared = prepare_structural_test(model, settings, axisymmetric=symmetric)
    state, steps = read_checkpoint(Path(folder) / 'state.json.gz', prepared.state,
        source_sha256=model.sha256, settings_sha256=controls['settingsSha256'],
        observation_mode='tyre_build_fresh_structure')
    case_steps = controls['currentTestSteps']
    if steps != controls['structuralSteps'] or state.step_counter != (case_steps - 1) & 0xffffffff:
        raise ValueError('Checkpoint integration counters differ')
    contact = tuple(controls['contact'])
    if (len(contact) != len(state.positions) or
            any(type(v) not in (int, float) or not math.isfinite(v) or v < 0 for v in contact)):
        raise ValueError('Invalid checkpoint contact history')
    pipeline.prepared = prepared
    pipeline.state = state
    pipeline.contact = contact
    pipeline.history = AdaptiveHistory(**controls['adaptiveHistory'])
    pipeline.display_counter = controls['displayCounter']
    pipeline.case_index = case
    pipeline.initialized = initialized
    pipeline.symmetric = symmetric
    pipeline.current_settings = settings
    pipeline.completed = controls['completedTests']
    if pipeline.bulk_force_kernel is not None and symmetric:
        prepared.assembly_inputs['bulk_force_kernel'] = pipeline.bulk_force_kernel
    count = len(state.positions)
    active = count // prepared.assembly_inputs['sections'] if symmetric else count
    metric = completion_metric(state.forces[:active], total_mass=pipeline.total_mass,
        full_state_count=count, section_count=prepared.assembly_inputs['sections'], axisymmetric=symmetric)
    if not initialized:
        if case_steps % (1000 if symmetric else 100) or not metric.complete:
            raise ValueError('Checkpoint claims completion outside native convergence boundary')
    pipeline.last_completion = metric
    return steps, case_steps, metric
