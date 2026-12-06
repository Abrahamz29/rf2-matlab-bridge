"""Share read-only mesh coefficients between resident tests of one Patch grid."""

from tyres.reconstruction.native_bulk_batch import NativeBulkBatch


_STATIC_FIELDS = ("indices", "reference", "scales", "maps", "ends", "cells", "count", "groups")


class CachedPatchBulkBatch(NativeBulkBatch):
    """Keep initial rotation records separate from each test's mutable records."""

    def __init__(self, path, cache):
        super().__init__(path)
        self._cache = cache

    def _pack(self, groups, count):
        key = (id(groups), count)
        cached = self._cache.get(key)
        if cached is None:
            super()._pack(groups, count)
            arrays = {name: getattr(self, name) for name in _STATIC_FIELDS}
            self._cache[key] = (arrays, type(self.records).from_buffer_copy(self.records))
            if len(self._cache) > 3:
                self._cache.popitem(last=False)
            return

        arrays, initial_records = cached
        # The retained groups keep the object ID valid and the arrays alive.
        # The native solver can refresh rotations only in the per-test copy.
        for name, value in arrays.items():
            setattr(self, name, value)
        self.records = type(initial_records).from_buffer_copy(initial_records)
        self._cache.move_to_end(key)
