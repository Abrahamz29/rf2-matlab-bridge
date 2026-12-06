"""Run study.py with a binary16 search-direction inverse and double native target checks."""

import argparse
import ctypes as ct
import hashlib
from pathlib import Path
from time import perf_counter
from unittest.mock import patch

import study
from native_case import np


class PackedInverse:
    """Pack an already factorized, ordered native FD Jacobian, retaining both permutations."""

    def __init__(self, original, kernel, layouts):
        self.kernel = kernel
        self.row_order = np.argsort(original.perm_r).astype(np.int32)
        self.column_order = np.array(original.perm_c, dtype=np.int32, copy=True)
        self.n = len(self.column_order)
        lower, upper = original.L, original.U
        diagonal = upper.diagonal()
        if not np.all(np.isfinite(diagonal)) or np.any(diagonal == 0):
            raise ValueError("unusable anchor pivots")
        self.diagonal_inverse = np.ascontiguousarray(1.0 / diagonal)
        self.triangles = []
        self.active = None
        self.activations = []
        for matrix, normalize in ((lower, False), (upper, True)):
            columns = np.repeat(
                np.arange(self.n, dtype=np.int32), np.diff(matrix.indptr)
            )
            off_diagonal = matrix.indices != columns
            rows = np.ascontiguousarray(matrix.indices[off_diagonal], dtype=np.int32)
            counts = np.bincount(columns[off_diagonal], minlength=self.n)
            pointers = np.zeros(self.n + 1, dtype=np.int32)
            np.cumsum(counts, out=pointers[1:])
            if int(pointers[-1]) != len(rows):
                raise ValueError("triangular factors exceed 32-bit native offsets")
            values = matrix.data[off_diagonal]
            if normalize:
                values = values * self.diagonal_inverse[columns[off_diagonal]]
            with np.errstate(over="raise", invalid="raise"):
                packed = np.ascontiguousarray(values, dtype=np.float16)
            if not np.isfinite(packed).all():
                raise ValueError("anchor exceeds binary16 range")
            key = hashlib.sha256(pointers).digest(), hashlib.sha256(rows).digest()
            if key in layouts:
                previous_pointers, previous_rows = layouts[key]
                if not (
                    np.array_equal(previous_pointers, pointers)
                    and np.array_equal(previous_rows, rows)
                ):
                    raise ValueError("layout digest collision")
                pointers, rows = previous_pointers, previous_rows
            else:
                layouts[key] = (pointers, rows)
            self.triangles.append((pointers, rows, packed))
        self.own_bytes = (
            self.row_order.nbytes
            + self.column_order.nbytes
            + self.diagonal_inverse.nbytes
        )
        self.own_bytes += sum(data.nbytes for _, _, data in self.triangles)

    def solve(self, rhs):
        if self.active is None:
            start = perf_counter()
            self.active = [
                arr
                for p, i, data in self.triangles
                for arr in (p, i, data.astype(np.float32))
            ]
            self.activations.append(perf_counter() - start)
        x = np.ascontiguousarray(rhs[self.row_order], dtype=np.float64)
        self.kernel(
            self.n,
            *(a.ctypes.data for a in self.active),
            self.diagonal_inverse.ctypes.data,
            x.ctypes.data,
        )
        return x[self.column_order]


def run(args):
    dll = ct.CDLL(str(args.triangular.resolve(strict=True)))
    kernel = dll.triangular
    kernel.argtypes = [ct.c_uint32, *([ct.c_void_p] * 8)]
    kernel.restype = None
    layouts = {}
    bound = []
    ordinary_confirmation = study.confirm

    class PackedAnchor(study.AnchorInverse):
        def __init__(self, *values):
            super().__init__(*values)
            start = perf_counter()
            self.lu = PackedInverse(self.lu, kernel, layouts)
            bound.append(self.lu)
            self.metrics.update(
                packSeconds=perf_counter() - start,
                ownBytes=self.lu.own_bytes,
                layoutBytes=sum(p.nbytes + i.nbytes for p, i in layouts.values()),
                activationSeconds=self.lu.activations,
            )

    def confirm(*values):
        try:
            return ordinary_confirmation(*values)
        finally:
            # At most one expanded application window, rebuilt for each target.
            for inverse in bound:
                inverse.active = None

    with (
        patch.object(study, "AnchorInverse", PackedAnchor),
        patch.object(study, "confirm", confirm),
    ):
        result = study.main(args)
    result["triangularDllSha256"] = hashlib.sha256(
        args.triangular.read_bytes()
    ).hexdigest()
    return result


if __name__ == "__main__":
    import json

    parser = argparse.ArgumentParser(description=__doc__)
    for name in ("tgm", "inputs", "out", "dll", "triangular"):
        parser.add_argument("--" + name, type=Path, required=True)
    parser.add_argument("--base", required=True)
    parser.add_argument("--targets", nargs="+", required=True)
    parser.add_argument("--workers", type=int, default=6)
    args = parser.parse_args()
    args.out.write_text(
        json.dumps(run(args), indent=2, allow_nan=False) + "\n", encoding="utf-8"
    )
