"""Plot corrected source PatchD against hashed native Case0 oracle."""
from __future__ import annotations

import argparse
from html import escape
import json
from pathlib import Path
import struct
import sys

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT), str(ROOT / 'tyres/tools')]
from capture_source_sport_case2_entry import sha

SOURCE = ROOT / 'tyres/output/reconstruction/sport225-case0-source-patch-rd-v3-20261205'
NATIVE = ROOT / 'tyres/output/reconstruction/sport225-final-idle-lookup-patch-20261205-run1'


def plot(source: Path, native: Path, out: Path) -> dict:
    report = json.loads((source / 'report.json').read_text())
    manifest = json.loads((native / 'manifest.json').read_text())
    if report['schema'] != 3 or report['case'] != 0 or not report['complete'] or \
            manifest['tgm_sha256'] != report['tgm_sha256'] or \
            sha(native / 'report.json') != manifest['report_sha256'] or \
            sha(source / 'patch-d49x12x13.f32le') != report['patch_d_sha256'] or \
            sha(native / 'patch_d_case00.bin') != manifest['raw_files']['patch_d_case00.bin']:
        raise ValueError('Source/native PatchD identity differs')
    source_values = struct.unpack('<7644f', (source / 'patch-d49x12x13.f32le').read_bytes())
    native_values = struct.unpack('<7644f', (native / 'patch_d_case00.bin').read_bytes())
    def at(values, n, j, c):
        return values[(n*12+j)*13+c]
    step_mm = 1000. * report['deflection_step_m']
    depths = [j*step_mm for j in range(12)]
    profile = report['load_density_reference_profile_xy_m']
    # 14..34 covers the axial tread; reversing gives ascending axial X.
    tread_nodes = list(range(34, 13, -1))
    x_mm = [1000.*profile[n][0] for n in tread_nodes]
    samples = (0, 3, 6, 9, 11)
    error = [[at(source_values,n,j,6)-at(native_values,n,j,6)
              for n in range(49)] for j in range(12)]
    bound = max(abs(value) for row in error for value in row)
    # Pure SVG keeps the research artifact reproducible without optional plot
    # packages. The full profile is not monotone in X, so the error map uses
    # explicit node indices rather than pretending it is an axial coordinate.
    w, h = 1420, 620
    left = (84, 105, 640, 380)
    right = (800, 105, 490, 380)
    xlo, xhi = min(x_mm), max(x_mm)
    curves = [[at(values,n,j,6)/1000. for n in tread_nodes]
              for j in samples for values in (source_values,native_values)]
    ylo = min(0., *(min(row) for row in curves))
    yhi = max(0., *(max(row) for row in curves))
    pad = max(1., (yhi-ylo)*.06)
    ylo -= pad; yhi += pad
    def lx(x): return left[0] + (x-xlo)/(xhi-xlo)*left[2]
    def ly(y): return left[1] + (yhi-y)/(yhi-ylo)*left[3]
    def hx(n): return right[0] + n*right[2]/49
    def hy(j): return right[1] + (11-j)*right[3]/12
    def line(x1,y1,x2,y2,stroke='#cbd5e1',width=1,dash=''):
        return (f'<line x1="{x1:.2f}" y1="{y1:.2f}" x2="{x2:.2f}" y2="{y2:.2f}" '
                f'stroke="{stroke}" stroke-width="{width}"'
                f'{f" stroke-dasharray={chr(34)}{dash}{chr(34)}" if dash else ""}/>')
    def txt(x,y,value,size=12,anchor='start',color='#243247',rotate=''):
        transform=f' transform="rotate({rotate} {x} {y})"' if rotate else ''
        return (f'<text x="{x}" y="{y}" font-size="{size}" text-anchor="{anchor}" '
                f'fill="{color}"{transform}>{escape(str(value))}</text>')
    def poly(points,color,dash=''):
        coords=' '.join(f'{x:.2f},{y:.2f}' for x,y in points)
        return (f'<polyline points="{coords}" fill="none" stroke="{color}" '
                f'stroke-width="2" stroke-linejoin="round"'
                f'{f" stroke-dasharray={chr(34)}{dash}{chr(34)}" if dash else ""}/>')
    svg=[f'<svg xmlns="http://www.w3.org/2000/svg" width="{w}" height="{h}" viewBox="0 0 {w} {h}">',
         '<rect width="100%" height="100%" fill="#ffffff"/>',
         txt(710,37,'Sport225 PatchV1 Case0 · Lastdichte-Lookup 49 × 12 × 13',20,'middle'),
         txt(710,62,'Korrigierte Source-Rechnung gegen separates Native-Orakel',13,'middle','#64748b'),
         txt(84,91,'Umfangsspalte 6 · TGM-Laufstreifen',15),
         txt(800,91,'Source − Native · Umfangsspalte 6',15)]
    for k in range(6):
        y=ylo+(yhi-ylo)*k/5
        svg += [line(left[0],ly(y),left[0]+left[2],ly(y)),
                txt(left[0]-10,ly(y)+4,f'{y:.0f}',11,'end')]
    for x in (-90,-60,-30,0,30,60,90):
        if xlo <= x <= xhi:
            svg += [line(lx(x),left[1],lx(x),left[1]+left[3]),
                    txt(lx(x),left[1]+left[3]+19,str(x),11,'middle')]
    svg += [line(left[0],left[1],left[0],left[1]+left[3],'#334155'),
            line(left[0],left[1]+left[3],left[0]+left[2],left[1]+left[3],'#334155')]
    palette=['#1d4ed8','#0891b2','#16a34a','#ea580c','#b91c1c']
    for j,color in zip(samples,palette):
        svg.append(poly([(lx(x),ly(at(source_values,n,j,6)/1000.))
                         for x,n in zip(x_mm,tread_nodes)],color))
        svg.append(poly([(lx(x),ly(at(native_values,n,j,6)/1000.))
                         for x,n in zip(x_mm,tread_nodes)],color,'6 4'))
    svg += [txt(left[0]+left[2]/2,529,'Axiale TGM-Position am Laufstreifen [mm]',13,'middle'),
            txt(23,300,'PatchD-Lastdichte [kPa]',13,'middle',rotate='-90'),
            txt(85,550,'Lookup-Auslenkung:',11)]
    for k,(j,color) in enumerate(zip(samples,palette)):
        xx=86+k*125
        svg += [line(xx,566,xx+22,566,color,3),
                txt(xx+28,570,f'{depths[j]:.1f} mm',11)]
    svg += [txt(85,589,'Durchgezogen: Source  ·  gestrichelt: Native',11)]
    for k in (0,12,24,36,48):
        svg += [txt(hx(k)+right[2]/98,right[1]+right[3]+19,str(k),11,'middle')]
    for j in (0,2,4,6,8,10):
        svg += [txt(right[0]-10,hy(j)+right[3]/24+4,f'{depths[j]:.1f}',11,'end')]
    for j,row in enumerate(error):
        for n,value in enumerate(row):
            t=min(1.,abs(value)/bound) if bound else 0.
            base=(220,38,38) if value >= 0 else (37,99,235)
            rgb=tuple(round(255+(component-255)*t) for component in base)
            svg.append(f'<rect x="{hx(n):.3f}" y="{hy(j):.3f}" '
                       f'width="{right[2]/49+.02:.3f}" height="{right[3]/12+.02:.3f}" '
                       f'fill="#{rgb[0]:02x}{rgb[1]:02x}{rgb[2]:02x}"/>')
    svg += [line(hx(24.5),right[1],hx(24.5),right[1]+right[3],'#475569',.7),
            txt(right[0]+right[2]/2,529,'Profilknoten [Index; Seitenwand–Laufstreifen–Seitenwand]',12,'middle'),
            txt(757,300,'Lookup-Auslenkung [mm]',13,'middle',rotate='-90'),
            txt(800,565,f'Blau: Source niedriger · Rot: Source höher · Bereich ±{bound:.1f} Pa',11),
            txt(710,609,f'Lookup-Auslenkung = j × {step_mm:.6f} mm; keine gemessene Karkassenkompression.',11,'middle','#475569'),
            '</svg>']
    out.parent.mkdir(parents=True, exist_ok=True)
    if out.suffix.lower() != '.svg':
        raise ValueError('This standard-library plotter writes SVG only')
    out.write_text('\n'.join(svg), encoding='utf-8')
    global_error, index = max((abs(s-n),i) for i,(s,n) in
                              enumerate(zip(source_values,native_values)))
    return dict(source_report_sha256=sha(source / 'report.json'),
                native_manifest_sha256=sha(native / 'manifest.json'),
                plot=str(out), sample_count=7644,
                lookup_step_mm=step_mm,
                center_circumference_index=6,
                max_center_column_error_pa=bound,
                global_max_error_pa=global_error,
                global_max_location={'profile_node': index//156,
                                     'lookup_depth_index': (index//13)%12,
                                     'circumference_index': index%13},
                physical_meaning='D is load density in Pa; lookup depth is j times nominal deflection spacing')


def main() -> None:
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('--source', type=Path, default=SOURCE)
    p.add_argument('--native', type=Path, default=NATIVE)
    p.add_argument('--out', type=Path, required=True)
    p.add_argument('--report', type=Path, required=True)
    a = p.parse_args()
    if a.out.exists() or a.report.exists():
        p.error('Choose fresh plot and report paths')
    result = plot(a.source,a.native,a.out)
    a.report.write_text(json.dumps(result, indent=2, allow_nan=False) + '\n')
    print(json.dumps(result))


if __name__ == '__main__':
    main()
