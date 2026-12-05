"""Pure Sport225 diagnostic Lookup/Patch binary transport.

This module checks shape, IEEE singleton NaN bits, CRCs and the encoded TGM
roundtrip. Its caller owns all model and sample provenance checks.
"""
from __future__ import annotations

import hashlib
import json
import math
from pathlib import Path
import re
import struct
import sys

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT), str(ROOT / 'tyres/tools')]
from tgm_container_schema import checksum, native_bytes, patch_checksum
from tgm_container_writer import PATCH_NAMES, PatchCase, lookup_section, patch_section
from tgm_lookup_extract import parse_sections, decode_lookup_v2, decode_star85, split_assignment

NODES = 49
CASE_COUNT = 11


def sha(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def _validate_payloads(lookup: bytes, cases: list[PatchCase]) -> None:
    if len(lookup) != 220 * 8 or [case.name for case in cases] != list(PATCH_NAMES):
        raise ValueError('One 220-word Lookup and eleven ordered Patch cases required')
    words = struct.unpack('<220d', lookup)
    bad = [i for i, value in enumerate(words) if not math.isfinite(value)]
    if bad != [9, 10, 11] or any(struct.unpack_from('<Q', lookup, i * 8)[0] !=
            0xfff8000000000000 for i in bad):
        raise ValueError('Expected only the three evidenced singleton negative quiet NaNs')
    for case in cases:
        if (len(case.r), len(case.d)) != (128, NODES * 12 * 13 * 4) or \
                not all(map(math.isfinite, struct.unpack('<16d', case.r))) or \
                not all(map(math.isfinite, struct.unpack('<7644f', case.d))):
            raise ValueError(f'Finite, full-shape R/D required for {case.name}')


def render_container(base_text: str, lookup: bytes, cases: list[PatchCase],
                     *, deflection_step: float) -> tuple[str, dict]:
    """Pure transport boundary; data origins are verified by the caller."""
    _validate_payloads(lookup, cases)
    if not math.isfinite(deflection_step) or deflection_step <= 0.:
        raise ValueError('Positive finite shared deflection spacing required')
    # Keep QSA/material/node/realtime text. Replace every old binary section,
    # including the legacy LookupData present in the input Sport225 fixture.
    body = []
    keep = True
    for line in base_text.splitlines():
        match = re.match(r'^\s*\[([^]]+)\]', line)
        if match:
            keep = match[1] not in ('LookupData', 'LookupV2', 'PatchV1')
        if keep:
            body.append(line)
    # Keep the author's gMa signature on the first line. Diagnostic comments
    # must not move that format marker away from its original file position.
    comments = ('// Diagnostic singleton source data; nonfinite volume headers.\n'
                '// Not a finite production tyre or a runtime validation.\n')
    prefix = (body[0] + '\n' + comments + '\n'.join(body[1:]).rstrip()
              if body and body[0].startswith('//[[gMa') else
              comments + '\n'.join(body).rstrip())
    text = (prefix + '\n\n' +
            lookup_section(lookup, nodes=NODES, axis_counts=(1, 1, 1)) +
            patch_section(cases, nodes=NODES, deflection_step=deflection_step))
    sections = parse_sections(text)
    if 'LookupData' in sections or 'LookupV2' not in sections or 'PatchV1' not in sections:
        raise ValueError('Binary section replacement failed')
    decoded = decode_lookup_v2(sections['LookupV2'])
    if native_bytes(decoded['payload']) != lookup or decoded['checksum'] != checksum(lookup):
        raise ValueError('Lookup word/NaN/checksum roundtrip failed')
    current = None
    streams = {}
    for line in sections['PatchV1']:
        if line.strip().endswith(':') and '=' not in line:
            current = line.strip()[:-1]
            if current in streams:
                raise ValueError('Duplicate serialized Patch case')
            streams[current] = dict(R='', D='', C=None)
        elif current is not None:
            key, value = split_assignment(line)
            if key in ('R', 'D'):
                streams[current][key] += value
            elif key == 'C':
                streams[current][key] = value
    if list(streams) != list(PATCH_NAMES):
        raise ValueError('Serialized Patch case order differs')
    checks = []
    for case in cases:
        row = streams[case.name]
        r = native_bytes(decode_star85(row['R']))
        d = native_bytes(decode_star85(row['D']))
        expected = f'({patch_checksum(r)},{patch_checksum(d)})'
        if r != case.r or d != case.d or row['C'] != expected:
            raise ValueError(f'{case.name} R/D word/checksum roundtrip failed')
        checks.append(dict(name=case.name, r_checksum=patch_checksum(r),
                           d_checksum=patch_checksum(d), exact=True))
    return text, dict(lookup_bytes=len(lookup), lookup_checksum=checksum(lookup),
                      lookup_payload_exact=True, nan_bits_preserved=True,
                      patch_cases=checks, all_patch_payloads_exact=True)


def write_bundle(out: Path, *, base_text: str, lookup: bytes,
                 cases: list[PatchCase], deflection_step: float,
                 fixture_only: bool, lineage: dict) -> dict:
    text, roundtrip = render_container(base_text, lookup, cases,
                                       deflection_step=deflection_step)
    if out.exists():
        raise FileExistsError('Fresh bundle output directory required')
    out.mkdir(parents=True)
    payloads = {
        'lookup': ('lookup.f64le', lookup),
        'patch_r': ('patch-r11x16.f64le', b''.join(case.r for case in cases)),
        'patch_d': ('patch-d11x49x12x13.f32le', b''.join(case.d for case in cases)),
        'tgm': ('Sport225_SourceSingleton_DIAGNOSTIC.tgm', text.encode('utf-8')),
    }
    files = {}
    for key, (filename, payload) in payloads.items():
        (out / filename).write_bytes(payload)
        files[key] = dict(filename=filename, sha256=hashlib.sha256(payload).hexdigest(),
                          bytes=len(payload))
    meta = dict(schema=1, kind='sport225_source_diagnostic_bundle',
                diagnostic_only=True, suitable_for_runtime=False,
                fixture_only=fixture_only, source_cases_complete=not fixture_only,
                profile_nodes=NODES, case_count=CASE_COUNT,
                case_names=list(PATCH_NAMES), grid_axis_counts=[1, 1, 1],
                lookup_records=1, lookup_words_per_record=220, lookup_word_count=220,
                nonfinite_lookup_indices=[9, 10, 11],
                nonfinite_binary64_bits='0xfff8000000000000',
                deflection_step_m=deflection_step, files=files,
                data_origin=lineage, container_roundtrip=roundtrip,
                exporter_sha256=sha(Path(__file__)),
                loaded_local_source_sha256={
                    'tyres/tools/tgm_container_writer.py': sha(ROOT / 'tyres/tools/tgm_container_writer.py'),
                    'tyres/tools/tgm_container_schema.py': sha(ROOT / 'tyres/tools/tgm_container_schema.py'),
                    'tyres/tools/tgm_lookup_extract.py': sha(ROOT / 'tyres/tools/tgm_lookup_extract.py')})
    (out / 'manifest.json').write_text(json.dumps(meta, indent=2, allow_nan=False) + '\n')
    return meta
