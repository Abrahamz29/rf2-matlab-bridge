"""Use a bounded set of physical cores and SMT threads on Windows x64."""
from contextlib import contextmanager
import ctypes
import struct
import sys


def select_threads(core_masks, cores, workers):
    """Select one logical processor per core before selecting siblings."""
    masks = sorted((m for m in core_masks if m), key=lambda m: m & -m)
    if type(cores) is not int or not 1 <= cores <= len(masks):
        raise ValueError(f"physicalCores must be in 1..{len(masks)} for the available CPUs")
    preferred = masks[-cores:]
    if type(workers) is not int or workers < 1:
        raise ValueError("Worker count must be a positive integer")
    if sum(m.bit_count() for m in preferred) < workers:
        preferred = sorted(masks, key=int.bit_count, reverse=True)[:cores]
    masks = preferred
    first = [m & -m for m in masks]
    capacity = sum(m.bit_count() for m in masks)
    if workers > capacity:
        raise ValueError(f"The selected {cores} cores support at most {capacity} workers")
    selected = 0
    for mask in first[:workers]:
        selected |= mask
    for primary, mask in zip(first, masks, strict=True):
        siblings = mask ^ primary
        while siblings and selected.bit_count() < workers:
            bit = siblings & -siblings
            selected |= bit
            siblings ^= bit
    return selected


class WindowsCpuAffinity:
    def __init__(self):
        if sys.platform != "win32" or ctypes.sizeof(ctypes.c_void_p) != 8:
            raise ValueError("Physical core selection requires Windows x64")
        self.kernel = ctypes.WinDLL("kernel32", use_last_error=True)
        self.process = ctypes.c_void_p(-1)
        allowed, system = ctypes.c_size_t(), ctypes.c_size_t()
        if not self.kernel.GetProcessAffinityMask(self.process, ctypes.byref(allowed), ctypes.byref(system)):
            raise ctypes.WinError(ctypes.get_last_error())
        self.allowed = allowed.value
        if not self.allowed:
            raise ValueError("Physical core selection needs a single Windows processor group")

    def core_masks(self):
        # RelationProcessorCore returns one variable-length entry per core.
        size = ctypes.c_ulong()
        self.kernel.GetLogicalProcessorInformationEx(0, None, ctypes.byref(size))
        if not size.value:
            raise ctypes.WinError(ctypes.get_last_error())
        records = ctypes.create_string_buffer(size.value)
        if not self.kernel.GetLogicalProcessorInformationEx(0, records, ctypes.byref(size)):
            raise ctypes.WinError(ctypes.get_last_error())
        offset, masks = 0, []
        while offset < size.value:
            relation, length = struct.unpack_from("<II", records, offset)
            if relation != 0 or length < 48 or offset + length > size.value:
                raise ValueError("Invalid Windows processor topology")
            group_count, mask, group = struct.unpack_from("<HQH", records, offset + 30)
            if group_count != 1 or group != 0:
                raise ValueError("Physical core selection needs a single Windows processor group")
            if mask & self.allowed:
                masks.append(mask & self.allowed)
            offset += length
        return masks

    def set(self, mask):
        if not self.kernel.SetProcessAffinityMask(self.process, ctypes.c_size_t(mask)):
            raise ctypes.WinError(ctypes.get_last_error())


@contextmanager
def physical_core_budget(cores, workers):
    affinity = WindowsCpuAffinity()
    mask = select_threads(affinity.core_masks(), cores, workers)
    affinity.set(mask)
    try:
        yield dict(physicalCores=min(cores, workers), logicalProcessors=mask.bit_count(),
                   processorAffinityMask=hex(mask))
    finally:
        affinity.set(affinity.allowed)
