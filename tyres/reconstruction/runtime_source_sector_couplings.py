"""9ae430 circumferential/cross-width thermal coupling from source descriptors."""

import math

def source_sector_couplings(source_thermal):
    rows=source_thermal['materials']
    if len(rows)!=9:raise ValueError('Nine source material groups required')
    for row in rows:
        if len(row['capacities'])!=5 or not all(math.isfinite(v) and v>0 for v in row['capacities']):
            raise ValueError('Five finite positive prepared capacities required')
        if not all(math.isfinite(v) for v in row['prepared_inputs'].values()):raise ValueError('Finite prepared geometry/material fields required')
    output=[]
    for index,row in enumerate(rows):
        p=lambda n:row['prepared_inputs'][hex(n*8)]
        a=p(1)*.5+p(0)*.5;b=p(5)*.5+p(6)*.5
        c=p(2)*.25+p(1)*.75;d=p(7)*.25+p(6)*.75
        e=p(2)*.75+p(1)*.25;f=p(7)*.75+p(6)*.25
        g=p(2)*.5+p(3)*.5;h=p(7)*.5+p(8)*.5
        i=p(4)*.5+p(3)*.5;j=p(9)*.5+p(8)*.5
        cap=row['capacities'];half=p(13)*.5;k=p(30)
        terms=[((k*c)*half)/(cap[1]*d),((p(27)*a)*p(11))/(cap[0]*b),
               ((k*e)*half)/(cap[2]*f),((k*g)*p(15))/(cap[3]*h),((k*i)*p(17))/(cap[4]*j)]
        total=terms[0]
        for v in terms[1:]:total=total+v
        fields={'0x160':min(23.4375,total)};neighbors=[]
        for direction in (0,1):
            ni=max(0,index-1) if direction==0 else min(8,index+1)
            n=lambda number:rows[ni]['prepared_inputs'][hex(number*8)]
            scale=.5 if ni==index else 1.
            mid=(n(13)*.5+half)*.5;below=(n(15)+p(15))*.5
            numerator=(k*scale)*((n(2)*.25+n(1)*.75)+c)
            t1=((numerator*.5)*mid)/(((n(7)*.25+n(6)*.75)+d)*.5)
            numerator=(p(25)*scale)*((n(0)*.5+n(1)*.5)+a)
            t0=(((numerator*.5)*(n(11)+p(11)))*.5)/(((n(5)*.5+n(6)*.5)+b)*.5)
            numerator=(k*scale)*((n(2)*.75+n(1)*.25)+e)
            t2=((numerator*.5)*mid)/(((n(7)*.75+n(6)*.25)+f)*.5)
            numerator=(k*scale)*((n(2)*.5+n(3)*.5)+g)
            t3=((numerator*.5)*below)/(((n(7)*.5+n(8)*.5)+h)*.5)
            numerator=(k*scale)*((n(4)*.5+n(3)*.5)+i)
            t4=(((numerator*.5)*(n(17)+p(17)))*.5)/(((n(9)*.5+n(8)*.5)+j)*.5)
            terms2=((1./cap[1])*t1,t0*(1./cap[0]),(1./cap[2])*t2,t3*(1./cap[3]),t4*(1./cap[4]))
            summed=terms2[0]
            for v in terms2[1:]:summed=summed+v
            fields['0x168' if direction==0 else '0x170']=min(23.4375,summed)
            neighbors.append(dict(neighbor=ni,boundary_scale=scale,terms=terms2,uncapped=summed))
        if not all(math.isfinite(v) for v in fields.values()):raise ValueError('Nonfinite sector coupling result')
        output.append(dict(index=index,fields=fields,circumferential_terms=terms,neighbors=neighbors))
    return output


def overlay_source_sector_couplings(materials,source_thermal):
    """Copy prepared materials and replace only proven160/168/170 constants.

    Input material dictionaries use unprefixed native hex offsets. Dynamic
    state is not accepted or touched by this helper.
    """
    if len(materials)!=9:raise ValueError('Nine captured material groups required')
    derived=source_sector_couplings(source_thermal);result=[]
    for material,row in zip(materials,derived):
        copy=dict(material)
        for offset,value in row['fields'].items():
            key=offset.removeprefix('0x')
            if key not in copy:raise ValueError('Missing prepared sector coefficient '+key)
            copy[key]=value
        result.append(copy)
    return result,dict(source_sha256=source_thermal['source_sha256'],replaced_offsets=('0x160','0x168','0x170'),
        material_groups=9,replaced_values=27,dynamic_inputs='Captured temperatures, wear state, timers, gas state, schedule and step controls unchanged')
