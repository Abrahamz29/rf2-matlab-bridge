"""Scoped read-only QSA snapshot through the statically proven tTool UI path.

Never scans memory or invokes target functions. Requires the exact 69-node R1
or 49-node Sport TGM profile before reading the state vector. Run only with
the verified idle tTool.
"""
import argparse
import ctypes
from ctypes import wintypes as w
import hashlib
import json
import math
from pathlib import Path
import re
import struct

from capture_rf2_loaded_text import MODULEENTRY32W

EXPECTED_SOURCE = '0a4ef600332836a269c0ccdb2a293f018bc3d9ed3d3e48ac07584edb4e938460'
SUPPORTED_NODE_COUNTS = (49, 69)


def tgm_profile(path):
    raw = path.read_bytes()
    text = raw.decode('utf-8-sig')
    rows = []
    for match in re.finditer(r'^\s*Geometry\s*=\s*\(([^)]+)\)', text, re.M | re.I):
        row = tuple(float(x.strip()) for x in match[1].split(','))
        if len(row) != 3 or not all(map(math.isfinite, row)):
            raise ValueError('Invalid TGM geometry')
        rows.append(row)
    if len(rows) not in SUPPORTED_NODE_COUNTS:
        raise ValueError('This scoped capture requires 49 or 69 TGM nodes')
    return raw, rows


def selected_bulk_indices(nodes, sections):
    """Choose the same first/middle/last cell locations for either profile."""
    middle = (nodes - 1) // 2
    return (0, middle, (sections - 1) * (nodes - 1) + middle)


