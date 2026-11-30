"""Source thermal descriptors and bounded9ae430 depth-coupling construction.

No constructor defaults: required node/realtime thermal keys must be explicit.
"""
import math
from .qsa_geometry import geometry_from_tgm
from .qsa_material import native_material_table
from .thermal_material_regions import MaterialNode,integrate_material_regions
from .tgm_input import strict_numbers

FLT_MIN=1.1754943508222875e-38


def reader_damping_heat_energy(initial, *, legacy_include=None, explicit_heat=None):
    """Bounded ``9a6550`` reader order for the damping-heat triple.

    ``initial`` is the three already-constructed runtime values; their
    constructor defaults are not inferred. ``None`` for either keyword means
    the corresponding TGM key was absent. A supplied explicit triple models
    a complete successful ``DampingHeatEnergy`` parse, not partial parsing.
    """
    initial=tuple(float(value) for value in initial)
    if len(initial)!=3 or not all(math.isfinite(value) for value in initial):
        raise ValueError('Explicit finite initial damping-heat triple required')
    if legacy_include is not None:
        legacy_include=float(legacy_include)
        if not math.isfinite(legacy_include):
            raise ValueError('Finite legacy include value required')
    result=initial
    if legacy_include is not None and legacy_include!=0.0 and all(value==0.0 for value in result):
        result=(1.0,1.0,0.0)
    if explicit_heat is not None:
        explicit_heat=tuple(float(value) for value in explicit_heat)
        if len(explicit_heat)!=3 or not all(math.isfinite(value) for value in explicit_heat):
            raise ValueError('Complete finite DampingHeatEnergy triple required')
        result=explicit_heat
    return result


def depth_coefficients(fields,heat_energy):
    """Prepared geometry/material fields0..f0 -> inverse capacities/depth links."""
    p=lambda i:fields[hex(i*8)]
    a=p(1)*.5+p(0)*.5;b=p(5)*.5+p(6)*.5
    c=p(2)*.25+p(1)*.75;d=p(7)*.25+p(6)*.75
    e=p(2)*.75+p(1)*.25;f=p(7)*.75+p(6)*.25
    g=p(2)*.5+p(3)*.5;h=p(7)*.5+p(8)*.5
    i=p(4)*.5+p(3)*.5;j=p(9)*.5+p(8)*.5
    half=p(13)*.5
    capacity0=(((p(23)*p(24))*p(11))*a)*b+FLT_MIN
    capacity1=(((p(28)*p(29))*half)*c)*d+FLT_MIN
    capacity2=(((p(28)*p(29))*half)*e)*f+FLT_MIN
    capacity3=(((p(28)*p(29))*p(15))*g)*h+FLT_MIN
    capacity4=(((p(28)*p(29))*p(17))*i)*j+FLT_MIN
    inv0=1./capacity0;inv1=1./capacity1;inv2=1./capacity2;inv3=1./capacity3;inv4=1./capacity4
    k0=((p(26)*a)*b)/(p(11)+FLT_MIN)
    k2=((p(30)*g)*h)/(p(15)+FLT_MIN)
    k3=((p(30)*i)*j)/(p(17)+FLT_MIN)
    middle=(((p(30)*(p(1)+p(2)))*.5)*(p(6)+p(7)))*.5
    middle=(p(13)*p(13))*(middle/(p(13)+FLT_MIN))
    out={'0xf8':inv0,'0x100':inv4,'0x108':heat_energy[0]*inv0,'0x110':heat_energy[1]*inv0,'0x118':heat_energy[2]*inv3,
         '0x178':min(23.4375,k0*inv0),'0x180':(p(13)*k0)*inv1,'0x188':middle*inv1,'0x190':inv2*middle,
         '0x198':(p(13)*k2)*inv2,'0x1a0':min(23.4375,k2*inv3),'0x1a8':min(23.4375,k3*inv3),'0x1b0':min(23.4375,k3*inv4)}
    if not all(math.isfinite(v) for v in out.values()):raise ValueError('Nonfinite thermal construction')
    return dict(fields=out,capacities=(capacity0,capacity1,capacity2,capacity3,capacity4),conductances=(k0,middle,k2,k3))


