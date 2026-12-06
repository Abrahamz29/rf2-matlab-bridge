from assay import *
def run():
    ref=load(REF);model,_=grid.source_grid(source_file(ref));mass=source_controls(model)[1]
    reference=ref['completedTests'][:5]
    def matrices(rows):
        rings=[RingObservation(**r) for r in rows]
        C=compliance_from_tests(initial_compliance(),mass,*rings)['matrix'];K=invert_compliance(C)['inverse']
        return {'C':np.array(C),'K':np.array(K)}
    original=matrices([r['ring'] for r in reference])
    results=[]
    for mode in ('guarded','compact','chained'):
        rings=[r['ring'] for r in reference];cases=[]
        for i in (3,4):
            name=f'chained-{i}.json' if mode=='chained' else f'grid-{mode}-s4-{i}-17000.json'
            d=load(HERE/name);assert d['trajectory'][-1]['complete'] and d['failure'] is None
            row=reference[i];rings[i]=d['end']['ring']
            cases.append({'loadCase':i,'regularSteps':row['steps'],'candidateSteps':d['enteredSteps'],
                'regularFinalForceN':row['completion']['combined_error'],'candidateFinalForceN':d['trajectory'][-1]['force'],
                'thresholdN':d['trajectory'][-1]['limit'],'maximumRingCenterDeltaM':float(np.max(np.abs(np.array(rings[i]['center'])-row['ring']['center']))),
                'maximumRingRotationDeltaRad':float(np.max(np.abs(np.array(rings[i]['rotation'])-row['ring']['rotation']))),
                'regularRing':row['ring'],'candidateRing':rings[i],'projected':d['projected'],'trialNativeSeconds':d['wallSeconds'],
                'rejected32StepIntervals':d['rejectedBlocks'],'fullOracleExcessAmongAccepted':d['acceptedWithExceededFullOracle'] if mode=='guarded' else None,
                'computedHexFractionDuringIntegration':((d['regular']*d['meshHexes']+d['compactProcessedHexes'])/
                    (d['enteredSteps']*d['meshHexes'])) if mode!='guarded' else 1.0})
        m=matrices(rings)
        ratio={k:np.divide(100*(v-original[k]),original[k],out=np.zeros_like(v),where=original[k]!=0) for k,v in m.items()}
        results.append(dict(method=mode,cases=cases,usesCandidateCarryFromPreviousFullTest=mode=='chained',diagonalStiffnessErrorsPercent=np.diag(ratio['K']).tolist(),
            rawC30mPerNm=float(m['C'][3,0]),allThreeAxisCasesFromOriginal=True,nativeForceOnlyGettersPreserved=True,
            matrices={k:v.tolist() for k,v in m.items()}))
    data=dict(input=ref['sourceTgm'],sourceSha256=ref['sourceSha256'],referenceCore=ref['provenance']['nativeLibrarySha256'],
              condition=ref['conditions'][0],referenceMatrices={k:v.tolist() for k,v in original.items()},results=results)
    save(HERE/'finite-endpoints.json',data)
    print([(r['method'],r['diagonalStiffnessErrorsPercent'],[(c['candidateSteps'],c['maximumRingCenterDeltaM'],c['maximumRingRotationDeltaRad'],c['computedHexFractionDuringIntegration']) for c in r['cases']]) for r in results])
if __name__=='__main__':run()
