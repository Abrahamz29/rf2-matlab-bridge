"""Certify conditional deterministic equivalence of singleton Patch cases 1..6.

No new solver checkpoints are made. The certificate identifies shared source
trajectory outputs and correct absolute adaptive counters, not six separately
converged runs or six new native validations.
"""
from __future__ import annotations

import argparse
import gzip
import hashlib
import json
from pathlib import Path
import struct
import sys

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT), str(ROOT / 'tyres/tools')]
from capture_source_sport_case2_entry import sha
from solve_patch_contact_bounded import _records
from build_sport225_source_patch_volume import source_sample
from build_sport225_source_lookup_precursor import rim_volume_from_tgm
from tyres.reconstruction.qsa_geometry import geometry_from_tgm
from tyres.reconstruction.qsa_patch_source_setup import patch_source_settings
from tyres.reconstruction.qsa_patch_structural_grid import prepare_patch_from_profiles
from tyres.reconstruction.tgm_input import load_tgm

TGM = ROOT / 'tyres/scenarios/qsa_matrix_validation/sport225_onepoint_legacy.tgm'
GRID = ROOT / 'tyres/output/reconstruction/sport225-case0-source-patch-profile-20261205.f64le'
MANIFEST = ROOT / 'tyres/output/reconstruction/sport225-patch-mixed-volume-complete-case1-20261205.json'
SERIES = ROOT / 'tyres/output/reconstruction/sport225-patch-cases0t7-to6-block-v3-20261205'
SOURCE_RD = ROOT / 'tyres/output/reconstruction/sport225-case1-source-patch-rd-v3-20261205'
VOLUME = ROOT / 'tyres/output/reconstruction/sport225-patch-source-volume-complete-case1-20261205.json'
DEPENDENCIES = (
    'tyres/tools/native/rf2_qsa_fast_block_v3.c',
    'tyres/tools/native/rf2_qsa_fast.c',
    'tyres/reconstruction/qsa_fast_patch_block_v3.py',
    'tyres/reconstruction/qsa_automated.py',
    'tyres/reconstruction/qsa_patch_source_setup.py',
    'tyres/reconstruction/qsa_patch_structural_grid.py',
    'tyres/reconstruction/qsa_patch_case_producer.py',
    'tyres/reconstruction/qsa_patch_test_record.py',
    'tyres/reconstruction/qsa_patch_d.py',
    'tyres/reconstruction/qsa_patch_test_area.py',
    'tyres/reconstruction/qsa_patch_cross_fill.py',
    'tyres/reconstruction/qsa_volume.py',
    'tyres/tools/prepare_sport_patch_next_block_v3.py',
    'tyres/tools/solve_patch_contact_fast_block_v3_bounded.py',
    'tyres/tools/build_sport225_source_patch_cases_v3.py',
)
HISTORY_OTHER = ('previous_mean', 'previous_previous_mean',
                 'reference_mean', 'stagnant_samples')


def _entry(folder: Path, case: int, test: int, tgm_hash: str, grid_hash: str):
    meta = json.loads((folder / 'manifest.json').read_text())
    if (meta.get('next_case'), meta.get('next_test'), meta.get('tgm_sha256'),
            meta.get('grid_sha256')) != (case, test, tgm_hash, grid_hash):
        raise ValueError(f'Case{case}/Test{test} entry identity differs')
    controls, history = (folder / name for name in ('controls.json','history.json'))
    if sha(controls) != meta['controls_sha256'] or sha(history) != meta['history_sha256']:
        raise ValueError(f'Case{case}/Test{test} entry payload hash differs')
    return meta, json.loads(controls.read_text()), json.loads(history.read_text())


def _same_floats(a, b) -> bool:
    return struct.pack('<d', float(a)) == struct.pack('<d', float(b))


def _body_equal(first: dict, second: dict) -> bool:
    return all(_same_floats(first[key], second[key]) for key in HISTORY_OTHER)


def _check_handoff(entry_meta: dict, controls: dict, history: dict,
                   predecessor: dict) -> None:
    previous=(ROOT/predecessor['report']).resolve()
    checkpoint=previous.with_suffix('.checkpoint')
    prior_report=json.loads(previous.read_text())
    with gzip.open(checkpoint/'state.json.gz','rt') as stream:
        prior_state=json.load(stream)
    prior_control=json.loads((checkpoint/'control.json').read_text())
    if ((entry_meta['previous_case'],entry_meta['previous_test']) !=
            (prior_report['case'],prior_report['test']) or
            entry_meta['previous_report_sha256'] != sha(previous) or
            entry_meta['previous_checkpoint_manifest_sha256'] !=
                sha(checkpoint/'manifest.json') or
            history != prior_control['adaptive_history'] or
            not _same_floats(controls['ramp'],prior_state['ramp']) or
            not _same_floats(controls['damping'],prior_state['damping'])):
        raise ValueError('Entry does not carry full preceding source cycle state')


