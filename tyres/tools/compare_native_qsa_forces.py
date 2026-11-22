"""Force assembly check on an idle native initial-state snapshot.

Native masses/link coefficients are inputs; bulk records are reconstructed from
source materials. This is not independently generated full-model validation.
"""
import argparse
import hashlib
import json
import math
from pathlib import Path
import sys
sys.path.insert(0,str(Path(__file__).resolve().parents[2]))
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'reconstruction'))
from tgm_input import load_tgm
from qsa_material import MaterialTable
from tyres.reconstruction.qsa_initialization import bulk_cells
from tyres.reconstruction.qsa_bulk import initialize_hex
from tyres.reconstruction.qsa_force_assembly import PreparedBulkCell,group_bulk_cells,assemble_forces


def compare(snapshot,tgm,*,source_initialization=False):
    data=snapshot.read_bytes();native=json.loads(data);model=load_tgm(tgm).require_valid()
    if model.sha256!=native['tgm_sha256']:raise ValueError('Source hash mismatch')
    if set(native['ui_flags'])!={'0x8','0x23a4','0x16a0'} or any(native['ui_flags'].values()):
        raise ValueError('All three native idle flags must be verified')
    s=native['settings_f64'];flags=native['settings_u8']
    if s['0x60']!=298.15 or not flags['0x40']:raise ValueError('Only reference-temperature fixed-pressure state admitted')
    p=[node['position'] for node in native['states']];v=[node['velocity'] for node in native['states']]
    masses=[node['mass'] for node in native['states']]
    normal=tuple(s[hex(o)] for o in (0x70,0x78,0x80));plane_offset=s['0x88']
    if any(plane_offset-((point[1]*normal[1]+point[0]*normal[0])+point[2]*normal[2])>0 for point in p):
        raise ValueError('Contact branch would require uncaptured plane stiffness')
    if any(x!=0 for row in v for x in row):raise ValueError('Only stationary initial state admitted')
    count=native['nodes'];layers=native['layers'];sections=native['sections']
    materials=[]
    for node in model.nodes:
        table=MaterialTable([f.values for f in node.fields if f.key=='BulkMaterial'])
        if table.axis is None or (len(table.rows)>1 and not table.rows[0][0]<=298.15<=table.rows[-1][0]):
            raise ValueError('Explicit interpolable bulk material required')
        materials.append(table.sample(298.15).values)
    prepared=[]
    for ids in bulk_cells(profile_count=count,section_count=sections,layer_count=layers):
        index=ids[0]%count;a,b=materials[index:index+2];positions=tuple(tuple(p[i]) for i in ids)
        records=initialize_hex(positions,(a[1]+b[1])*.5,(a[2]+b[2])*.5,1.0)
        prepared.append(PreparedBulkCell(ids,positions,1.0,records))
    groups=group_bulk_cells(prepared,profile_count=count,layers=layers,sections=sections)
    links=[]
    for profile in native['profile']:
        links.append([dict(rest_length=slot['rest'],tension_stiffness=slot['kt'],compression_stiffness=slot['kc'],
                           damping=slot['damping'],bypass_transition=bool(slot['equal_flag']),
                           tension_fraction=s['0x130'],compression_fraction=s['0x138'],blend=s['0x140'])
                      for slot in profile['link_slots'][:4]])
    if source_initialization:
        from qsa_source_init import initialize_source
        initialized=initialize_source(model,temperature=s['0x60'])
        masses=initialized['masses']
        for profile in range(count):
            for direction in range(4):
                link=initialized['links'].get((profile,direction))
                if link is None:
                    continue  # Absent bead neighbor is never evaluated.
                links[profile][direction].update(
                    rest_length=link.rest_length_a,
                    tension_stiffness=link.tension_stiffness,
                    compression_stiffness=link.compression_stiffness,
                    damping=link.damping,bypass_transition=link.bypass_transition)
    result=assemble_forces(p,v,masses,[row['inner'] for row in native['profile']],
        [row['outer'][:2] for row in native['profile']],layers=layers,sections=sections,
        bulk_groups=groups,link_coefficients=links,anchor_stiffness=[row['c0_c8'][1] for row in native['profile']],
        plane_stiffness=[0.]*count,plane_normal=normal,plane_offset=plane_offset,
        inner_pressure=s['0x48'],outer_pressure=s['0x38'],target_x=s['0x98'],target_z=s['0xa0'],
        patch_force=(s['0xb8'],s['0xc0']),width_parameter=s['0xb0'],angular_speed=s['0x68'],rotational_blend=s['0x268'],
        selected_force=tuple(s[hex(o)] for o in (0xc8,0xd0,0xd8)),selected_torque=tuple(s[hex(o)] for o in (0xe0,0xe8,0xf0)),
        reference_geometry=bool(flags['0xf8']),refresh_rotations=False,capture_stages=False)
    differences=[]
    for i,(actual,node) in enumerate(zip(result.forces,native['states'])):
        error=tuple(x-y for x,y in zip(actual,node['force']))
        differences.append((math.sqrt(sum(x*x for x in error)),i,actual,node['force']))
    peak=max(math.sqrt(sum(x*x for x in node['force'])) for node in native['states'])
    return {'source_sha256':model.sha256,'snapshot_sha256':hashlib.sha256(data).hexdigest(),
            'source_mass_link_initialization':source_initialization,
            'implementation_sha256':{path.name:hashlib.sha256(path.read_bytes()).hexdigest()
                for path in sorted((Path(__file__).resolve().parents[1]/'reconstruction').glob('qsa_*.py'))},
            'state_nodes':len(p),'max_error_norm_n':max(row[0] for row in differences),
            'rms_error_norm_n':math.sqrt(sum(row[0]**2 for row in differences)/len(p)),
            'native_peak_force_norm_n':peak,'max_error_over_native_peak':max(row[0] for row in differences)/peak if peak else None,
            'worst_nodes':[{'index':i,'error_norm_n':error,'actual':actual,'native':reference}
                           for error,i,actual,reference in sorted(differences,reverse=True)[:10]],
            'limitations':[('Masses and link coefficients reconstructed from TGM; native positions, anchor stiffness and controls supplied'
                            if source_initialization else 'Native masses, link coefficients, positions and control inputs supplied'),
                           'Bulk parameters independently reconstructed at reference temperature',
                           'Plane stiffness irrelevant: every state has nonpositive penetration',
                           'Initial stationary state only; no deformed equilibrium or transient comparison']}


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('snapshot',type=Path);p.add_argument('tgm',type=Path);p.add_argument('--out',type=Path,required=True)
    p.add_argument('--source-initialization',action='store_true')
    args=p.parse_args()
    if args.out.resolve() in (args.snapshot.resolve(),args.tgm.resolve()):p.error('Output must differ from inputs')
    result=compare(args.snapshot,args.tgm,source_initialization=args.source_initialization);args.out.parent.mkdir(parents=True,exist_ok=True)
    args.out.write_text(json.dumps(result,indent=2,allow_nan=False)+'\n')
    print(json.dumps({k:v for k,v in result.items() if k!='worst_nodes'},indent=2))


if __name__=='__main__':main()
