"""Compose native sector schedule/thermal updates before bristle replay."""
import math
from dataclasses import asdict
from .runtime_heat_wear import DepthState
from .runtime_sector_thermal import update_sector_thermal
from .runtime_thermal_schedule import thermal_sector_schedule
from .runtime_gas_pressure import PreparedGasCp


def prepare_sector_contact_states(runtime_contacts,dt,*,source_thermal=None):
    """Return updated contact thermal/history inputs plus every sector stage.

    Uses OLD incoming omega, as retained in9ac770 XMM9 across inertia update.
    Geometry, anchors, microhistory and wear-grip are not changed by this stage.
    """
    thermal=runtime_contacts['thermal_inputs'];captured=runtime_contacts['sector_thermal_inputs']
    schedule=thermal_sector_schedule(thermal['sector_phase'],dt,[s['cells'] for s in captured['sectors']])
    grid={(row['angular_cell'],row['material_index']):dict(row) for row in captured['states']}
    if len(captured['states'])!=648 or set(grid)!={(c,m) for c in range(72) for m in range(9)}:
        raise ValueError('Complete unique72x9 thermal grid required')
    cp=PreparedGasCp(tuple(map(tuple,captured['gas_cp_axis'])),tuple(captured['gas_cp_values']),tuple(captured['gas_cp_boundary_policy']))
    runtime={k.removeprefix('0x'):v for k,v in captured['runtime_fields'].items()}
    materials=[{k.removeprefix('0x'):v for k,v in row.items()} for row in captured['materials']]
    source_coverage=None
    if source_thermal is not None:
        from .runtime_source_sector_couplings import overlay_source_sector_couplings
        materials,source_coverage=overlay_source_sector_couplings(materials,source_thermal)
    omega=runtime_contacts['spring_inputs']['angular_velocity']
    angular_speed=math.sqrt((omega[0]*omega[0]+omega[1]*omega[1])+omega[2]*omega[2])
    gas=runtime['12c0'];gas_reference=gas;stages=[]
    cp_value=cp.evaluate(gas_reference);denominator=cp_value*runtime['12b8']
    if denominator==0:raise ValueError('Zero gas heat-capacity denominator')
    factor=runtime['1268']/denominator
    for sector in schedule['selected_sectors']:
        descriptor=captured['sectors'][sector];cells=descriptor['cells']
        selected=[[grid[(c,m)] for m in range(9)] for c in cells]
        states=tuple(tuple(DepthState(tuple(s['temperatures']),s['thickness_30'],s['reciprocal_38'],tuple(s['coefficients_40_58'])) for s in row) for row in selected)
        result=update_sector_thermal(states,materials,remaining_times_28=[[row[m]['remaining_time_28'] for m in range(1,8)] for row in selected],
            histories_f0=[[row[m]['degradation_coordinate_f0'] for m in range(1,8)] for row in selected],
            thermal_enabled=thermal['thermal_enabled'],wear_enabled=thermal['wear_enabled'],sector_heat_58=descriptor['fields'][8],
            gas_temperature=gas_reference,gas_accumulator=gas,gas_factor=factor,angular_speed=angular_speed,radius_718=runtime['718'],emissivity_1250=runtime['1250'],
            history_origin_b58=runtime['b58'],history_rate_b60=runtime['b60'])
        stages.append(dict(sector=sector,cells=cells,gas_before=gas,gas_reference=gas_reference,cp=cp_value,gas_factor=factor,result=result))
        gas=result.gas_temperature_12c0
        for i,c in enumerate(cells):
            for m in range(9):
                grid[(c,m)].update(asdict(result.states[i][m]))
                if 1<=m<=7:
                    grid[(c,m)]['remaining_time_28']=result.remaining_times_28[i][m-1]
                    grid[(c,m)]['degradation_coordinate_f0']=result.histories_f0[i][m-1]
    contacts={}
    for contact in runtime_contacts['contacts']:
        updated=grid[(contact['geometry_cell'],contact['material_index']+1)]
        contacts[contact['pool_index']]=dict(thermal_state={k:updated[k] for k in ('temperatures','thickness_30','reciprocal_38','coefficients_40_58','remaining_time_28')},
            temperature_20=updated['temperatures'][4],degradation_coordinate_f0=updated['degradation_coordinate_f0'],
            sector_affected=contact['geometry_cell'] in schedule['affected_cells'])
    return dict(source_coverage=source_coverage,schedule=schedule,contacts=contacts,stages=stages,gas_temperature_precontact=gas,
                angular_speed=angular_speed,grid=grid)
