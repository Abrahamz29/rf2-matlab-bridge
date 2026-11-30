"""Compare native prepared link rests with source cube-root variants.

Diagnostic only: alternate rounding agreement is not evidence of the exact
native pow implementation. No default preparation behavior is changed.
"""
from __future__ import annotations

import argparse
from collections import Counter
import hashlib
import json
import math
from pathlib import Path
import struct
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
from tyres.reconstruction import qsa_source_init
from tyres.reconstruction.tgm_input import load_tgm


def audit(capture: Path, tgm: Path, *, temperature: float = 348.15) -> dict:
    observed = json.loads((capture / 'observation.json').read_text())
    if observed['profile_bytes'] != 69 * 0x2d0:
        raise ValueError('Live prepared profile required')
    model = load_tgm(tgm).require_valid()
    if model.sha256 != observed['tgm_sha256']:
        raise ValueError('TGM identity mismatch')
    packet = (capture / 'post_bulk.bin').read_bytes()
    if hashlib.sha256(packet).hexdigest() != observed['raw_sha256']['post_bulk']:
        raise ValueError('Native packet digest mismatch')
    raw = packet[69 * 2 * 210 * 0xb0 + 0x30:]
    if len(raw) != 69 * 0x2d0:
        raise ValueError('Profile packet size')
    if hashlib.sha256(raw).hexdigest() != observed['profile_sha256']:
        raise ValueError('Native profile digest mismatch')
    contribution_counts = Counter()
    contribution_inputs = {}
    original_accumulate = qsa_source_init.accumulate_ply
    def counted_accumulate(profiles, profile, direction, *args, **kwargs):
        contribution_counts[(profile, direction)] += 1
        contribution_inputs.setdefault((profile, direction), []).append(args)
        return original_accumulate(profiles, profile, direction, *args, **kwargs)
    qsa_source_init.accumulate_ply = counted_accumulate
    try:
        prepared = qsa_source_init.initialize_source(model, temperature=temperature)
    finally:
        qsa_source_init.accumulate_ply = original_accumulate
    profiles = prepared['profiles']
    counts = Counter()
    ratio_counts = Counter()
    mismatching_ratios = Counter()
    volume_worst = None
    current_mismatch_by_contributions = Counter()
    current_mismatch_by_direction = Counter()
    current_mismatch_samples = []
    mismatches = []
    for node in range(69):
        for slot in range(4 if node < 68 else 1):
            other = node if slot == 0 else node + 1
            left, right = profiles[node].slots[slot], profiles[other].slots[(slot + 4) % 8]
            native_left = tuple(struct.unpack_from('<d', raw, node * 0x2d0 + 0x120 + slot * 0x38 + off)[0]
                                for off in (0, 8))
            native_right = tuple(struct.unpack_from('<d', raw, other * 0x2d0 + 0x120 + ((slot + 4) % 8) * 0x38 + off)[0]
                                 for off in (0, 8))
            for profile_index, direction, source_slot, observed_slot in (
                    (node, slot, left, native_left),
                    (other, (slot + 4) % 8, right, native_right)):
                for field, source_value, native_value in (
                        ('reference', source_slot.reference_volume_sum, observed_slot[0]),
                        ('current', source_slot.current_volume_sum, observed_slot[1])):
                    counts['volume_fields'] += 1
                    counts['volume_exact'] += struct.pack('<d', source_value) == struct.pack('<d', native_value)
                    counts[field + '_fields'] += 1
                    counts[field + '_exact'] += struct.pack('<d', source_value) == struct.pack('<d', native_value)
                    if field == 'current' and struct.pack('<d', source_value) != struct.pack('<d', native_value):
                        current_mismatch_by_contributions[contribution_counts[(profile_index, direction)]] += 1
                        current_mismatch_by_direction[direction] += 1
                        if len(current_mismatch_samples) < 20:
                            current_mismatch_samples.append(dict(profile=profile_index, direction=direction,
                                contributions=contribution_counts[(profile_index, direction)],
                                source=source_value, native=native_value,
                                inputs=contribution_inputs[(profile_index, direction)]))
                    error = abs(source_value - native_value)
                    if volume_worst is None or error > volume_worst['error']:
                        volume_worst = dict(profile=profile_index, slot=direction, field=field,
                                            source=source_value, native=native_value, error=error)
            denominator = left.reference_volume_sum + right.reference_volume_sum
            numerator = left.current_volume_sum + right.current_volume_sum
            ratio = numerator / denominator if denominator else 1.0
            native_denominator = native_left[0] + native_right[0]
            native_numerator = native_left[1] + native_right[1]
            native_ratio = native_numerator / native_denominator if native_denominator else 1.0
            ratio_counts[ratio.hex()] += 1
            base = left.rest_length
            native = struct.unpack_from('<d', raw, node * 0x2d0 + 0xf8 + slot * 0x38)[0]
            factor = math.pow(ratio, 1.0 / 3.0)
            candidates = {
                'pow': factor * base,
                'pow_native_ratio': math.pow(native_ratio, 1.0 / 3.0) * base,
                'pow_factor_ulp_up': math.nextafter(factor, math.inf) * base,
                'pow_factor_ulp_down': math.nextafter(factor, -math.inf) * base,
                'cbrt': math.cbrt(ratio) * base,
                'double_pow': ratio ** (1.0 / 3.0) * base,
                'log_exp': math.exp(math.log(ratio) / 3.0) * base,
            }
            for key, value in candidates.items():
                counts[key + '_exact'] += struct.pack('<d', value) == struct.pack('<d', native)
            counts['total'] += 1
            if candidates['pow'] != native:
                mismatching_ratios[ratio.hex()] += 1
                mismatches.append(dict(node=node, slot=slot, ratio=ratio,
                                       native_ratio=native_ratio, base=base,
                                       native=native, candidates=candidates))
    return dict(temperature_hex=temperature.hex(), counts=dict(counts), ratio_counts=dict(ratio_counts),
                mismatching_ratios=dict(mismatching_ratios), volume_worst=volume_worst,
                current_mismatch_by_contributions=dict(current_mismatch_by_contributions),
                current_mismatch_by_direction=dict(current_mismatch_by_direction),
                current_mismatch_samples=current_mismatch_samples,
                mismatch_count=len(mismatches),
                first_mismatches=mismatches[:5])


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('capture', type=Path)
    parser.add_argument('--tgm', type=Path, required=True)
    parser.add_argument('--temperature-hex', type=str)
    args = parser.parse_args()
    temperature = float.fromhex(args.temperature_hex) if args.temperature_hex else 348.15
    print(json.dumps(audit(args.capture, args.tgm, temperature=temperature), indent=2))


if __name__ == '__main__':
    main()