def build(*, manifest_path: Path = MANIFEST, series: Path = SERIES,
          source_rd: Path = SOURCE_RD, volume_report: Path = VOLUME,
          tgm_path: Path = TGM,
          grid_path: Path = GRID,
          case2_test0_report: Path | None = None) -> dict:
    manifest_path, series, source_rd = map(Path,(manifest_path,series,source_rd))
    model = load_tgm(tgm_path).require_valid()
    if sha(grid_path) != (spec := json.loads(manifest_path.read_text()))['structural_grid_sha256'] or \
            model.sha256 != spec['tgm_sha256'] or \
            spec.get('kind') != 'sport225_source_patch_volume_input' or \
            1 not in spec.get('complete_cases', []):
        raise ValueError('Pinned completed Case1 source manifest required')
    axes = tuple(model.axes[key] for key in
                 ('GaugePressure','CarcassTemperature','RotationSquared'))
    counts = tuple(map(len,axes))
    if counts != (1,1,1):
        raise ValueError('Singleton structural axes required')
    records, kind = _records(grid_path, counts=counts, nodes=len(model.nodes))
    if kind != 'outer_profiles_only':
        raise ValueError('Expected source profile-only structural grid')
    geometry = geometry_from_tgm(model)
    rim = rim_volume_from_tgm(model)
    volume=json.loads(Path(volume_report).read_text())
    if (volume.get('kind')!='sport225_source_patch_volume_header9_11' or
            volume.get('input_manifest_sha256')!=sha(manifest_path) or
            volume.get('tgm_sha256')!=model.sha256 or
            set(volume.get('completed_case_fits',{}))!={'0','1'}):
        raise ValueError('Case0/1 source volume report/manifest differs')
    rd_report = json.loads((source_rd/'report.json').read_text())
    if (rd_report.get('case'),rd_report.get('complete'),rd_report.get('completed_tests'),
            rd_report.get('manifest_sha256'),rd_report.get('input_origin')) != (
            1,True,10,sha(manifest_path),'source_native_seeded'):
        raise ValueError('Case1 Source R/D report identity differs')
    for name,key in (('patch-r16.f64le','patch_r_sha256'),
                     ('patch-d49x12x13.f32le','patch_d_sha256')):
        if sha(source_rd/name) != rd_report[key]:
            raise ValueError(f'Case1 source {name} differs')
    for name,digest in rd_report['loaded_local_source_sha256'].items():
        if sha(ROOT/name) != digest:
            raise ValueError(f'Case1 Source R/D module changed: {name}')
    rows = [row for row in spec['entries'] if row['case']==1]
    if [row['test'] for row in rows] != list(range(10)):
        raise ValueError('Ten ordered Case1 source tests required')
    case0_rows=[row for row in spec['entries'] if row['case']==0]
    if [row['test'] for row in case0_rows]!=list(range(10)):
        raise ValueError('Ten ordered Case0 source predecessors required')
    for row in case0_rows:
        p=(ROOT/row['report']).resolve()
        if (not p.is_relative_to(ROOT) or sha(p)!=row['report_sha256'] or
                sha(p.with_suffix('.checkpoint')/'manifest.json')!=row['checkpoint_manifest_sha256']):
            raise ValueError('Immutable Case0 source predecessor differs')
        source_sample(p,case=0,test=row['test'],model=model,
            inner_x=tuple(g.inner[0] for g in geometry),rim_volume=rim)
    entry0, control0, history0 = _entry(series/'case1-test0-entry',1,0,
                                         model.sha256,sha(grid_path))
    entry2, control2, history2 = _entry(series/'case2-test0-entry',2,0,
                                         model.sha256,sha(grid_path))
    _check_handoff(entry0,control0,history0,case0_rows[-1])
    _check_handoff(entry2,control2,history2,rows[-1])
    if (series/'case1-test0-entry'/'controls.json').read_bytes() != \
            (series/'case2-test0-entry'/'controls.json').read_bytes() or \
            not _body_equal(history0,history2) or \
            history0['counter']&3 != history2['counter']&3:
        raise ValueError('Case1/2 cycle-entry controls or modulo-history differ')
    tests=[]; prior=None
    for row in rows:
        test=row['test']
        report_path=(ROOT/row['report']).resolve()
        checkpoint=report_path.with_suffix('.checkpoint')
        if not report_path.is_relative_to(ROOT) or \
                sha(report_path)!=row['report_sha256'] or \
                sha(checkpoint/'manifest.json')!=row['checkpoint_manifest_sha256']:
            raise ValueError(f'Case1/Test{test} immutable report/manifest differs')
        checked=source_sample(report_path,case=1,test=test,model=model,
            inner_x=tuple(g.inner[0] for g in geometry),rim_volume=rim)
        report=json.loads(report_path.read_text())
        if report['backend']!='fast_block_v3' or report.get('source_only') is not False:
            raise ValueError('Only actual source-native-seeded Block V3 test admitted')
        entry_dir=series/f'case1-test{test}-entry'
        entry,controls,history=_entry(entry_dir,1,test,model.sha256,sha(grid_path))
        if test>0:
            _check_handoff(entry,controls,history,rows[test-1])
        if sha(entry_dir/'controls.json')!=report['provenance']['controls_sha256'] or \
                sha(entry_dir/'history.json')!=report['provenance']['history_sha256']:
            raise ValueError(f'Case1/Test{test} entry/report provenance differs')
        if prior is not None and history['counter'] != prior:
            raise ValueError('Case1 history-counter handoff differs')
        sweep1 = patch_source_settings(controls,axes=axes,
            structural_records=records,nodes=len(model.nodes),sections=122,
            case=1,test=test,normal=(0.,1.,0.))
        for case in range(2,7):
            sweep = patch_source_settings(controls,axes=axes,
                structural_records=records,nodes=len(model.nodes),sections=122,
                case=case,test=test,normal=(0.,1.,0.))
            if sweep != sweep1:
                raise ValueError(f'Case{case}/Test{test} source settings/sweep differ')
        final_control=json.loads((checkpoint/'control.json').read_text())
        final_history=final_control['adaptive_history']
        if final_history['counter'] != (history['counter']+report['steps'])&0xffffffff:
            raise ValueError(f'Case1/Test{test} counter increment differs')
        prior=final_history['counter']
        tests.append(dict(test=test,steps=report['steps'],
            report_sha256=checked['report_sha256'],
            checkpoint_manifest_sha256=checked['checkpoint_manifest_sha256'],
            entry_manifest_sha256=sha(entry_dir/'manifest.json'),
            entry_controls_sha256=entry['controls_sha256'],
            entry_history_sha256=entry['history_sha256'],
            base_entry_counter=history['counter'],
            base_exit_counter=final_history['counter']))
    cycle_steps=sum(row['steps'] for row in tests)
    if history2['counter'] != (history0['counter']+cycle_steps)&0xffffffff:
        raise ValueError('Case2 entry counter does not equal one Case1 cycle')
    source_dependencies={name:sha(ROOT/name) for name in DEPENDENCIES}
    c_binary=ROOT/'tyres/output/reconstruction/native/rf2_qsa_fast_block_v3_checked.dll'
    c_build=c_binary.with_suffix('.build.json')
    build_meta=json.loads(c_build.read_text())
    if sha(c_binary)!=build_meta['output_sha256'] or \
            any(sha(ROOT/'tyres/tools/native'/name)!=digest
                for name,digest in build_meta['sources'].items()):
        raise ValueError('Resident C kernel binary/source inventory differs')
    optional=None
    if case2_test0_report is not None:
        case2_report=Path(case2_test0_report)
        observed=json.loads(case2_report.read_text())
        if (observed.get('case'),observed.get('test'),observed.get('complete'),
                observed.get('stopped'),observed.get('backend')) != (
                2,0,True,'converged_block','fast_block_v3'):
            raise ValueError('Completed actual Case2/Test0 required')
        source_sample(case2_report,case=2,test=0,model=model,
            inner_x=tuple(g.inner[0] for g in geometry),rim_volume=rim)
        base=json.loads((ROOT/rows[0]['report']).read_text())
        left=Path(ROOT/rows[0]['report']).with_suffix('.checkpoint')
        right=case2_report.with_suffix('.checkpoint')
        with gzip.open(left/'state.json.gz','rt') as stream: state1=json.load(stream)
        with gzip.open(right/'state.json.gz','rt') as stream: state2=json.load(stream)
        setting_hashes=(state1.pop('settings_sha256'),state2.pop('settings_sha256'))
        control1=json.loads((left/'control.json').read_text())
        control2=json.loads((right/'control.json').read_text())
        hist1=control1.pop('adaptive_history');hist2=control2.pop('adaptive_history')
        if (state1!=state2 or control1!=control2 or
                not _body_equal(hist1,hist2) or
                hist2['counter'] != (hist1['counter']+cycle_steps)&0xffffffff or
                observed['steps']!=base['steps'] or
                not _same_floats(observed['combined_error_n'],base['combined_error_n'])):
            raise ValueError('Actual Case2/Test0 physical end differs from Case1')
        optional=dict(actual_case2_test0_report_sha256=sha(case2_report),
                      actual_case2_test0_checkpoint_manifest_sha256=sha(right/'manifest.json'),
                      distinct_administrative_settings_sha256=setting_hashes,
                      physical_state_exact=True)
    cases=[]
    for case in range(1,7):
        offset=(case-1)*cycle_steps
        cases.append(dict(case=case,kind='deterministic_equivalence',
            actual_source_solver_case=(case==1),
            cycle_entry_counter=(history0['counter']+offset)&0xffffffff,
            cycle_exit_counter=(history0['counter']+offset+cycle_steps)&0xffffffff,
            per_test_counters=[dict(test=row['test'],
                entry=(row['base_entry_counter']+offset)&0xffffffff,
                exit=(row['base_exit_counter']+offset)&0xffffffff) for row in tests],
            patch_r_sha256=rd_report['patch_r_sha256'],
            patch_d_sha256=rd_report['patch_d_sha256'],
            volume_fit_coefficients=volume['completed_case_fits']['1']['coefficients']))
    return dict(schema=1,kind='sport225_patch_singleton_deterministic_equivalence',
        certified=optional is not None,
        certification_scope=('entry_static_and_actual_test0' if optional else
                             'entry_static_pending_actual_test0'),
        source_only=False,input_origin='source_native_seeded',
        no_new_checkpoints=True,no_new_native_validations=True,
        input_manifest=str(manifest_path),input_manifest_sha256=sha(manifest_path),
        series_dir=str(series),source_rd_dir=str(source_rd),
        volume_report=str(volume_report),volume_report_sha256=sha(volume_report),
        source_rd_report_sha256=sha(source_rd/'report.json'),
        case2_test0_report=str(case2_test0_report) if case2_test0_report else None,
        tgm_path=str(tgm_path),tgm_sha256=model.sha256,
        grid_path=str(grid_path),grid_sha256=sha(grid_path),
        case1_entry_manifest_sha256=sha(series/'case1-test0-entry'/'manifest.json'),
        case2_entry_manifest_sha256=sha(series/'case2-test0-entry'/'manifest.json'),
        counter_modulo=4,case1_cycle_steps=cycle_steps,
        source_dependencies_sha256=source_dependencies,
        resident_c_binary_sha256=sha(c_binary),
        resident_c_build_manifest_sha256=sha(c_build),
        producer_sha256=sha(Path(__file__)),
        actual_case2_test0=optional,
        base_case1_tests=tests,derived_cases=cases,
        limitation='Cases2..6 are a deterministic equivalence from Case1, not independently converged source runs; all inherit native-seeded grid/controller ancestry.')


