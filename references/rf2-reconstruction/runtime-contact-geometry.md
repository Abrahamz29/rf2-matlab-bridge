# Contact sample geometry

Source: ModMode hybrid 989870 C/ASM, initializer 9ae430 ASM; retrieved
2026-11-22. See modmode-evidence-index.json for binary hashes and bundle.

Orientation columns are A=(ea0,eb8,ed0), B=(ea8,ec0,ed8),
C=(eb0,ec8,ee0), all runtime-relative double offsets. Ring center is
(e50,e58,e60). Contact geometry index k is uint16 at+64; material index m
is byte+66. Material M=runtime.pointer[1248]+(m+1)*1cf8.

The 52-float lookup output is written directly to runtime+1020 by0b91c0,
called from9ac770 with runtime+10f0 table settings. Consequently the seven
profile float4 records at1080+16*m are exactly output indices24+4*m through
27+4*m. No intervening coordinate transform is applied to these stored four
values. Pressure argument is gauge pressure (runtime12c8-101325), with
temperature and squared angular velocity supplied as the other two axes.

Initializer 9ae430 at9ae500..592 constructs 72 cells, each containing three
double pairs at global141645b30+0x30*k. Pair j=(sin(angle),cos(angle)).
For j0,1 angle=`((double(k)+(double(j)-0.5)*0.5)*2pi)*(1/72)`;
for j2 angle=`(double(k)*2pi)*(1/72)`. Native constants at14100b1e0,
14100a9c8,14100ae50 are 6.283185307179586,0.013888888888888888,0.5.
The two bristles use samples0/1; sample2 is central terrain interpolation.
Loop bound CMP EAX,2 at98d188 confirms only two bristle updates.

For each sample pair (a,b), V=a*B+b*C componentwise. The runtime float4
profile at1080+0x10*m is widened to double BEFORE arithmetic (98a7e1..853).
Wear depth w=M68-contact30. Set lateral=f0-f2*w and radial=f1-f3*w.
Sample offset Q has exact operand grouping:

```
Qx = lateral*Ax + radial*Vx
Qy = radial*Vy + lateral*Ay
Qz = radial*Vz + lateral*Az
```

Plane normal N is contact+c8/d0/d8; planeConstant is+e0. Depth is
`(planeConstant-((Ny*Cy+Nx*Cx)+Nz*Cz))-((Ny*Qy+Nx*Qx)+Nz*Qz)`
where C here denotes ring center. ASM pre-adds Q+center at98b134/13c/151:
projected Px=(Qx+Cx)+depth*Nx, Py=depth*Ny+(Qy+Cy),
Pz=depth*Nz+(Qz+Cz), as confirmed at98b4aa/4b6/4c2.
All three positive-depth tests occur before expensive contact processing;
an existing nonzero packed bristle state also keeps processing active.

Basis signs are important: unnormalized T1 is **A cross N**:
`(Nz*Ay-Az*Ny, Nx*Az-Nz*Ax, Ax*Ny-Nx*Ay)`.
Its divisor is sqrt(`((T1y*T1y+T1x*T1x)+T1z*T1z)+FLT_MIN`).
Native code computes reciprocal divisor once (DIVSD98affd), multiplies each
component (98b001/006/00b), then T0=N cross T1. Direct component/divisor
division is not an operation-order faithful substitute.
It does not separately normalize T0 or N. Near parallel A/N therefore retains
the native degeneracy rather than substituting an arbitrary tangent.