def capture(pid, tgm, *, runtime_contacts=False, runtime_patch_tables=False, runtime_friction_cache=False, runtime_thermal=False, runtime_sector_thermal=False):
    if (runtime_patch_tables or runtime_friction_cache or runtime_thermal or runtime_sector_thermal) and not runtime_contacts:
        raise ValueError('Optional runtime inputs require runtime contacts')
    raw_tgm, expected = tgm_profile(tgm)
    expected_nodes = len(expected)
    if expected_nodes == 49 and runtime_contacts:
        raise ValueError('Sport runtime contact layout is not yet validated')
    k = ctypes.WinDLL('kernel32', use_last_error=True)
    k.CreateToolhelp32Snapshot.argtypes = [w.DWORD, w.DWORD]
    k.CreateToolhelp32Snapshot.restype = w.HANDLE
    k.Module32FirstW.argtypes = [w.HANDLE, ctypes.POINTER(MODULEENTRY32W)]
    k.Module32NextW.argtypes = k.Module32FirstW.argtypes
    k.CloseHandle.argtypes = [w.HANDLE]
    snap = k.CreateToolhelp32Snapshot(0x18, pid)
    if snap == ctypes.c_void_p(-1).value:
        raise ctypes.WinError(ctypes.get_last_error())
    item = MODULEENTRY32W()
    item.dwSize = ctypes.sizeof(item)
    matches = []
    try:
        ok = k.Module32FirstW(snap, ctypes.byref(item))
        while ok:
            if item.szModule.lower() == 'rfactor2 mod mode.exe':
                matches.append((Path(item.szExePath), ctypes.cast(item.modBaseAddr, ctypes.c_void_p).value, item.modBaseSize))
            ok = k.Module32NextW(snap, ctypes.byref(item))
    finally:
        k.CloseHandle(snap)
    if len(matches) != 1:
        raise ValueError('Expected exactly one Mod Mode module')
    source, base, image_size = matches[0]
    original = source.read_bytes()
    digest = hashlib.sha256(original).hexdigest()
    if digest != EXPECTED_SOURCE:
        raise ValueError('Source binary differs from the analyzed version')
    if image_size <= 0x169db78:
        raise ValueError('Module does not contain the proven UI global')
    k.OpenProcess.argtypes = [w.DWORD, w.BOOL, w.DWORD]
    k.OpenProcess.restype = w.HANDLE
    k.ReadProcessMemory.argtypes = [w.HANDLE, ctypes.c_void_p, ctypes.c_void_p, ctypes.c_size_t, ctypes.POINTER(ctypes.c_size_t)]
    h = k.OpenProcess(0x410, False, pid)
    if not h:
        raise ctypes.WinError(ctypes.get_last_error())
    reads = []
    total_read = 0

    def read(address, size, label):
        nonlocal total_read
        if not 0x10000 <= address < 0x7fffffffffff or not 0 < size <= 4_000_000:
            raise ValueError('Invalid bounded read')
        if total_read + size > 8_000_000:
            raise ValueError('Snapshot read budget exceeded')
        buf = ctypes.create_string_buffer(size)
        count = ctypes.c_size_t()
        if not k.ReadProcessMemory(h, address, buf, size, ctypes.byref(count)):
            raise ctypes.WinError(ctypes.get_last_error())
        if count.value != size:
            raise RuntimeError('Partial read')
        reads.append(dict(address=hex(address), bytes=size, purpose=label))
        total_read += size
        return buf.raw

    def u64(address, label):
        return struct.unpack('<Q', read(address, 8, label))[0]

    def vector(address, stride, maximum, label):
        begin, end = struct.unpack('<QQ', read(address, 16, label))
        if begin > end or (end-begin) % stride or (end-begin)//stride > maximum:
            raise ValueError('Invalid bounded vector: '+label)
        if begin % 8 or end % 8:
            raise ValueError('Unaligned vector')
        return begin, (end-begin)//stride

    def string(address):
        data = read(address, 32, 'UI name string')
        length, capacity = struct.unpack_from('<QQ', data, 16)
        if length > 128 or length > capacity:
            raise ValueError('UI name exceeds scope')
        chars = data[:length] if capacity <= 15 else read(struct.unpack_from('<Q', data)[0], length+1, 'UI name characters')[:length]
        return chars.decode('ascii')

    try:
        manager = u64(base+0x169db70, 'proven UI manager global')
        bars, count = vector(manager+0x30, 8, 32, 'bar vector bounds')
        selected = []
        for i in range(count):
            bar = u64(bars+8*i, 'bar pointer')
            if bar and string(bar) == 'TireToolBar':
                selected.append(bar)
        if len(selected) != 1:
            raise ValueError('Expected unique TireToolBar')
        visited = set()
        leaves = []

        def visit(node, depth=0):
            if depth > 8 or node in visited or len(visited) >= 512:
                raise ValueError('UI tree exceeds static scope')
            visited.add(node)
            vtable = u64(node, 'UI item vtable')
            if vtable == base+0x1005338:
                children, n = vector(node+0x80, 8, 256, 'group children bounds')
                for j in range(n):
                    child = u64(children+8*j, 'group child pointer')
                    if child:
                        visit(child, depth+1)
            elif vtable == base+0x1006568:
                if string(node+8) == 'Load File':
                    leaves.append(node)
            else:
                raise ValueError('Unrecognized UI item vtable')

        visit(selected[0]+0xc0)
        if len(leaves) != 1:
            raise ValueError('Expected unique Load File control')
        leaf = leaves[0]
        if struct.unpack('<I', read(leaf+0x80, 4, 'button type'))[0] != 0xfff6:
            raise ValueError('Unexpected button type')
        if u64(leaf+0xc0, 'Load File callback') != base+0x7e7520:
            raise ValueError('Unexpected Load File callback')
        controller = u64(leaf+0xa0, 'tTool controller userdata')
        if u64(controller, 'controller vtable') != base+0xf9ba58:
            raise ValueError('Unexpected controller vtable')
        qsa = controller+0x16a8
        def realtime_controller():
            pending=read(controller+9,1,'pending single timestep')[0]
            mode=struct.unpack('<i',read(controller+0xc,4,'realtime test mode'))[0]
            multiplier,rate,elapsed=struct.unpack('<3d',read(controller+0x40,24,'realtime time multiplier/sample rate/accumulator'))
            if pending or not all(map(math.isfinite,(multiplier,rate,elapsed))) or rate<=0:
                raise ValueError('Pending single step or invalid realtime time controls')
            return dict(pending_single_step=pending,test_mode=mode,time_multiplier=multiplier,
                        sample_rate=rate,elapsed_accumulator=elapsed,single_step_dt=1./rate,
                        single_step_dt_scope='7dc350 normal mode test_mode<=-2; TimeMult does not scale SingleTimestep')
        realtime_before=realtime_controller()
        ui_flags = {hex(o):read(controller+o,1,'controller idle flag')[0] for o in (8,0x23a4)}
        ui_flags['0x16a0'] = struct.unpack('<I',read(controller+0x16a0,4,'QSA iterations per frame'))[0]
        if any(ui_flags.values()):
            raise ValueError('Run Physics or Run Automated is enabled')
        profiles, nodes = vector(qsa+0x100, 0x2d0, expected_nodes, 'QSA profile bounds')
        from rf2_automatic_history_snapshot import read_automatic_history
        automatic_before=read_automatic_history(read,module_base=base,image_size=image_size,controller=controller)
        layers, sections = struct.unpack('<II', read(qsa+0x118, 8, 'QSA dimensions'))
        if nodes != expected_nodes or layers != 2 or not 3 <= sections <= 256 or (nodes == 49 and sections != 122):
            raise ValueError('Unexpected QSA dimensions')
        profile = []
        for i in range(nodes):
            address = profiles+i*0x2d0
            outer = struct.unpack('<3d', read(address, 24, 'outer profile geometry'))
            if outer != expected[i]:
                raise ValueError(f'TGM profile mismatch at node {i}; no state data read')
            profile.append(dict(outer=outer))
        # Only after every node matches: read the requested tyre fields.
        runtime_snapshot = None
        if runtime_contacts:
            from rf2_runtime_contact_snapshot import read_runtime_contacts
            runtime_snapshot = read_runtime_contacts(read,controller+0x1f8,include_patch_tables=runtime_patch_tables,
                                                    include_friction_cache=runtime_friction_cache,include_thermal=runtime_thermal,
                                                    include_sector_thermal=runtime_sector_thermal)
            if runtime_sector_thermal:
                if 0x1645b50+71*0x30+16>image_size:
                    raise ValueError('Proven circumferential table outside loaded image')
                centers=tuple(struct.unpack('<2d',read(base+0x1645b50+i*0x30,16,
                              'proven static circumferential center sin cosine')) for i in range(72))
                if not all(math.isfinite(v) for row in centers for v in row):
                    raise ValueError('Nonfinite native circumferential center')
                runtime_snapshot['sector_thermal_inputs']['circumferential_center_pairs']=centers
        for i in range(nodes):
            address = profiles+i*0x2d0
            profile[i]['inner'] = struct.unpack('<2d', read(address+0xe8, 16, 'inner profile geometry'))
            profile[i]['c0_c8'] = struct.unpack('<2d', read(address+0xc0, 16, 'profile weights c0 c8'))
            profile[i]['plane_stiffness_2c8'] = struct.unpack('<d', read(address+0x2c8, 8, 'profile plane penalty stiffness'))[0]
            slots = []
            for slot in range(8):
                link = address+0xf8+slot*0x38
                first = struct.unpack('<3d',read(link,24,'link rest tension compression'))
                flag = read(link+0x18,1,'link equal stiffness flag')[0]
                last = struct.unpack('<3d',read(link+0x20,24,'link damping density accumulators'))
                slots.append(dict(rest=first[0],kt=first[1],kc=first[2],equal_flag=flag,damping=last[0],raw28=last[1],raw30=last[2]))
            profile[i]['link_slots'] = slots
        states, nstates = vector(qsa+0x150, 0xb0, nodes*2*256, 'QSA state vector bounds')
        if nstates != nodes*layers*sections:
            raise ValueError('State vector does not match dimensions')
        settings_offsets = (8,0x10,0x18,0x28,0x38,0x48,0x50,0x58,0x60,0x68,
                            0x70,0x78,0x80,0x88,0x90,0x98,0xa0,0xb0,0xb8,0xc0,
                            0xc8,0xd0,0xd8,0xe0,0xe8,0xf0,0x120,0x128,0x130,0x138,0x140,0x268)
        settings = {hex(o):struct.unpack('<d',read(qsa+o,8,'QSA scalar '+hex(o)))[0] for o in settings_offsets}
        settings_bytes = {hex(o):read(qsa+o,1,'QSA flag '+hex(o))[0] for o in (0,0x20,0x40,0xf8)}
        step_counter = struct.unpack('<I',read(qsa+4,4,'QSA step counter'))[0]
        bulk, nbulk = vector(qsa+0x168,0xbf8,256*(nodes-1),'bulk cell vector bounds')
        if nbulk != sections*(layers-1)*(nodes-1):
            raise ValueError('Bulk cell vector dimension mismatch')
        selected_bulk = []
        for index in selected_bulk_indices(nodes, sections):
            data = read(bulk+index*0xbf8,0xbf8,'selected bulk cell '+str(index))
            pointers = struct.unpack_from('<8Q',data)
            if any(p < states or p >= states+nstates*0xb0 or (p-states)%0xb0 for p in pointers):
                raise ValueError('Bulk node pointer outside validated state vector')
            records = [struct.unpack_from('<35d',data,0x108+j*0x118) for j in range(10)]
            selected_bulk.append(dict(index=index,state_indices=[(p-states)//0xb0 for p in pointers],reference_positions=struct.unpack_from('<24d',data,0x40),thermal_scale=struct.unpack_from('<d',data,0x100)[0],tetra_records35=records))
        result_states = []
        for i in range(nstates):
            address = states+i*0xb0
            data = struct.unpack('<10d', read(address, 0x50, 'state force velocity position mass'))
            raw90 = read(address+0x90, 8, 'state contact field raw90')
            history = struct.unpack('<3d',read(address+0x98,24,'state previous force history'))
            result_states.append(dict(force=data[:3], velocity=data[3:6], position=data[6:9], mass=data[9], raw90=raw90.hex(), contact90=struct.unpack('<d',raw90)[0], previous_force=history))
        total_mass = struct.unpack('<d', read(qsa+0xa88, 8, 'TotalMass'))[0]
        ring_mass = struct.unpack('<d', read(qsa+0xaa8, 8, 'RingMass'))[0]
        if u64(leaf+0xa0, 'controller revalidation') != controller or vector(qsa+0x150,0xb0,nodes*2*256,'state bounds revalidation') != (states,nstates):
            raise RuntimeError('Object changed during capture')
        if any(read(controller+o,1,'idle flag revalidation')[0] for o in (8,0x23a4)):
            raise RuntimeError('Physics or automated analysis started during capture')
        if struct.unpack('<I',read(controller+0x16a0,4,'QSA iterations per frame revalidation'))[0]:
            raise RuntimeError('QSA iterations started during capture')
        automatic_after=read_automatic_history(read,module_base=base,image_size=image_size,controller=controller)
        if automatic_before['adaptive_history']!=automatic_after['adaptive_history']:
            raise ValueError('Automatic adaptive history changed during capture')
        realtime_after=realtime_controller()
        if realtime_before!=realtime_after:
            raise ValueError('Realtime controls changed during capture')
    finally:
        k.CloseHandle(h)
    if hashlib.sha256(source.read_bytes()).hexdigest() != digest:
        raise RuntimeError('Source changed during capture')
    result = dict(pid=pid, source=str(source), source_sha256=digest, loaded_image_base=hex(base), controller=hex(controller), qsa=hex(qsa), tgm=str(tgm.resolve()), tgm_sha256=hashlib.sha256(raw_tgm).hexdigest(), layers=layers, sections=sections, nodes=nodes, total_mass=total_mass, ring_mass=ring_mass, profile=profile, states=result_states, settings_f64=settings, settings_u8=settings_bytes, step_counter=step_counter, ui_flags=ui_flags, selected_bulk=selected_bulk, reads=reads, method='ReadProcessMemory only; static UI chain; exact profile gate', limitations=['Process not suspended; no atomic snapshot guarantee', 'Idle flags checked before and after; transitions between checks remain possible; UI getters may recompute force arrays while idle', 'Field90 remains raw as well as decoded; no interpretation added'])
    result['automatic_scheduler']={'before':automatic_before,'after':automatic_after,
        'adaptive_history_stable':True,'display_counter_stable':automatic_before['display_counter']==automatic_after['display_counter'],
        'note':'Display counter may advance while integration is idle; before/after explicitly retained; MXCSR not captured'}
    result['realtime_controller']=realtime_before
    if runtime_snapshot is not None: result['runtime_contacts'] = runtime_snapshot
    return result


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument('--pid', required=True, type=int)
    ap.add_argument('--tgm', required=True, type=Path)
    ap.add_argument('--out', required=True, type=Path)
    ap.add_argument('--runtime-contacts', action='store_true', help='Also capture bounded named runtime contact geometry after source/profile gates')
    ap.add_argument('--runtime-patch-tables', action='store_true', help='Opt in to seven bounded 1716-float patch tables; requires --runtime-contacts')
    ap.add_argument('--runtime-friction-cache', action='store_true', help='Opt in to bounded terrain/cache/friction inputs; requires --runtime-contacts')
    ap.add_argument('--runtime-thermal', action='store_true', help='Opt in to named contact/material thermal inputs; requires --runtime-contacts')
    ap.add_argument('--runtime-sector-thermal', action='store_true', help='Opt in to bounded 72x9 thermal grid, nine materials and prepared gas Cp/volume tables; requires --runtime-contacts')
    args = ap.parse_args()
    if args.out.exists():
        raise FileExistsError('Choose a new output directory')
    result = capture(args.pid, args.tgm, runtime_contacts=args.runtime_contacts, runtime_patch_tables=args.runtime_patch_tables,
                     runtime_friction_cache=args.runtime_friction_cache,runtime_thermal=args.runtime_thermal,
                     runtime_sector_thermal=args.runtime_sector_thermal)
    payload = json.dumps(result, indent=2, allow_nan=False)
    args.out.mkdir(parents=True, exist_ok=False)
    (args.out/'qsa-snapshot.json').write_text(payload, encoding='utf-8')
    print(json.dumps({k:result[k] for k in ('pid','qsa','nodes','layers','sections','total_mass','ring_mass')}))


if __name__ == '__main__':
    main()
