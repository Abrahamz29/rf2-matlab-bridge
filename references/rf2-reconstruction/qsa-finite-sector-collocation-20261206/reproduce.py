"""Reproduce the Windows lab measurement in a fresh ignored directory."""
import argparse
import hashlib
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile


HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[2]
SCRIPTS = ('assay.py','build.py','trajectory.py','analyze.py','check.py','summarize.py','hook.h')


def verify(path, expected):
    if not path.is_file() or hashlib.sha256(path.read_bytes()).hexdigest() != expected:
        raise SystemExit(f'Missing or different measured input: {path}')


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--full', action='store_true', help='include FY/MY endpoints, held-out forces and timing')
    args = parser.parse_args()
    data = json.loads((HERE/'result.json').read_bytes())
    env = os.environ.copy()
    for arg, key in [('RF2_SECTOR_REF','reference'),('RF2_SECTOR_ALT_REF','secondConstruction')]:
        path = Path(env.get(arg, ROOT/data[key]['report'])).resolve()
        verify(path, data[key]['reportSha256'])
        env[arg] = str(path)
    core = Path(env.get('RF2_SECTOR_CORE', ROOT/'tyres/output/target43-current-3e3534b/core/rf2_native_core.dll')).resolve()
    verify(core, data['archivedRegularCoreSha256'])
    env['RF2_SECTOR_CORE'] = str(core)
    archived = ROOT/'tyres/output/target43-force-and-reset-cold/source/tyres/tools/native'
    native = Path(env.get('RF2_SECTOR_NATIVE', archived if archived.is_dir() else ROOT/'tyres/tools/native')).resolve()
    for name, sha in data['localExactAndCompactBaseSources'].items():
        verify(native/name, sha)
    env['RF2_SECTOR_NATIVE'] = str(native)
    for name, sha in data['sourceArtifacts'].items():
        verify(HERE/name, sha)
    out = Path(tempfile.mkdtemp(prefix='sector-collocation-',dir=ROOT/'tyres/output'))
    for name in SCRIPTS:
        shutil.copyfile(HERE/name, out/name)
    print(f'Lab results: {out}', flush=True)

    def run(script, *arguments):
        subprocess.run([sys.executable,'-B',out/script,*arguments], cwd=ROOT,env=env,check=True)

    def trial(mode, steps, *cases, alternate=False):
        run('trajectory.py','--mode',mode,'--steps',str(steps),'--cases',*map(str,cases),
            '--source','r1' if alternate else 'grid')

    run('build.py')
    verify(out/'spatial.c', data['generatedCompactUnitSha256'])
    for mode in ('kinematic','compact'):
        trial(mode,400,3,4)
    for case in (3,4):
        def result(mode):
            return json.loads((out/f'grid-{mode}-s4-{case}-400.json').read_bytes())
        oracle = result('kinematic')
        compact = result('compact')
        assert oracle['trajectory'] == compact['trajectory']
        expected = next(x['end'] for x in data['collocationOracle400'] if x['case']==case)
        assert oracle['end'] == compact['end']
        assert {k:compact['end'][k] for k in expected} == expected
    trial('compact',400,3,alternate=True)
    run('check.py','--r1')
    for name in ('regular','candidate'):
        path = 'r1-current-400.json' if name == 'regular' else 'r1-compact-s4-3-400.json'
        actual = json.loads((out/path).read_bytes())
        expected = data['secondConstruction400'][name]
        assert {k:actual['end'][k] for k in expected['end']} == expected['end']
        assert actual['trajectory'][-1] == expected['marker']
    if args.full:
        run('assay.py')
        for mode in ('guarded','compact'):
            trial(mode,17000,3,4)
        run('check.py','--chain','--timing','--matched')
        run('analyze.py')
        run('summarize.py')
        measured = json.loads((out/'result.json').read_bytes())
        for old,new in zip(data['primaryFiniteEndpoints']['results'], measured['primaryFiniteEndpoints']['results']):
            assert old['matrices'] == new['matrices']
            assert [r['candidateSteps'] for r in old['cases']] == [r['candidateSteps'] for r in new['cases']]
    print('Recorded numerical comparisons passed.', flush=True)


if __name__ == '__main__':
    main()
