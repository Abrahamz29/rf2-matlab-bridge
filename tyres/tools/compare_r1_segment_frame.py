"""Replay one captured 98f150 copied-body ab3790 prediction."""
from __future__ import annotations

import argparse
import hashlib
import json
from pathlib import Path
import struct
import sys

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT), str(ROOT/'tyres/tools')]

from capture_r1_segment_frame import BODY_SIZE, R1_SHA, ANALYSIS_SHA, EXPECTED_SOURCE, validate_directory
from tyres.reconstruction.runtime_rigid_ring import RigidRingState, drift_step


def decode_body(raw: bytes) -> RigidRingState:
    """Read one 0x10..0x158 body span using native rigid offsets."""
    if len(raw) != BODY_SIZE:
        raise ValueError('Exact captured rigid body span required')
    def doubles(offset, n):
        return struct.unpack_from('<'+str(n)+'d', raw, offset-0x10)
    return RigidRingState(position=doubles(0x40,3), velocity=doubles(0x28,3),
                          orientation=doubles(0x90,9), momentum=doubles(0x110,3),
                          angular_velocity=doubles(0xe0,3), inverse_mass=doubles(0x58,1)[0],
                          principal_inertia=doubles(0x140,3),
                          inverse_principal_inertia=doubles(0xf8,3),
                          inverse_world_inertia=doubles(0x60,6),
                          rotation_counter=struct.unpack_from('<I',raw,0xd8-0x10)[0])


def _comparison(a: RigidRingState, b: RigidRingState):
    field_names = ('position','velocity','orientation','momentum','angular_velocity',
                   'inverse_mass','principal_inertia','inverse_principal_inertia',
                   'inverse_world_inertia','rotation_counter')
    rows = {}
    total_exact = total = 0
    for name in field_names:
        left, right = getattr(a,name), getattr(b,name)
        if not isinstance(left, tuple):
            left,right = (left,),(right,)
        exact = sum((x == y if name == 'rotation_counter' else struct.pack('<d',x) == struct.pack('<d',y))
                    for x,y in zip(left,right))
        rows[name] = dict(exact=exact, fields=len(left))
        total_exact += exact;total += len(left)
    return dict(exact=total_exact, fields=total, by_field=rows)


def compare(folder: Path, tgm: Path, analysis: Path) -> dict:
    folder,tgm,analysis = Path(folder),Path(tgm),Path(analysis)
    manifest = json.loads((folder/'manifest.json').read_text(encoding='utf-8'))
    before = json.loads((folder/'before.json').read_text(encoding='utf-8'))
    if (hashlib.sha256(tgm.read_bytes()).hexdigest()!=R1_SHA or
            hashlib.sha256(analysis.read_bytes()).hexdigest()!=ANALYSIS_SHA or
            manifest['tgm_sha256']!=R1_SHA or manifest['source_sha256']!=EXPECTED_SOURCE or
            manifest['static_gate']['analysis_sha256']!=ANALYSIS_SHA or
            before['source_sha256']!=EXPECTED_SOURCE or before['tgm_sha256']!=R1_SHA):
        raise ValueError('Frame capture/source identity mismatch')
    config=manifest['configuration']
    observation=validate_directory(folder,runtime=config['runtime'],base=config['base'],
                                   require_positive_dt=config.get('requirePositiveDt',False),
                                   max_frame_calls=config.get('maxFrameCalls',1))
    if observation['raw_sha256']!=manifest['raw_sha256']:
        raise ValueError('Frame manifest raw hashes mismatch')
    pre=(folder/'pre.bin').read_bytes();post=(folder/'post.bin').read_bytes()
    runtime_state=decode_body(pre[:BODY_SIZE]);copied_state=decode_body(pre[BODY_SIZE:])
    native_state=decode_body(post)
    predicted=drift_step(copied_state,observation['duration'])
    copied=_comparison(runtime_state,copied_state)
    replay=_comparison(predicted,native_state)
    frame_exact=sum(struct.pack('<d',x)==struct.pack('<d',y)
                    for field in ('position','orientation')
                    for x,y in zip(getattr(predicted,field),getattr(native_state,field)))
    return dict(status='exact' if replay['exact']==replay['fields'] else 'divergent',
                duration_s=observation['duration'],frame_calls=observation['frame_calls'],
                skipped_zero=observation['skipped_zero'],runtime_to_copy=copied,
                predictor_vs_native=replay,frame_exact=frame_exact,frame_fields=12,
                raw_sha256=observation['raw_sha256'],tgm_sha256=R1_SHA,
                executable_sha256=EXPECTED_SOURCE,
                limitations=['One captured 98f150 nested drift, not a TGM-to-ring-state trajectory',
                             '9ac770 source/state force and center preparation before the copy is separate',
                             'No terrain or contact generation established'])


def main() -> None:
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('capture',type=Path)
    parser.add_argument('tgm',type=Path)
    parser.add_argument('--analysis',type=Path,
                        default=ROOT/'tyres/output/reconstruction/modmode-runtime/modmode.analysis.pe')
    parser.add_argument('--out',type=Path,required=True)
    args=parser.parse_args()
    if args.out.exists():
        parser.error('Fresh output path required')
    result=compare(args.capture,args.tgm,args.analysis)
    args.out.write_text(json.dumps(result,indent=2,allow_nan=False)+'\n',encoding='utf-8')
    print(json.dumps({k:result[k] for k in ('status','duration_s','frame_exact','frame_fields')}))


if __name__=='__main__':
    main()
