"""Build the binary-evidenced initial 52-float lookup table from a consistent TGM."""
import argparse,json,math,re,sys
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[2]))
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'reconstruction'))
from runtime_table import find_tread_crossings,samples_from_geometry,build_runtime_table
from tgm_container_schema import inspect
from tgm_input import load_tgm,strict_numbers


def main():
 parser=argparse.ArgumentParser(description=__doc__)
 parser.add_argument('tgm',type=Path);parser.add_argument('--out',required=True,type=Path)
 args=parser.parse_args()
 if args.out.resolve()==args.tgm.resolve():raise ValueError('Output must not overwrite source TGM')
 model=load_tgm(args.tgm).require_valid()
 schema=inspect(args.tgm)
 if not schema['lookup']['length_matches']:raise ValueError('Inconsistent source lookup length')
 if schema['lookup']['format']=='LookupV2' and schema['lookup']['checksum_stored']!=schema['lookup']['checksum_computed']:raise ValueError('Lookup checksum mismatch')
 geometry=[tuple(node.geometry[:2]) for node in model.nodes]
 if len(geometry)!=schema['lookup']['nodes']:raise ValueError('Node geometry count mismatch')
 def scalar(name):
  matches=[a for section in model.sections if section.name=='QuasiStaticAnalysis' for a in section.assignments if a.key==name]
  if len(matches)!=1:raise ValueError('Required explicit scalar input missing or duplicated: '+name)
  return strict_numbers(matches[0].raw_value)[0]
 angle=(scalar('RealtimeCamberLimit')*math.pi)/180
 def tuple_field(section_name,name,width,optional=False):
  matches=[a for section in model.sections if section.name==section_name for a in section.assignments if a.key==name]
  if not matches and optional:return None
  if len(matches)!=1:raise ValueError('Required tuple missing or duplicated: '+name)
  return strict_numbers(matches[0].raw_value,width)
 size=tuple_field('Realtime','SizeMultiplier',2)
 inertia_mult=tuple_field('Realtime','MassInertiaMultiplier',4)
 override=tuple_field('Realtime','TemporaryRingMassInertia',4,optional=True)
 options={'coordinate_scales':size,'inertia_multipliers':inertia_mult[1:]}
 override_enabled=override is not None and all(v>0 for v in override[1:])
 if override_enabled:
  options.update(inertia_override=override[1:],source_inertia=tuple_field('QuasiStaticAnalysis','RingInertiaStandard',3),source_header012=tuple_field('QuasiStaticAnalysis','TotalInertiaStandard',3))
 samples=samples_from_geometry(geometry,angle)
 table=build_runtime_table(schema['lookup']['records'],samples,**options)
 report={'source':str(args.tgm.resolve()),'source_sha256':model.sha256,'evidence':schema['evidence'],'scope':'initial lookup conversion with explicit TGM SizeMultiplier and inertia settings; no full runtime state','settings':{'SizeMultiplier':size,'MassInertiaMultiplier':inertia_mult,'TemporaryRingMassInertia':override,'inertia_override_enabled':override_enabled,'missing_override_policy':'absent means no explicit override; constructor default remains to be independently checked'}, 'axis_order':schema['lookup']['axis_order'],'crossings':find_tread_crossings(geometry,angle),'samples':[{'index':s.index,'fraction':s.fraction} for s in samples],'table':table,'measurements':{'rows':len(table),'columns':52,'maximum_normal_length_error':max(abs(math.sqrt(row[k+2]**2+row[k+3]**2)-1) for row in table for k in range(24,52,4)),'dynamic_original_comparison':False}}
 report.update(schema_version=1,axes=model.axes,axis_units={'GaugePressure':'Pa','CarcassTemperature':'K','RotationSquared':'rad^2/s^2'},status='partial_reconstruction',query=None)
 args.out.parent.mkdir(parents=True,exist_ok=True);args.out.write_text(json.dumps(report,indent=2,allow_nan=False))
if __name__=='__main__':main()
