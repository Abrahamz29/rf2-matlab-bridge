function report=rf2ReconstructedContactGeometrySmoke(snapshotPath, pythonReportPath)
% Compare all captured contact geometries with independently generated Python.
snapshot=jsondecode(fileread(snapshotPath));r=snapshot.runtime_contacts;
reference=jsondecode(fileread(pythonReportPath));
assert(r.active_count==numel(reference.contacts) && r.active_count>0);
fields={'profile_float32','wear_depth','lateral','radial','directions','offsets', ...
    'depths','projected_points','tangent0','normal','tangent1','tangent_norm'};
maximum=0;values=0;
for i=1:r.active_count
    contact=r.contacts(i);expected=reference.contacts(i);
    assert(contact.pool_index==expected.pool_index);
    actual=rf2ReconstructedContactGeometry(r.runtime52,contact.material_index,contact.geometry_cell, ...
        r,contact.normal,contact.plane_constant,contact.material_thickness_68,contact.remaining_thickness_30);
    for j=1:numel(fields)
        x=actual.(fields{j});y=expected.geometry.(fields{j});
        assert(numel(x)==numel(y));
        error=max(abs(x(:)-y(:)));maximum=max(maximum,error);values=values+numel(x);
        assert(error<=1e-14,'rf2:ContactSmoke','Python/MATLAB contact geometry mismatch.');
    end
    assert(actual.positive_depth_count==expected.geometry.positive_depth_count);
end
caught=false;
try
    rf2ReconstructedContactGeometry(r.runtime52,7,0,r,[0 1 0],0,.003,.003);
catch
    caught=true;
end
assert(caught,'rf2:ContactSmoke','Out-of-range native material index accepted.');
% Independent rotated/worn analytical case, outside the captured flat-road set.
frame=struct('axis_a',[0 1 0],'axis_b',[0 0 1],'axis_c',[1 0 0],'ring_center',[0 0 2]);
table=[zeros(1,24) repmat([.25 4 .5 2],1,7)];
worn=rf2ReconstructedContactGeometry(table,6,0,frame,[0 0 1],0,.5,.25);
assert(isequal(worn.projected_points(3,:),[3.5 .125 0]));
assert(isequal(worn.tangent0,[0 1 0]) && isequal(worn.tangent1,[1 0 0]));
report=struct('ok',true,'contacts',r.active_count,'comparedValues',values,'maximumAbsoluteDifference',maximum, ...
    'rotatedWornAnalyticalCase',true, ...
    'scope','Prepared geometry Python/MATLAB comparison, not native force validation');
disp(report);
end
