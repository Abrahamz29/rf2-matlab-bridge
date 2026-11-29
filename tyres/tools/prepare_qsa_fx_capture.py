"""Offline opt-in plan for a future single-invocation native Fx matrix capture.

No process access, injected script or executable hook is created by this module.
Register-derived ranges must be validated by the future recorder at each barrier.
"""
import argparse
import hashlib
import json
from pathlib import Path

EXPECTED_EXE = '0a4ef600332836a269c0ccdb2a293f018bc3d9ed3d3e48ac07584edb4e938460'
PREFERRED_BASE = 0x140000000
POINTS = (
    ('entry', 0x14099f260, 'RCX == expected QSA; EDX == 1; bind invocation/thread'),
    ('completion_passed', 0x1409a0b2a, 'R15 == QSA; same invocation; completion branch fell through'),
    ('fx_center_returned', 0x1409a103b, 'R15 == QSA; EBX == 1; read RAX output[3] and selected header'),
    ('fx_rotation_returned', 0x1409a106f, 'R15 == QSA; EBX == 1; read RBP-0x50 output[3]'),
    ('fx_matrix_written', 0x1409a1088, 'R15 == QSA; EBX == 1; both Fx matrix stores complete'),
    ('solve_returned', 0x1409a1342, 'same invocation; record EAX status and R12D column 0..5'),
    ('header_written', 0x1409a147b, 'same invocation; EBX == 1; all twelve header stores complete'),
)


def prepare_plan(exe_sha256, module_base, qsa, *, opt_in=False, repo=None):
    if not opt_in:
        raise ValueError('Explicit offline preparation opt-in required')
    if exe_sha256 != EXPECTED_EXE:
        raise ValueError('Unrecognized executable identity')
    for value in (module_base, qsa):
        if not isinstance(value, int) or isinstance(value, bool) or not 0x10000 <= value < 0x0000800000000000 or value % 8:
            raise ValueError('Explicit aligned canonical user addresses required')
    repo = Path(repo) if repo else Path(__file__).resolve().parents[2]
    asm_path = repo/'tyres/output/reconstruction/modmode-runtime/0x14099f260.asm'
    raw = asm_path.read_bytes()
    asm = raw.decode('utf-8-sig')
    for _, address, _ in POINTS:
        if f'0x{address:x}:' not in asm:
            raise ValueError('Required instruction absent from retained assembly')
    return {
        'mode': 'offline preparation only; not an attach implementation',
        'source_sha256': exe_sha256,
        'evidence_asm_sha256': hashlib.sha256(raw).hexdigest(),
        'qsa': hex(qsa), 'module_base': hex(module_base),
        'hooks': [dict(name=name, preferred_va=hex(va), rva=hex(va-PREFERRED_BASE),
                       loaded_va=hex(module_base+va-PREFERRED_BASE), gate=gate) for name, va, gate in POINTS],
        'fixed_ranges': [dict(label='test_id', address=hex(qsa+0x258), size=4),
                         dict(label='matrix_36_f64', address=hex(qsa+0x2b8), size=288),
                         dict(label='total_mass', address=hex(qsa+0xa88), size=8)],
        'dynamic_ranges': {
            'fx_center_returned': ['RAX:24 center', 'RDI+R14*8:192 selected header; retain pointer'],
            'fx_rotation_returned': ['RBP-0x50:24 rotation'],
            'header_written': ['retained selected header pointer:192']},
        'event_bounds': {'entry': 1, 'completion_passed': 1, 'fx_center_returned': 1,
                         'fx_rotation_returned': 1, 'fx_matrix_written': 1,
                         'solve_returned': 6, 'header_written': 1},
        'policy': ['One accepted invocation and thread only; reject re-entry or missing/duplicate events',
                   'Reject unless stored test_id is1 and entry EDX is1',
                   'Require six solve columns0..5 in order and EAX==0 before asserting inverse validity',
                   'Bind selected record pointer at center event; validate against admitted lookup allocation and grid bounds',
                   'Capture finite actual force amplitude XMM9 if backend proves raw double register access; otherwise validate mass*40 separately',
                   'Cap recorded payload at4096 bytes; no scanning, target calls or physics writes',
                   'Verify loaded instruction bytes against the admitted decrypted code image before attaching; ASM text alone is insufficient',
                   'Require TGM hash, P/T/omega-squared indices and values, bounded allocation metadata, timeout and detach in recorder'],
        'remaining_blocker': 'Recorder and live byte/pointer admission are intentionally not implemented; this artifact alone cannot perform a capture.'}


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--prepare-only', action='store_true')
    p.add_argument('--exe-sha256', required=True)
    p.add_argument('--module-base', required=True, type=lambda s:int(s,0))
    p.add_argument('--qsa', required=True, type=lambda s:int(s,0))
    p.add_argument('--out', required=True, type=Path)
    a=p.parse_args()
    result=prepare_plan(a.exe_sha256,a.module_base,a.qsa,opt_in=a.prepare_only)
    a.out.parent.mkdir(parents=True,exist_ok=True)
    with a.out.open('x',encoding='utf-8') as f:json.dump(result,f,indent=2)

if __name__=='__main__':main()