def source_thermal_materials(model):
    model.require_valid()
    for section in model.sections:
        if ('mirror' in section.name.lower() or 'inlay' in section.name.lower() or
                any('mirror' in a.key.lower() or 'inlay' in a.key.lower()
                    for a in section.assignments)):
            raise ValueError('Mirror/inlay expansion not admitted')
    geometry=geometry_from_tgm(model)
    def explicit(key,width):
        found=[a for s in model.sections for a in s.assignments if a.key==key]
        if len(found)!=1:raise ValueError('Exactly one explicit '+key+' required')
        raw=found[0].raw_value
        return strict_numbers('('+raw+')' if width==1 and not raw.strip().startswith('(') else raw,width)
    surface=explicit('ThermalDepthAtSurface',1)[0];below=explicit('ThermalDepthBelowSurface',1)[0]
    heat=explicit('DampingHeatEnergy',3);size=explicit('SizeMultiplier',2)
    internal=explicit('InternalGasHeatTransfer',3);external=explicit('ExternalGasHeatTransfer',3)
    ground=explicit('GroundConductance',3);wet=explicit('WetConductance',4)
    materials=[]
    for node in model.nodes:
        def rows(key):return [f.values for f in node.fields if f.key==key]
        def one(key,width):
            values=[strict_numbers(a.raw_value,None if width==1 else width) for a in model.sections[node.section_ordinal].assignments if a.key==key]
            if len(values)!=1 or len(values[0])!=width:raise ValueError('Explicit node '+key+' required')
            return values[0]
        materials.append(MaterialNode(node.geometry[2],one('TreadDepth',1)[0],native_material_table(rows('BulkMaterial')),
            native_material_table(rows('TreadMaterial')),one('AnisoCarcassConductivityMult',3)))
    regions=integrate_material_regions([g.outer for g in geometry],[g.inner for g in geometry],materials,
        camber_limit_radians=explicit('RealtimeCamberLimit',1)[0]*0.017453292519943295)
    output=[]
    for region in regions:
        D=region.scalar_fields;total=D[0x10]+D[0x60];inverse=1./total
        fractions=(0.,D[0x10]*inverse,1.-(below+surface)*inverse,1.-surface*inverse,1.)
        w=region.width_e8;delta=region.width0-w
        widths=[delta*f+w for f in fractions];widths[4]=delta+w
        n=region.center.index;fraction=region.center.fraction
        ri=((geometry[n+1].inner[1]-geometry[n].inner[1])*fraction+geometry[n].inner[1])*size[1]
        ro=((geometry[n+1].outer[1]-geometry[n].outer[1])*fraction+geometry[n].outer[1])*size[1]
        arc=abs((ri*6.283185307179586)*0.013888888888888888)
        arc_delta=abs((ro*6.283185307179586)*0.013888888888888888)-arc
        arcs=[f*arc_delta+arc for f in fractions];arcs[4]=arc_delta+arc
        depth=(D[0x60]-surface)-below
        fields={hex(i*8):v for i,v in enumerate(widths+arcs)}
        fields.update({'0x58':D[0x10],'0x68':depth,'0x78':below,'0x88':surface,
            '0xb8':D[0x18],'0xc0':D[0x38],'0xc8':D[0x48],'0xd0':D[0x50],'0xd8':D[0x58],
            '0xe0':D[0x68],'0xe8':D[0x88],'0xf0':D[0x90]})
        fields.update({'0x50':1./(arcs[4]*widths[4]),'0x60':1./D[0x10],'0x70':1./depth,'0x80':1./below,'0x90':1./surface})
        prepared=depth_coefficients(fields,heat)
        prepared['fields'].update({k:fields[k] for k in ('0x50','0x68','0x70','0x80','0x88','0x90')})
        prepared['fields'].update({hex(0x120+8*i):v for i,v in enumerate(internal+external)})
        prepared['fields']['0x150']=(arcs[4]*widths[4])*prepared['fields']['0x100']
        prepared['fields']['0x158']=ground[1]/(arcs[4]*widths[4])
        output.append(dict(index=region.index+1,node_index=n,fraction=fraction,descriptor=D,prepared_inputs=fields,**prepared))
    report=dict(source_sha256=model.sha256,materials=output,source_heat_energy=heat,
        runtime_fields={'0x7e0':ground[0],'0x7e8':wet[0],'0x7f0':wet[1]},
        limitations=['Explicit source thermal keys only; no constructor fallback','Python source descriptor integration requires native parity validation','Sector mass/radiation and constructor/legacy defaults remain outside this module'])
    from .runtime_source_sector_couplings import source_sector_couplings
    couplings=source_sector_couplings(report)
    for row,extra in zip(output,couplings):
        row['fields'].update(extra['fields']);row['sector_coupling_trace']=extra
    return report
