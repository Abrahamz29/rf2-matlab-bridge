#include "mex.h"
#include "rf2_runtime_series.h"
#include <algorithm>
#include <chrono>
#include <cmath>
#include <cstring>
#include <limits>
#include <memory>
#include <stdexcept>
#include <string>
#include <vector>

namespace {
using Clock=std::chrono::steady_clock;
struct MxDelete { void operator()(mxArray *p) const { if(p) mxDestroyArray(p); } };
using Mx=std::unique_ptr<mxArray,MxDelete>;
struct RuntimeDelete { void operator()(rf2_r1_runtime *p) const { rf2_rt_r1_destroy(p); } };
using Runtime=std::unique_ptr<rf2_r1_runtime,RuntimeDelete>;
void require(bool ok,const std::string &message) { if(!ok) throw std::runtime_error(message); }
const mxArray *field(const mxArray *s,mwIndex index,const char *name) {
    require(s&&mxIsStruct(s),"Expected a struct for "+std::string(name));
    const mxArray *v=mxGetField(s,index,name);
    require(v!=nullptr,"Missing field "+std::string(name));return v;
}
void shape(const mxArray *a,mxClassID cls,size_t count,const char *name) {
    require(a&&mxGetClassID(a)==cls&&!mxIsComplex(a)&&!mxIsSparse(a)&&
        mxGetNumberOfDimensions(a)==2&&mxGetNumberOfElements(a)==count,
        std::string(name)+": wrong real numeric class or dimensions");
}
void vector_shape(const mxArray *a,mxClassID cls,size_t count,const char *name) {
    shape(a,cls,count,name);require(mxGetM(a)==1||mxGetN(a)==1||count==0,std::string(name)+": expected a vector");
}
template<class T> void finite(const T *v,size_t n,const char *name) {
    for(size_t i=0;i<n;++i) require(std::isfinite(static_cast<double>(v[i])),std::string(name)+": nonfinite value");
}
const double *doubles(const mxArray *a,size_t n,const char *name) {
    vector_shape(a,mxDOUBLE_CLASS,n,name);const double *p=mxGetPr(a);finite(p,n,name);return p;
}
const double *matrix(const mxArray *a,size_t rows,size_t columns,const char *name) {
    shape(a,mxDOUBLE_CLASS,rows*columns,name);require(mxGetM(a)==rows&&mxGetN(a)==columns,std::string(name)+": matrix shape mismatch");
    const double *p=mxGetPr(a);finite(p,rows*columns,name);return p;
}
double scalar(const mxArray *a,const char *name) { return *doubles(a,1,name); }
template<class T> const T *integers(const mxArray *a,mxClassID cls,size_t n,const char *name) {
    vector_shape(a,cls,n,name);return static_cast<const T*>(mxGetData(a));
}
bool flag(const mxArray *a,const char *name) { shape(a,mxLOGICAL_CLASS,1,name);return mxIsLogicalScalarTrue(a); }
template<class T> void raw(const mxArray *a,T &out,const char *name) {
    vector_shape(a,mxUINT8_CLASS,sizeof(T),name);std::memcpy(&out,mxGetData(a),sizeof(T));
}
void ring_finite(const rf2_rt_ring &r,const char *name) {
    finite(r.position,3,name);finite(r.velocity,3,name);finite(r.orientation,9,name);finite(r.momentum,3,name);
    finite(r.angular_velocity,3,name);finite(&r.inverse_mass,1,name);finite(r.principal_inertia,3,name);
    finite(r.inverse_principal_inertia,3,name);finite(r.inverse_world_inertia,6,name);
}
void body_finite(const rf2_rt_body &r,const char *name) {
    finite(r.position,3,name);finite(r.velocity,3,name);finite(r.orientation,9,name);
    finite(r.angular_velocity,3,name);finite(r.force,3,name);finite(r.torque,3,name);
}
template<class T> void packed_finite(const uint8_t *p,size_t offset,size_t n,const char *name) {
    for(size_t i=0;i<n;++i) { T v;std::memcpy(&v,p+offset+i*sizeof(T),sizeof(T));finite(&v,1,name); }
}
void state_buffers_finite(const rf2_r1_state &s) {
    for(size_t i=0;i<RF2_FORCE_POOL_COUNT;i++) {
        const uint8_t *p=s.pool+i*RF2_FORCE_POOL_RECORD;
        packed_finite<double>(p,0,12,"contact thermal state");
        packed_finite<double>(p,0x68,10,"contact anchor/history");
        packed_finite<float>(p,0xb8,2,"contact microhistory");
        packed_finite<double>(p,0xc0,5,"contact geometry");
        packed_finite<double>(p,0xf0,2,"contact degradation/wear");
        require(s.written_logs[i]<=1,"Invalid written-log flag");
        if(s.written_logs[i]) packed_finite<double>(p,0x100,1,"contact log");
    }
    for(size_t i=0;i<72;i++) {
        packed_finite<double>(s.left,i*0x60,12,"left thermal state");
        packed_finite<double>(s.right,i*0x60,12,"right thermal state");
    }
    for(size_t i=0;i<8;i++) packed_finite<double>(s.header,0x418+i*0x60,9,"sector state");
    packed_finite<double>(s.header,0x3f0,1,"sector normalizer");
    packed_finite<double>(s.header,0xf70,3,"cached inertia");
    packed_finite<float>(s.header,0x1020,52,"header runtime52");
    for(size_t i=0;i<3;i++) require(s.header[0x13d0+i]<=1,"Invalid thermal/wear/rigid flag");
}
void shared_finite(const rf2_fc_shared &s) {
    for(const auto &row:s.curves) finite(row,9,"force curves");
    finite(s.wlf,4,"WLF");finite(s.rates,2,"rates");finite(s.pressure,3,"pressure");
    finite(s.pressure_coefficients,28,"pressure coefficients");finite(s.log_table,64,"log table");
    finite(s.degradation,32,"degradation");for(const auto &row:s.surfaces) finite(row,3,"surfaces");
    finite(s.friction,16,"friction");finite(s.thermal,3,"thermal");finite(&s.abrasion_origin,1,"abrasion origin");
    finite(&s.abrasion_scale,1,"abrasion scale");finite(s.abrasion,32,"abrasion");finite(s.wear_grip,32,"wear grip");
}
void force_finite(const rf2_force_phase_config &f) {
    shared_finite(f.shared);
    for(const auto &m:f.material) {
        require(m.patch_table==nullptr,"forceConfig patch pointers must be NULL");
        for(const auto &row:m.spring_affine) finite(row,4,"spring affine");
        finite(m.spring_denominators,5,"spring denominators");finite(m.adhesion,4,"adhesion");
        finite(&m.inverse_area,1,"inverse area");finite(&m.normal_damper,1,"normal damper");finite(m.thermal,RF2_TM_COUNT,"thermal material");
    }
    for(const auto &row:f.patch_tables) finite(row,1716,"patch table");
    finite(f.original_thickness,7,"original thickness");
    for(const auto &row:f.geometry_pairs) for(const auto &pair:row) finite(pair,2,"geometry pair");
    finite(&f.dt,1,"dt");finite(&f.runtime1260,1,"normal runtime");
    for(const auto &t:f.terrain) { finite(t.fields,6,"terrain");require(t.surface_index>=0&&t.surface_index<7,"Invalid terrain surface index"); }
}
Mx make_struct(const char **fields,int n,mwSize rows=1,mwSize cols=1) {
    Mx p(mxCreateStructMatrix(rows,cols,n,fields));require(bool(p),"Cannot allocate MATLAB struct");return p;
}
Mx number(double x) { Mx p(mxCreateDoubleScalar(x));require(bool(p),"Cannot allocate MATLAB scalar");return p; }
Mx logical(bool x) { Mx p(mxCreateLogicalScalar(x));require(bool(p),"Cannot allocate MATLAB logical");return p; }
Mx text(const char *x) { Mx p(mxCreateString(x));require(bool(p),"Cannot allocate MATLAB text");return p; }
Mx values(const double *x,size_t n) {
    Mx p(mxCreateDoubleMatrix(1,n,mxREAL));require(bool(p),"Cannot allocate MATLAB vector");
    if(n) std::memcpy(mxGetPr(p.get()),x,n*sizeof(double));
    return p;
}
Mx bytes(const void *x,size_t n) {
    Mx p(mxCreateNumericMatrix(1,n,mxUINT8_CLASS,mxREAL));require(bool(p),"Cannot allocate MATLAB byte vector");
    if(n) std::memcpy(mxGetData(p.get()),x,n);
    return p;
}
void set(mxArray *s,mwIndex i,const char *key,Mx value) { mxSetField(s,i,key,value.release()); }
Mx ring_output(const rf2_rt_ring &r) {
    const char *names[]={"position","velocity","orientation","momentum","angular_velocity","inverse_mass","principal_inertia","inverse_principal_inertia","inverse_world_inertia","rotation_counter"};
    Mx out=make_struct(names,10);set(out.get(),0,"position",values(r.position,3));set(out.get(),0,"velocity",values(r.velocity,3));
    set(out.get(),0,"orientation",values(r.orientation,9));set(out.get(),0,"momentum",values(r.momentum,3));set(out.get(),0,"angular_velocity",values(r.angular_velocity,3));
    set(out.get(),0,"inverse_mass",number(r.inverse_mass));set(out.get(),0,"principal_inertia",values(r.principal_inertia,3));
    set(out.get(),0,"inverse_principal_inertia",values(r.inverse_principal_inertia,3));set(out.get(),0,"inverse_world_inertia",values(r.inverse_world_inertia,6));
    set(out.get(),0,"rotation_counter",number(r.rotation_counter));return out;
}
template<class Getter> Mx trace(const std::vector<rf2_r1_sample> &samples,size_t width,Getter get) {
    const size_t n=samples.size();Mx a(mxCreateDoubleMatrix(n,width,mxREAL));require(bool(a),"Cannot allocate MATLAB trajectory");double *p=mxGetPr(a.get());
    for(size_t i=0;i<n;++i) for(size_t k=0;k<width;++k) p[k*n+i]=get(samples[i],i,k);
    return a;
}

mxArray *run(const mxArray *model,const mxArray *cases,const mxArray *options) {
    require(model&&mxIsStruct(model)&&mxGetNumberOfElements(model)==1,"model must be scalar struct");
    require(cases&&mxIsStruct(cases)&&mxGetNumberOfDimensions(cases)==2&&mxGetNumberOfElements(cases)>0,"cases must be nonempty struct matrix");
    require(options&&mxIsStruct(options)&&mxGetNumberOfElements(options)==1,"options must be scalar struct");
    bool trajectory=true,final_state=false;
    if(const mxArray *v=mxGetField(options,0,"returnTrajectory")) trajectory=flag(v,"returnTrajectory");
    if(const mxArray *v=mxGetField(options,0,"returnFinalState")) final_state=flag(v,"returnFinalState");
    require(*integers<uint32_t>(field(model,0,"schema"),mxUINT32_CLASS,1,"schema")==1,"Unsupported prepared model schema");
    const mxArray *sha=field(model,0,"sourceSha256");require(mxIsChar(sha)&&mxGetM(sha)==1&&mxGetNumberOfElements(sha)==64,"sourceSha256 must be 64 hex characters");
    const mxChar *chars=mxGetChars(sha);std::string hash;for(size_t i=0;i<64;i++){unsigned c=chars[i];require((c>='0'&&c<='9')||(c>='a'&&c<='f')||(c>='A'&&c<='F'),"Invalid sourceSha256");hash+=static_cast<char>(c);}
    rf2_rt_lookup lookup={};const mxArray *axes=field(model,0,"lookupAxes");require(mxIsCell(axes)&&mxGetM(axes)==1&&mxGetN(axes)==3,"lookupAxes must be 1x3 cell");
    const mxArray *bounds=field(model,0,"lookupBounds");shape(bounds,mxSINGLE_CLASS,12,"lookupBounds");require(mxGetM(bounds)==4&&mxGetN(bounds)==3,"lookupBounds must be 4x3");
    const float *b=static_cast<const float*>(mxGetData(bounds));finite(b,12,"lookupBounds");size_t expected_rows=1;
    for(size_t i=0;i<3;i++) {
        const mxArray *a=mxGetCell(axes,i);require(a!=nullptr,"Missing lookup axis");size_t n=mxGetNumberOfElements(a);require(n>0&&n<=std::numeric_limits<size_t>::max()/expected_rows,"Invalid lookup axis extent");
        const double *p=doubles(a,n,"lookup axis");for(size_t j=1;j<n;j++) require(p[j]>p[j-1],"Lookup axes must increase strictly");
        lookup.axes[i]={n,p,b[i*4],b[i*4+1],b[i*4+2],b[i*4+3]};expected_rows*=n;
    }
    const mxArray *table=field(model,0,"runtime52");require(expected_rows<=std::numeric_limits<size_t>::max()/52,"Lookup extent overflow");shape(table,mxSINGLE_CLASS,52*expected_rows,"runtime52");require(mxGetM(table)==52&&mxGetN(table)==expected_rows,"runtime52 must be 52xN");
    lookup.rows=expected_rows;lookup.runtime52=static_cast<const float*>(mxGetData(table));finite(lookup.runtime52,52*expected_rows,"runtime52");
    rf2_rt_heat_capacity cp={};const mxArray *cpv=field(model,0,"cpValues");cp.count=mxGetNumberOfElements(cpv);require(cp.count>0,"Empty Cp table");cp.values=doubles(cpv,cp.count,"cpValues");cp.axis_pairs=matrix(field(model,0,"cpAxis"),2,cp.count,"cpAxis");std::copy_n(doubles(field(model,0,"cpBounds"),4,"cpBounds"),4,cp.boundary);
    for(size_t i=1;i<cp.count;i++) require(cp.axis_pairs[i*2]>cp.axis_pairs[(i-1)*2],"Cp axes must increase strictly");
    auto force=std::make_unique<rf2_force_phase_config>();raw(field(model,0,"forceConfig"),*force,"forceConfig");force_finite(*force);
    rf2_sector_input sector={};raw(field(model,0,"sectorConfig"),sector,"sectorConfig");for(const auto &row:sector.material) finite(row,25,"sector material");for(const auto &row:sector.angle) finite(row,2,"sector angle");
    finite(&sector.dt,1,"sector dt");finite(&sector.gas_temperature,1,"sector gas T");finite(&sector.gas_amount,1,"sector gas amount");finite(&sector.gas_cp,1,"sector Cp");finite(&sector.gas_factor,1,"sector factor");
    require(force->dt>0&&force->dt==sector.dt,"Positive matching force/sector timestep required");
    double mass=scalar(field(model,0,"baseRingMass"),"baseRingMass");require(mass>0,"baseRingMass must be positive");
    const size_t ncase=mxGetNumberOfElements(cases);
    std::vector<rf2_r1_case_config> configs(ncase);std::vector<std::unique_ptr<rf2_r1_state>> states(ncase),finals(ncase);
    std::vector<std::vector<rf2_segment_bvh_node>> topologies(ncase);
    std::vector<std::vector<rf2_r1_sample>> samples(ncase);std::vector<rf2_r1_case_result> results(ncase);
    for(size_t i=0;i<ncase;i++) {
        auto &c=configs[i];states[i]=std::make_unique<rf2_r1_state>();raw(field(cases,i,"state"),*states[i],"state");auto &s=*states[i];
        ring_finite(s.ring,"initial ring");finite(&s.gas.volume,1,"gas volume");finite(&s.gas.amount,1,"gas amount");finite(&s.gas.temperature,1,"gas temperature");finite(&s.gas.absolute_pressure,1,"gas pressure");finite(&s.damping_power,1,"damping power");
        state_buffers_finite(s);
        require(s.active_count<=RF2_FORCE_POOL_COUNT&&s.cache_capacity>0&&s.cache_capacity<=RF2_FORCE_CACHE_MAX_CAPACITY,"Invalid state capacity");
        for(size_t j=0;j<s.active_count;j++) require(s.active[j]<RF2_FORCE_POOL_COUNT,"Invalid active index");
        for(size_t j=0;j<s.cache_capacity;j++) require(s.cache_permutation[j]<s.cache_capacity,"Invalid cache permutation");
        c.initial=&s;c.collision.angles=matrix(field(cases,i,"collisionAngles"),2,72,"collisionAngles");
        c.collision.source_to_slot=integers<uint16_t>(field(cases,i,"collisionSourceToSlot"),mxUINT16_CLASS,504,"collisionSourceToSlot");
        c.collision.pool_ids=integers<uint16_t>(field(cases,i,"collisionPoolIds"),mxUINT16_CLASS,504,"collisionPoolIds");
        for(size_t j=0;j<504;j++) require(c.collision.source_to_slot[j]<504&&c.collision.pool_ids[j]<504,"Invalid collision map index");
        const mxArray *top=field(cases,i,"collisionTopology");
        size_t topology_bytes=mxGetNumberOfElements(top), node_size=sizeof(rf2_segment_bvh_node);
        require(topology_bytes>0&&topology_bytes%node_size==0&&topology_bytes/node_size<=RF2_RUNTIME_BVH_NODES,
                "Invalid prepared BVH node count");
        vector_shape(top,mxUINT8_CLASS,topology_bytes,"collisionTopology");
        topologies[i].resize(topology_bytes/node_size);
        std::memcpy(topologies[i].data(),mxGetData(top),topology_bytes);
        for(const auto &node:topologies[i]){finite(node.low,3,"BVH low");finite(node.high,3,"BVH high");}
        c.collision.topology=topologies[i].data();c.collision.node_count=topologies[i].size();c.collision.triangle_vertices=matrix(field(cases,i,"collisionTriangles"),3,6,"collisionTriangles");
        std::copy_n(integers<uint64_t>(field(cases,i,"collisionPrimitives"),mxUINT64_CLASS,2,"collisionPrimitives"),2,c.collision.triangle_primitives);
        c.collision.candidate_begin=*integers<uint64_t>(field(cases,i,"candidateBegin"),mxUINT64_CLASS,1,"candidateBegin");c.collision.candidate_capacity=*integers<uint64_t>(field(cases,i,"candidateCapacity"),mxUINT64_CLASS,1,"candidateCapacity");
        std::copy_n(integers<uint64_t>(field(cases,i,"queryVector"),mxUINT64_CLASS,3,"queryVector"),3,c.collision.query_vector);c.collision.bristle_depth=scalar(field(cases,i,"bristleDepth"),"bristleDepth");
        raw(field(cases,i,"hubInitial"),c.hub_initial,"hubInitial");body_finite(c.hub_initial,"hubInitial");raw(field(cases,i,"controlledHubInitial"),c.controlled_hub_initial,"controlledHubInitial");ring_finite(c.controlled_hub_initial,"controlledHubInitial");
        std::copy_n(doubles(field(cases,i,"stiffness"),6,"stiffness"),6,c.stiffness);std::copy_n(doubles(field(cases,i,"damping"),6,"damping"),6,c.damping);std::copy_n(doubles(field(cases,i,"externalAcceleration"),3,"externalAcceleration"),3,c.external_acceleration);
        const double *controls=doubles(field(cases,i,"controls"),5,"controls");c.camber_deg=controls[0];c.longitudinal_velocity=controls[1];c.slip_ratio=controls[2];c.nominal_radius=controls[3];c.goal_load=controls[4];
        c.steps=*integers<uint32_t>(field(cases,i,"steps"),mxUINT32_CLASS,1,"steps");c.first_sample=*integers<uint32_t>(field(cases,i,"firstSample"),mxUINT32_CLASS,1,"firstSample");c.free_rolling=flag(field(cases,i,"freeRolling"),"freeRolling");
        require(c.steps>0&&c.steps<=1000000&&c.first_sample>0&&c.first_sample<=c.steps&&c.nominal_radius>0,"Require 1..1000000 steps, 1..steps firstSample and positive nominal radius");
        if(trajectory) {samples[i].resize(c.steps);results[i].trajectory=samples[i].data();}
        if(final_state) {finals[i]=std::make_unique<rf2_r1_state>();results[i].final_state=finals[i].get();}
    }
    rf2_r1_model_config model_config={&lookup,&cp,force.get(),&sector,mass};rf2_r1_runtime *pointer=nullptr;
    auto model_start=Clock::now();
    int status=rf2_rt_r1_create(&model_config,&pointer);Runtime runtime(pointer);require(status==0,"Native R1 resident creation failed: "+std::to_string(status));
    double model_seconds=std::chrono::duration<double>(Clock::now()-model_start).count();
    rf2_r1_error error={};status=rf2_rt_r1_series(runtime.get(),configs.data(),ncase,results.data(),&error);
    require(status==0,"Native R1 series failed: status "+std::to_string(status)+", case "+std::to_string(error.case_index)+", step "+std::to_string(error.step)+", stage "+std::to_string(error.stage)+", detail "+std::to_string(error.detail)+", pool "+std::to_string(error.pool_index));
    const char *names[]={"schema","status","backend","native_only","model","steps","dt_s","result","hub_reaction","mean","timing","final_state","controlled_hub_final"};
    Mx out=make_struct(names,13,mxGetM(cases),mxGetN(cases));
    for(size_t i=0;i<ncase;i++) {
        auto start=Clock::now();const auto &stat=results[i].statistics;const auto &v=samples[i];
        set(out.get(),i,"schema",number(1));set(out.get(),i,"status",text("completed"));set(out.get(),i,"backend",text("native_c_r1_series"));set(out.get(),i,"native_only",logical(true));
        const char *model_names[]={"sha256"};Mx provenance=make_struct(model_names,1);set(provenance.get(),0,"sha256",text(hash.c_str()));set(out.get(),i,"model",std::move(provenance));set(out.get(),i,"steps",number(stat.steps));set(out.get(),i,"dt_s",number(force->dt));
        const char *rn[]={"time_s","hub_time_s","force_N","torque_Nm","active_contacts","gas_absolute_pressure_Pa","gas_gauge_pressure_Pa","gas_temperature_K","gas_volume_m3","ring_position_m","ring_velocity_m_s","ring_angular_velocity_rad_s","max_accumulated_wear_m","carcass_lookup_temperature_K"};Mx result=make_struct(rn,14);
        set(result.get(),0,"time_s",trace(v,1,[&](const rf2_r1_sample &,size_t j,size_t){return (states[i]->step+j+1)*force->dt;}));
        set(result.get(),0,"hub_time_s",trace(v,1,[&](const rf2_r1_sample &,size_t j,size_t){return (states[i]->step+j)*force->dt;}));
#define VECTOR_TRACE(key,member) set(result.get(),0,key,trace(v,3,[](const rf2_r1_sample &s,size_t,size_t k){return s.member[k];}))
#define SCALAR_TRACE(key,expression) set(result.get(),0,key,trace(v,1,[](const rf2_r1_sample &s,size_t,size_t){return static_cast<double>(expression);}))
        VECTOR_TRACE("force_N",force);VECTOR_TRACE("torque_Nm",torque);VECTOR_TRACE("ring_position_m",ring_position);VECTOR_TRACE("ring_velocity_m_s",ring_velocity);VECTOR_TRACE("ring_angular_velocity_rad_s",ring_angular_velocity);
        SCALAR_TRACE("active_contacts",s.active_count);SCALAR_TRACE("gas_absolute_pressure_Pa",s.absolute_pressure);SCALAR_TRACE("gas_gauge_pressure_Pa",s.absolute_pressure-101325.);SCALAR_TRACE("gas_temperature_K",s.gas_temperature);SCALAR_TRACE("gas_volume_m3",s.gas_volume);SCALAR_TRACE("max_accumulated_wear_m",s.max_accumulated_wear);SCALAR_TRACE("carcass_lookup_temperature_K",s.carcass_temperature);
#undef VECTOR_TRACE
#undef SCALAR_TRACE
        set(out.get(),i,"result",std::move(result));const char *hn[]={"force_N","torque_Nm","position_m","angular_velocity_rad_s"};Mx hub=make_struct(hn,4);
        set(hub.get(),0,"force_N",trace(v,3,[](const rf2_r1_sample &s,size_t,size_t k){return s.hub_force[k];}));set(hub.get(),0,"torque_Nm",trace(v,3,[](const rf2_r1_sample &s,size_t,size_t k){return s.hub_torque[k];}));set(hub.get(),0,"position_m",trace(v,3,[](const rf2_r1_sample &s,size_t,size_t k){return s.hub_position[k];}));set(hub.get(),0,"angular_velocity_rad_s",trace(v,3,[](const rf2_r1_sample &s,size_t,size_t k){return s.hub_angular_velocity[k];}));set(out.get(),i,"hub_reaction",std::move(hub));
        const char *mn[]={"force_N","torque_Nm","hub_force_N","hub_torque_Nm","firstSample","sample_count"};Mx mean=make_struct(mn,6);set(mean.get(),0,"force_N",values(stat.mean_force,3));set(mean.get(),0,"torque_Nm",values(stat.mean_torque,3));set(mean.get(),0,"hub_force_N",values(stat.mean_hub_force,3));set(mean.get(),0,"hub_torque_Nm",values(stat.mean_hub_torque,3));set(mean.get(),0,"firstSample",number(configs[i].first_sample));set(mean.get(),0,"sample_count",number(stat.sample_count));set(out.get(),i,"mean",std::move(mean));
        set(out.get(),i,"final_state",bytes(finals[i].get(),final_state?sizeof(rf2_r1_state):0));set(out.get(),i,"controlled_hub_final",stat.hub_controlled?ring_output(stat.controlled_hub_final):values(nullptr,0));
        const double materialization=std::chrono::duration<double>(Clock::now()-start).count();
        const char *tn[]={"setup_seconds","physics_seconds","trajectory_collection_seconds","solve_and_collect_seconds","simulated_seconds","steps_per_wall_second","mex_materialization_seconds","includes_python_orchestration","includes_native_capture","native_model_setup_seconds"};Mx timing=make_struct(tn,10);
        double solve=stat.physics_seconds+stat.collection_seconds;set(timing.get(),0,"setup_seconds",number(stat.setup_seconds));set(timing.get(),0,"physics_seconds",number(stat.physics_seconds));set(timing.get(),0,"trajectory_collection_seconds",number(stat.collection_seconds));set(timing.get(),0,"solve_and_collect_seconds",number(solve));set(timing.get(),0,"simulated_seconds",number(configs[i].steps*force->dt));set(timing.get(),0,"steps_per_wall_second",number(solve>0?configs[i].steps/solve:0.));set(timing.get(),0,"mex_materialization_seconds",number(materialization));set(timing.get(),0,"includes_python_orchestration",logical(false));set(timing.get(),0,"includes_native_capture",logical(false));set(out.get(),i,"timing",std::move(timing));
        set(mxGetField(out.get(),i,"timing"),0,"native_model_setup_seconds",number(model_seconds));
    }
    return out.release();
}
} // namespace

mxArray *rf2_r1_mex_series(const mxArray *model,const mxArray *cases,const mxArray *options) {
    try { return run(model,cases,options); }
    catch(const std::exception &error) { mexErrMsgIdAndTxt("rf2:native:R1Series","%s",error.what()); }
    catch(...) { mexErrMsgIdAndTxt("rf2:native:R1Series","Unknown native series failure"); }
    return nullptr;
}
