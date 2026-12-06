"""Condense the raw lab outputs and record independently auditable inputs."""
import hashlib
import re
from assay import ALT, BASE, CORE, HERE, REF, ROOT, load, os, Path, save, source_file


def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def sources(directory):
    pool = ['rf2_qsa_patch_workspace.c']
    hashes = {}
    while pool:
        name = pool.pop()
        if name in hashes:
            continue
        path = directory / name
        hashes[name] = digest(path)
        includes = re.findall(r'^\s*#\s*include\s*"([^"]+)"', path.read_text(), re.M)
        pool.extend(child for child in includes if (directory / child).is_file())
    return dict(sorted(hashes.items()))


def main():
    endpoints = load(HERE / 'finite-endpoints.json')
    primary = load(REF)
    alternate = load(ALT)
    def short(path):
        return str(path.relative_to(ROOT)) if path.is_relative_to(ROOT) else str(path)

    def inputs(path, report):
        source = source_file(report)
        return dict(report=short(path), reportSha256=digest(path), tgm=short(source), tgmSha256=digest(source),
                    condition=report['conditions'][0])

    geom = []
    for row in load(HERE / 'holdouts.json'):
        geom.append(dict(shape=row['shape'], fullCase=row['case'], windows=[
            {'start': item['start'], 'end': item['end'], **item['variants']['4']} for item in row['series']]))
    r1 = {}
    for mode,name in [('regular','r1-current-400.json'),('candidate','r1-compact-s4-3-400.json')]:
        r = load(HERE / name)
        r1[mode] = dict(end=r['end'], marker=r['trajectory'][-1], steps=r['enteredSteps'])
        if mode == 'candidate':
            r1[mode].update(regular=r['regular'], projected=r['projected'], rejectedBlocks=r['rejectedBlocks'])
    oracle = []
    for case in (3,4):
        one = load(HERE / f'grid-kinematic-s4-{case}-400.json')
        two = load(HERE / f'grid-compact-s4-{case}-400.json')
        assert one['end'] == two['end'] and one['trajectory'] == two['trajectory']
        oracle.append(dict(case=case, steps=400, identicalStateAndController=True, end=two['end'],
                           fullOracleExcessAmongAccepted=one['acceptedWithExceededFullOracle'], projected=two['projected']))
    local = Path(os.environ.get('RF2_SECTOR_NATIVE', ROOT/'tyres/tools/native'))
    data = dict(scope='One complete full-grid F_y then M_y pair at one grid point and partial second construction.',
                reference=inputs(REF, primary), secondConstruction=inputs(ALT, alternate),
                archivedRegularCoreSha256=digest(CORE), localExactAndCompactBaseSources=sources(local),
                generatedCompactUnitSha256=digest(HERE/'spatial.c'),
                workerCount=6, temporalRefreshSteps=32, lastRegularStepsPer100=8,
                sentinel=dict(absoluteFractionOfControllerTolerance=.1, relativeFractionOfPeakNodeForce=.0001),
                sourceArtifacts={p.name:digest(p) for p in (HERE/'hook.h', HERE/'build.py')},
                primaryFiniteEndpoints=endpoints, matchedInterleaved=load(HERE/'matched.json'),
                archivedCoreInterleaved=load(HERE/'interleaved.json'), secondConstruction400=r1,
                collocationOracle400=oracle, exactRegularHoldouts=geom)
    save(HERE/'result.json', data)


if __name__ == '__main__':
    main()