def validate_certificate(path: Path) -> dict:
    saved=json.loads(Path(path).read_text())
    actual=build(manifest_path=Path(saved['input_manifest']),
                 series=Path(saved['series_dir']),
                 source_rd=Path(saved['source_rd_dir']),
                 volume_report=Path(saved['volume_report']),
                 tgm_path=Path(saved['tgm_path']),
                 grid_path=Path(saved['grid_path']),
                 case2_test0_report=(Path(saved['case2_test0_report'])
                     if saved.get('case2_test0_report') else None))
    if json.dumps(actual,sort_keys=True) != json.dumps(saved,sort_keys=True):
        raise ValueError('Certificate evidence or producer changed')
    return actual


def main() -> None:
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--manifest',type=Path,default=MANIFEST)
    p.add_argument('--series',type=Path,default=SERIES)
    p.add_argument('--source-rd',type=Path,default=SOURCE_RD)
    p.add_argument('--volume-report',type=Path,default=VOLUME)
    p.add_argument('--case2-test0-report',type=Path)
    p.add_argument('--out',type=Path,required=True)
    a=p.parse_args()
    if a.out.exists():p.error('Choose a fresh certificate path')
    result=build(manifest_path=a.manifest,series=a.series,
                 source_rd=a.source_rd,volume_report=a.volume_report,
                 case2_test0_report=a.case2_test0_report)
    a.out.write_text(json.dumps(result,indent=2,allow_nan=False)+'\n')
    print(json.dumps({'certified':result['certified'],
                      'case1_cycle_steps':result['case1_cycle_steps'],
                      'case6_exit_counter':result['derived_cases'][-1]['cycle_exit_counter']}))


if __name__=='__main__':main()
