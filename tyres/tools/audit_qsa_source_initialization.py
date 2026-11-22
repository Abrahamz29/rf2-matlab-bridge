"""Independent source initialization admission/finite/reference audit."""
import argparse
from dataclasses import asdict
import json
import math
from pathlib import Path
import sys
ROOT=Path(__file__).resolve().parents[2]
sys.path[:0]=[str(ROOT),str(ROOT/'tyres/reconstruction')]
from tgm_input import load_tgm,strict_numbers
from qsa_source_init import initialize_source
from qsa_observers import ring_center,ring_inertia,total_center,total_inertia


def audit(path):
    model=load_tgm(path).require_valid()
    result=initialize_source(model,temperature=298.15)
    fields=[f for node in model.nodes for f in node.fields]
    material_axes={key:sorted(set(f.values[0] for f in fields if f.key==key)) for key in ('BulkMaterial','PlyMaterial','TreadMaterial')}
    material_counts={key:sum(f.key==key for f in fields) for key in material_axes}
    flags=sorted(set(f.values[2] for f in fields if f.key=='PlyParams'))
    factors=[]
    for node in model.nodes:
        ring=[f.values for f in node.fields if f.key=='RingAndRim']
        if len(ring)!=1:raise ValueError('Exactly one explicit RingAndRim per node required for this audit')
        factors.append(ring[0][0])
    options=dict(section_count=result['sections'],layer_count=result['layers'])
    observed={'TotalMass':(total_center(result['positions'],result['masses']).total_weight,),
              'RingMass':(ring_center(result['positions'],result['masses'],factors,**options).total_weight,),
              'TotalInertiaStandard':total_inertia(result['positions'],result['masses']),
              'RingInertiaStandard':ring_inertia(result['positions'],result['masses'],factors,**options)}
    comparisons={}
    for section in model.sections:
        for item in section.assignments:
            if item.key in observed:
                stored=strict_numbers(item.raw_value,3 if 'Inertia' in item.key else None)
                comparisons[item.key]={'computed':observed[item.key],'stored':stored,'source_line':item.line,
                                       'difference':tuple(a-b for a,b in zip(observed[item.key],stored))}
    link_values=[v for link in result['links'].values() for v in asdict(link).values() if not isinstance(v,bool)]
    return {'source':str(Path(path).relative_to(ROOT) if Path(path).is_absolute() else path),'sha256':model.sha256,
            'nodes':len(model.nodes),'sections':result['sections'],'layers':result['layers'],'states':len(result['masses']),
            'material_temperature_axes':material_axes,'material_row_counts':material_counts,'ply_flags':flags,
            'mirror_directives':[a.key for s in model.sections for a in s.assignments if 'Mirror' in a.key],
            'inner_geometry_overrides':sum(f.key=='InnerGeometryOverride' for f in fields),
            'finite_masses':all(math.isfinite(v) for v in result['masses']),
            'positive_masses':all(v>0 for v in result['masses']),'mass_range':(min(result['masses']),max(result['masses'])),
            'finite_links':all(math.isfinite(v) for v in link_values),'nonnegative_links':all(v>=0 for v in link_values),
            'finalized_direction_count':len(result['links']),'stored_reference_comparisons':comparisons,
            'status':'offline source audit against stored historical TGM scalars; no native capture or solver run for this tyre',
            'limitations':['Initialization at298.15K only; material extrapolation not exercised.',
                           'Stored historical scalars do not establish current executable agreement.',
                           'No equilibrium, thermal trajectory, full force curve or transient validation.']}


if __name__=='__main__':
    parser=argparse.ArgumentParser();parser.add_argument('sources',nargs='+');parser.add_argument('--out',required=True)
    args=parser.parse_args();report=[audit(path) for path in args.sources]
    Path(args.out).write_text(json.dumps(report,indent=2)+'\n',encoding='utf-8')
    print(json.dumps([{k:r[k] for k in ('source','finite_masses','positive_masses','finite_links','stored_reference_comparisons')} for r in report],indent=2))
