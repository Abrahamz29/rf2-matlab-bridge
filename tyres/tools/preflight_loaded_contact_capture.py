"""Offline eligibility gate for a previously source/profile-gated idle snapshot."""
import argparse
import json
import math
from pathlib import Path
from capture_rf2_qsa_snapshot import EXPECTED_SOURCE


def preflight(snapshot,expected_tgm_sha256):
    if snapshot['source_sha256']!=EXPECTED_SOURCE or snapshot['tgm_sha256']!=expected_tgm_sha256:
        raise ValueError('Executable/TGM identity mismatch')
    if any(snapshot['ui_flags'].values()):raise ValueError('Observed physics/automation controls are not idle')
    c=snapshot['realtime_controller']
    if c['test_mode']>-2 or c['pending_single_step']!=0 or c['sample_rate']<=0 or c['single_step_dt']!=1./c['sample_rate']:
        raise ValueError('Normal idle single-step gate failed')
    rc=snapshot['runtime_contacts'];contacts=rc['contacts'];n=rc['active_count']
    if not 1<=n<=504 or n!=len(contacts):raise ValueError('No nonempty bounded active contact list')
    ids=[x['pool_index'] for x in contacts]
    if len(set(ids))!=n or any(type(i) is not int or not 0<=i<504 for i in ids):raise ValueError('Invalid pool membership')
    if [x['active_index'] for x in contacts]!=list(range(n)):raise ValueError('Inverse active order mismatch')
    depths=[x['candidate_depth_c0'] for x in contacts]
    if not all(map(math.isfinite,depths)) or max(depths)<=0:raise ValueError('No positive collision candidate depth')
    live=sum(((x['packed_states']&3)!=0)+(((x['packed_states']>>2)&3)!=0) for x in contacts)
    if live==0:raise ValueError('No established bristle; bootstrap step still required')
    return dict(active_count=n,positive_depth_records=sum(x>0 for x in depths),max_candidate_depth=max(depths),
                established_bristles=live,dt=c['single_step_dt'],
                scope='Eligible idle preflight only; same-invocation topology must confirm contact-enter remains loaded')


if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('snapshot',type=Path);p.add_argument('--tgm-sha256',required=True)
    a=p.parse_args();print(json.dumps(preflight(json.loads(a.snapshot.read_text()),a.tgm_sha256),indent=2))
