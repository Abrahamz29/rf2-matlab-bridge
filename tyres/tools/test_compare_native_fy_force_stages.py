"""Source-input gates for the two-capture Fy stage comparison."""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from compare_native_fy_force_stages import PROFILE_STRIDE, used_profile_fields_match


def test_profile_gate_ignores_runtime_pointer_but_rejects_force_coefficients():
    reference = bytearray(69 * PROFILE_STRIDE)
    same_fields = bytearray(reference)
    same_fields[0x30] = 0x7f  # Outside the fields consumed by this replay.
    assert used_profile_fields_match(reference, same_fields)

    changed_anchor = bytearray(reference)
    changed_anchor[0xc8] = 1
    assert not used_profile_fields_match(reference, changed_anchor)

    changed_link_damping = bytearray(reference)
    changed_link_damping[PROFILE_STRIDE + 0xf8 + 0x20] = 1
    assert not used_profile_fields_match(reference, changed_link_damping)

    changed_link_branch = bytearray(reference)
    changed_link_branch[0xf8 + 0x18] = 1
    assert not used_profile_fields_match(reference, changed_link_branch)
