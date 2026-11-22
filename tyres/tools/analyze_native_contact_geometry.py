"""Reconstruct geometry from an idle native contact snapshot; no force-parity claim."""
import argparse
from collections import Counter
from dataclasses import asdict
import hashlib
import json
from pathlib import Path
import sys
sys.path.insert(0,str(Path(__file__).resolve().parents[2]))
from tyres.reconstruction.runtime_contact_geometry import prepare_contact_geometry,profile_from_runtime52


def analyze(path, repeat=None):
    raw=path.read_bytes(); capture=json.loads(raw); runtime=capture['runtime_contacts']
    if any(capture['ui_flags'].values()):raise ValueError('Idle capture required')
    stable=None;repeat_hash=None
    if repeat is not None:
        second_raw=repeat.read_bytes();second=json.loads(second_raw)
        for field in ('source_sha256','tgm_sha256','pid','controller'):
            if capture[field]!=second[field]:raise ValueError('Repeated capture identity changed')
        if any(second['ui_flags'].values()):raise ValueError('Repeated capture must be idle')
        stable=runtime==second['runtime_contacts'];repeat_hash=hashlib.sha256(second_raw).hexdigest()
    rows=[];states=Counter();max_plane_error=0.
    for contact in runtime['contacts']:
        geometry=prepare_contact_geometry(axis_a=runtime['axis_a'],axis_b=runtime['axis_b'],axis_c=runtime['axis_c'],
            ring_center=runtime['ring_center'],normal=contact['normal'],plane_constant=contact['plane_constant'],
            geometry_cell=contact['geometry_cell'],
            profile_float4=profile_from_runtime52(runtime['runtime52'],contact['material_index']),
            material_thickness_68=contact['material_thickness_68'],remaining_thickness_30=contact['remaining_thickness_30'])
        codes=tuple((contact['packed_states']>>(2*j))&3 for j in range(2))
        states.update(codes)
        n=geometry.normal
        residuals=tuple(((n[1]*p[1]+n[0]*p[0])+n[2]*p[2])-contact['plane_constant'] for p in geometry.projected_points)
        max_plane_error=max(max_plane_error,*map(abs,residuals))
        rows.append(dict(pool_index=contact['pool_index'],geometry_cell=contact['geometry_cell'],
                         material_index=contact['material_index'],bristle_states=codes,
                         geometry=asdict(geometry),plane_equation_residuals=residuals))
    return dict(schema_version=1,capture=str(path),capture_sha256=hashlib.sha256(raw).hexdigest(),
        repeat_sha256=repeat_hash,runtime_snapshot_repeat_exact=stable,source_sha256=capture['source_sha256'],
        tgm_sha256=capture['tgm_sha256'],active_contact_candidates=runtime['active_count'],
        bristle_state_counts=dict(sorted(states.items())),maximum_plane_equation_residual=max_plane_error,
        contacts=rows,limitations=['Geometry uses captured post-step ring state and profile',
            'Native projected-point temporaries were not captured; plane residual is an internal consistency check',
            'Candidate depth and anchor refer to different stages and are not used as equivalent projection references',
            'No force, multi-step trajectory, thermal or wear parity established'])


if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('capture',type=Path);parser.add_argument('--repeat',type=Path);parser.add_argument('--out',type=Path,required=True)
    args=parser.parse_args()
    if args.out.exists():parser.error('Choose a new report path')
    report=analyze(args.capture,args.repeat)
    args.out.parent.mkdir(parents=True,exist_ok=True)
    args.out.write_text(json.dumps(report,indent=2,allow_nan=False)+'\n')
    print(json.dumps({k:v for k,v in report.items() if k!='contacts'},indent=2))
