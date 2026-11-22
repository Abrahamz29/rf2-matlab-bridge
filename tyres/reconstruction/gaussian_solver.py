"""Binary64 row solver reconstructed from ModMode FUN_140ab09e0.

Evidence: output/reconstruction/modmode-runtime/0x140ab09e0.c and helpers
0x1400e13d0.c, 0x1400e14c0.c, 0x1400e15d0.c. No inverse or tolerance.
"""
from dataclasses import dataclass
import math


@dataclass(frozen=True)
class GaussianResult:
    status: int
    solution: tuple | None
    augmented: tuple
    pivot_rows: tuple


def solve_augmented(augmented):
    """Solve copied n*(n+1) rows; retain the native partially modified matrix.

    Unlike native raw pointers, this wrapper rejects malformed/nonfinite input.
    Arithmetic uses separate binary64 multiplication and addition, not FMA.
    Exact zero pivot returns -1 with the partial matrix and no solution.
    """
    rows = [list(map(float, row)) for row in augmented]
    n = len(rows)
    if any(len(row) != n + 1 for row in rows):
        raise ValueError('Expected n rows with n+1 entries')
    if any(not math.isfinite(x) for row in rows for x in row):
        raise ValueError('Finite input entries required')
    pivots = []
    def result(status):
        return GaussianResult(status, tuple(row[n] for row in rows) if status == 0 else None,
                              tuple(tuple(row) for row in rows), tuple(pivots))
    for k in range(n):
        best = k
        magnitude = abs(rows[k][k])
        for j in range(k + 1, n):
            candidate = abs(rows[j][k])
            if candidate > magnitude:
                best, magnitude = j, candidate
        pivots.append(best)
        if best != k:
            # Helper swaps only the active tail, never complete row pointers.
            for c in range(k, n + 1):
                rows[k][c], rows[best][c] = rows[best][c], rows[k][c]
        pivot = rows[k][k]
        if pivot == 0.0:
            return result(-1)
        reciprocal = 1.0 / pivot
        for c in range(k + 1, n + 1):
            rows[k][c] = rows[k][c] * reciprocal
        for j in range(k + 1, n):
            factor = -rows[j][k]
            for c in range(k + 1, n + 1):
                product = rows[k][c] * factor
                rows[j][c] = product + rows[j][c]
    for k in range(n - 2, -1, -1):
        for j in range(k + 1, n):
            product = rows[j][n] * rows[k][j]
            rows[k][n] = rows[k][n] - product
    return result(0)
