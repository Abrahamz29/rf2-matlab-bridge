"""Strict TGM -> native profiles, mesh topology and nine material regions.

This prepares evidenced inputs only; it does not supply guessed masses or solve
an equilibrium. Material extrapolation is rejected rather than assumed.
"""
import argparse
from dataclasses import asdict
import json
import math
from pathlib import Path
import sys
sys.path.insert(0,str(Path(__file__).resolve().parents[2]))
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'reconstruction'))
from tgm_input import load_tgm,strict_numbers
from qsa_geometry import geometry_from_tgm
from qsa_initialization import build_mesh,surface_quads,bulk_cells
from qsa_material import MaterialTable
from thermal_material_regions import MaterialNode,integrate_material_regions


def prepare(path):
    model=load_tgm(path).require_valid()
    def qsa_scalar(key):
        fields=[a for s in model.sections if s.name=='QuasiStaticAnalysis' for a in s.assignments if a.key==key]
        if len(fields)!=1:raise ValueError('Explicit unique QSA input required: '+key)
        values=strict_numbers(fields[0].raw_value)
        if len(values)!=1:raise ValueError('Expected scalar QSA input: '+key)
        return values[0]
    layers,sections=qsa_scalar('NumLayers'),qsa_scalar('NumSections')
    if not layers.is_integer() or not sections.is_integer():raise ValueError('Integer mesh dimensions required')
    geometry=geometry_from_tgm(model)
    outer=[node.outer for node in geometry];inner=[node.inner for node in geometry]
    mesh=build_mesh(inner,outer,section_count=int(sections),layer_count=int(layers))
    cells=bulk_cells(profile_count=len(geometry),section_count=int(sections),layer_count=int(layers))
    materials=[]
    for node in model.nodes:
        def field(key,width):
            matches=[strict_numbers(a.raw_value,None if width==1 else width)
                     for a in model.sections[node.section_ordinal].assignments if a.key==key]
            if len(matches)!=1 or len(matches[0])!=width:raise ValueError('Explicit unique node input required: '+key)
            return matches[0]
        def material(key):
            rows=[f.values for f in node.fields if f.key==key]
            table=MaterialTable(rows)
            if len(rows)>1 and not rows[0][0]<=298.15<=rows[-1][0]:
                raise ValueError('Reference material temperature outside grid: '+key)
            return table
        materials.append(MaterialNode(node.geometry[2],field('TreadDepth',1)[0],
                                      material('BulkMaterial'),material('TreadMaterial'),
                                      field('AnisoCarcassConductivityMult',3)))
    regions=integrate_material_regions(outer,inner,materials,camber_limit_radians=qsa_scalar('RealtimeCamberLimit')*math.pi/180)
    return {'source':model.source,'source_sha256':model.sha256,'status':'partial_reconstruction',
            'dimensions':{'profile_nodes':len(geometry),'sections':int(sections),'layers':int(layers),
                          'state_nodes':len(mesh),'surface_quads_all_layers':len(surface_quads(mesh)),
                          'bulk_cells':len(cells),'bulk_tetrahedra':len(cells)*10},
            'profiles':[asdict(node) for node in geometry],
            'mesh':[asdict(node) for node in mesh],
            'bulk_cell_nodes':cells,
            'material_regions':[asdict(region) for region in regions],
            'material_temperature_k':298.15,
            'limitations':['No material-derived mesh masses or link coefficients yet',
                           'No equilibrium, constraints or lookup generation',
                           'No original-runtime descriptor comparison',
                           'Transcendental functions use Python libm']}


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('tgm',type=Path);parser.add_argument('--out',type=Path,required=True)
    args=parser.parse_args()
    if args.out.resolve()==args.tgm.resolve():parser.error('Output must not overwrite source')
    result=prepare(args.tgm)
    args.out.parent.mkdir(parents=True,exist_ok=True)
    args.out.write_text(json.dumps(result,indent=2,allow_nan=False)+'\n',encoding='utf-8')
    print(json.dumps(result['dimensions']))


if __name__=='__main__':main()
