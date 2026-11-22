function result = rf2ReconstructedContactGeometry(runtime52, materialIndex, cellIndex, frame, normal, planeConstant, originalThickness, remainingThickness)
%RF2RECONSTRUCTEDCONTACTGEOMETRY Prepared lookup-to-contact reconstruction.
% materialIndex and cellIndex retain native ZERO-based indices (0..6,0..71).
% frame has axis_a, axis_b, axis_c and ring_center world3 vectors.
% No collision detection, force law or native trajectory parity is implied.
validateattributes(runtime52,{'numeric'},{'real','finite','vector','numel',52});
validateattributes(materialIndex,{'numeric'},{'scalar','integer','>=',0,'<=',6});
validateattributes(cellIndex,{'numeric'},{'scalar','integer','>=',0,'<=',71});
validateattributes(normal,{'numeric'},{'real','finite','vector','numel',3});
validateattributes([planeConstant originalThickness remainingThickness],{'numeric'},{'real','finite','numel',3});
a=worldVector(frame.axis_a);b=worldVector(frame.axis_b);c=worldVector(frame.axis_c);
center=worldVector(frame.ring_center);n=worldVector(normal);
start=25+4*double(materialIndex);
profile=double(single(reshape(runtime52(start:start+3),1,4)));
assert(all(isfinite(profile)),'rf2:ContactProfile','Float32 profile overflow.');
wear=double(originalThickness)-double(remainingThickness);
lateral=profile(1)-profile(3)*wear;radial=profile(2)-profile(4)*wear;
samples=zeros(3,2);
for j=0:1
    angle=((double(cellIndex)+(double(j)-0.5)*0.5)*6.283185307179586)*0.013888888888888888;
    samples(j+1,:)=[sin(angle) cos(angle)];
end
angle=(double(cellIndex)*6.283185307179586)*0.013888888888888888;
samples(3,:)=[sin(angle) cos(angle)];
directions=zeros(3,3);offsets=zeros(3,3);depths=zeros(1,3);points=zeros(3,3);
centerDepth=double(planeConstant)-((n(2)*center(2)+n(1)*center(1))+n(3)*center(3));
for j=1:3
    v=samples(j,1)*b+samples(j,2)*c;directions(j,:)=v;
    q=[lateral*a(1)+radial*v(1),radial*v(2)+lateral*a(2),radial*v(3)+lateral*a(3)];
    offsets(j,:)=q;
    d=centerDepth-((n(2)*q(2)+n(1)*q(1))+n(3)*q(3));depths(j)=d;
    points(j,:)=[(q(1)+center(1))+d*n(1),d*n(2)+(q(2)+center(2)),d*n(3)+(q(3)+center(3))];
end
raw=[n(3)*a(2)-a(3)*n(2),n(1)*a(3)-n(3)*a(1),a(1)*n(2)-n(1)*a(2)];
divisor=sqrt(((raw(2)*raw(2)+raw(1)*raw(1))+raw(3)*raw(3))+1.1754943508222875e-38);
inverse=1/divisor;t1=raw*inverse;
t0=[n(2)*t1(3)-n(3)*t1(2),n(3)*t1(1)-n(1)*t1(3),n(1)*t1(2)-n(2)*t1(1)];
assert(all(isfinite([directions(:);offsets(:);depths(:);points(:);t0(:);t1(:)])), ...
    'rf2:ContactArithmetic','Nonfinite contact geometry.');
result=struct('profile_float32',profile,'wear_depth',wear,'lateral',lateral,'radial',radial, ...
    'directions',directions,'offsets',offsets,'depths',depths,'projected_points',points, ...
    'bristle_points',points(1:2,:),'positive_depth_count',sum(depths>0), ...
    'tangent0',t0,'normal',n,'tangent1',t1,'tangent_norm',divisor);
end

function value=worldVector(value)
validateattributes(value,{'numeric'},{'real','finite','vector','numel',3});
value=double(reshape(value,1,3));
end
