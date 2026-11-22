"""Compare an exact decoded R1 QSA point with the recorded stationary run.

No fitting: this reports raw field values and a single geometric hypothesis.
"""
from pathlib import Path
import csv
import hashlib
import json
import math
import re

from tgm_container_schema import inspect
from tgm_lookup_extract import parse_sections, parse_qsa_axes, split_assignment

ROOT = Path(__file__).resolve().parents[2]


def main():
    source = ROOT / 'tyres/cache/tgm/BFGoodrich_g-ForceR1_205-50-R15x7__df045992c91e.tgm'
    csv_path = ROOT / 'tyres/output/reconstruction/r1_baseline_20261122/CustomRealtimeTable.csv'
    text = source.read_text()
    axes = parse_qsa_axes(parse_sections(text)['QuasiStaticAnalysis'])
    query = (210000, 348.15, 0)
    indices = [axes[key].index(value) for key, value in zip(axes, query)]
    ip, it, ir = indices
    index = (ip * len(axes['CarcassTemperature']) + it) * len(axes['RotationSquared']) + ir
    decoded = inspect(source)
    record = decoded['lookup']['records'][index]
    nodes = record['node_f64x4']
    geometry = [list(map(float, value.split(','))) for value in re.findall(r'^Geometry=\(([^)]+)\)', text, re.M)]
    rows = list(csv.DictReader(csv_path.open()))
    measured = float(rows[0]['Dynamic Unloaded Radius (m)'])
    radial_candidate = max(abs(node[1]) for node in nodes)
    qsa = dict(split_assignment(line) for line in parse_sections(text)['QuasiStaticAnalysis'] if '=' in line)
    scalars = {key: float(qsa[key]) for key in ('TotalMass', 'RingMass', 'RimVolume')}
    inertias = {key: list(map(float, qsa[key].strip('()').split(','))) for key in ('TotalInertiaStandard', 'RingInertiaStandard')}
    report = {
        'schema_version': 1,
        'source_sha256': hashlib.sha256(source.read_bytes()).hexdigest(),
        'csv_sha256': hashlib.sha256(csv_path.read_bytes()).hexdigest(),
        'binary_layout_evidence': decoded['evidence'],
        'axis_order': decoded['lookup']['axis_order'],
        'query': dict(zip(axes, query)), 'axis_indices': indices, 'record_index': index,
        'header24_f64': record['header_f64'],
        'node_columns_minmax': [{'min': min(n[c] for n in nodes), 'max': max(n[c] for n in nodes)} for c in range(4)],
        'central_node_index': len(nodes)//2, 'central_node': nodes[len(nodes)//2],
        'central_source_geometry': geometry[len(geometry)//2],
        'direction_norm_range': [min(math.hypot(n[2], n[3]) for n in nodes), max(math.hypot(n[2], n[3]) for n in nodes)],
        'radius_comparison': {'hypothesis': 'max absolute decoded node column 1 is unloaded radius',
                              'candidate_m': radial_candidate, 'csv_m': measured,
                              'difference_m': radial_candidate-measured,
                              'coordinate_hypot_max_m': max(math.hypot(n[0], n[1]) for n in nodes),
                              'status': 'single-point corroboration; no general formula proof'},
        'tgm_qsa_scalars': scalars, 'tgm_standard_inertias': inertias,
        'header_inertia_hypotheses': {'total_indices': [0,1,2], 'ring_indices': [5,6,7],
                                    'status': 'numerical plausibility only; standard condition differs'},
        'header_volume_coefficients_indices': [8,9,10,11],
        'ideal_gas_moles_at_x0': record['header_f64'][8]*(210000+101325)/(348.15*8.31447215),
        'limitations': ['Dedicated binary evidence and Mod Mode observation are different artifacts',
                        'Loaded radius channel does not establish loaded contact geometry',
                        'Header stiffness field physical names remain unresolved',
                        'No parameter fit and no independent full solver']}
    out = ROOT / 'references/rf2-reconstruction/r1_lookup_vs_baseline.json'
    out.write_text(json.dumps(report, indent=2, allow_nan=False)+'\n', encoding='utf-8')
    print(json.dumps(report['radius_comparison'], indent=2))


if __name__ == '__main__':
    main()
