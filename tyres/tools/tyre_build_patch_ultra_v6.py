"""Write confirmed Ultra-Fast Patch states in the ordinary, resumable V6 format."""

from concurrent.futures import ThreadPoolExecutor, wait
import ctypes as ct
import math
import os
from threading import BoundedSemaphore, Lock
import zlib

from tyres.tools.tyre_build_patch_terminal import FastPatchIO


# Approximately 200 KiB of binary64 rotations per task. The boundaries stay
# independent of worker count, so scheduling cannot change the compressed SHA.
_CELLS_PER_MEMBER = 280
_MAX_WORKERS = 12
_V6_MAX_COMPRESSED_BYTES = 30_000_000  # patch_contact_checkpoint_v6.load


class _RotationWriter(FastPatchIO):
    """Use the existing state, control and manifest writer with smaller rotation members."""

    def __init__(self, fast_io, pool, lanes, *, split=True):
        self._ordinary = fast_io
        self._pool = pool
        self._lanes = lanes
        self._split = split

    def _write_state(self, path, state, steps, provenance):
        super()._write_state(path, state, steps, provenance)
        if self._split and path.stat().st_size > _V6_MAX_COMPRESSED_BYTES:
            # Additional member headers must not invalidate a previously
            # loadable V6 near the size limit. This path is still private.
            path.unlink()
            fallback = _RotationWriter(self._ordinary, self._pool, self._lanes, split=False)
            fallback._write_state(path, state, steps, provenance)

    def _array_member(self, data, offset, shape):
        if not self._split or len(shape) != 3 or shape[0] <= _CELLS_PER_MEMBER:
            with self._lanes:
                return self._ordinary._array_member(data, offset, shape)
        if offset < 0 or any(n <= 0 for n in shape) or 8 * (offset + math.prod(shape)) > len(data):
            raise ValueError("Incomplete packed Patch rotations")

        cells, tetrahedra, components = shape
        futures = []
        try:
            for start in range(0, cells, _CELLS_PER_MEMBER):
                count = min(_CELLS_PER_MEMBER, cells - start)
                futures.append(self._pool.submit(self._rotation_member, data,
                    offset + start * tetrahedra * components, (count, tetrahedra, components),
                    start == 0, start + count == cells))
            return b"".join(future.result() for future in futures)
        finally:
            # On an encoder error, finish or cancel all tasks borrowing this
            # group's owned buffer before handing the error to the publisher.
            for future in futures:
                future.cancel()
            wait(futures)

    def _rotation_member(self, data, offset, shape, first, last):
        with self._lanes:
            count = math.prod(shape)
            address = ct.cast(ct.c_char_p(data), ct.c_void_p).value + 8 * offset
            output = ct.create_string_buffer(32 * count + 2)
            dims = (ct.c_size_t * len(shape))(*shape)
            used = self._ordinary.dll.rf2_qsa_json_array(address, count, dims, len(shape), output, len(output))
            if used < 0:
                raise ValueError("Nonfinite or incomplete confirmed Patch rotations")
            # Concatenation reconstructs one JSON array. Only the outermost
            # brackets change at a split. The existing encoder emits every cell.
            if not first:
                output[0] = b","
            if not last:
                used -= 1
            # Shortest-round-trip rotation numbers are dominated by decimal
            # digits. Huffman coding avoids searching for long repeated strings.
            # wbits=31 emits a gzip member with a zero timestamp and its CRC32.
            compressor = zlib.compressobj(3, zlib.DEFLATED, 31, 9, zlib.Z_HUFFMAN_ONLY)
            return compressor.compress(memoryview(output).cast("B")[:used]) + compressor.flush()


class UltraV6Writer:
    """Hold the rotation pool for one Ultra-Fast job and share its lane budget with ordinary arrays."""

    def __init__(self, fast_io, *, workers):
        if type(workers) is not int or workers < 1:
            raise ValueError("A positive integer V6 compression worker budget is required")
        available = getattr(os, "process_cpu_count", os.cpu_count)() or 1
        self.workers = min(workers, available, _MAX_WORKERS)
        self._ordinary = fast_io
        self._pool = ThreadPoolExecutor(max_workers=self.workers, thread_name_prefix="qsa-v6")
        self._publication = Lock()
        self._closed = False

    def __enter__(self):
        return self

    def __exit__(self, exc_type, exc_value, traceback):
        with self._publication:
            self._closed = True
            self._pool.shutdown(wait=True, cancel_futures=True)

    def save(self, folder, progress, provenance, *, workers=None):
        """Use at most the foreground lanes currently available to this publication."""
        if workers is None:
            workers = self.workers
        if type(workers) is not int or not 1 <= workers <= self.workers:
            raise ValueError(f"V6 publication workers must be an integer in 1..{self.workers}")
        with self._publication:
            if self._closed:
                raise ValueError("The Ultra-Fast V6 writer is closed")
            writer = _RotationWriter(self._ordinary, self._pool, BoundedSemaphore(workers))
            writer.save(folder, progress, provenance)
