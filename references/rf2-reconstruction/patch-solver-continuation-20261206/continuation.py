"""Research Fourier/contact preconditioner and target-equation Newton–GMRES."""

from native_case import np, NativeCase
from time import perf_counter
from scipy.sparse.linalg import LinearOperator, gmres
from scipy.linalg.lapack import zgbtrf, zgbtrs
from scipy.linalg import lu_factor, lu_solve


class ContactRing:
    """Approximate inverse, never a target force. Local banded Fourier modes plus exact active contact spring."""

    def __init__(self, m, guess):
        self.S, self.N, self.L = m.S, m.N, m.L
        self.n = self.N * self.L * 3
        self.width = 3 * self.L
        self.bw = 2 * self.width - 1

        n_axes = int(m.a["normal"][0] != 0) + 2 * int(np.any(m.a["normal"][1:] != 0))
        estimate = (
            self.S * self.n * (2 * self.bw + 1) * 24
            + (self.S // 2 + 1) * self.n * (3 * self.bw + 1) * 16
            + self.S * (self.N * n_axes) ** 2 * 24
        )
        if self.L != 2 or self.S < 6 or estimate > 512 * 1024**2:
            raise ValueError(
                "two-layer Fourier topology or estimated Fourier array budget exceeded"
            )
        theta = np.arange(self.S) * (2 * np.pi / self.S)
        self.cs = np.cos(theta)
        self.sn = np.sin(theta)
        self.cos = self.cs[:, None, None]
        self.sin = self.sn[:, None, None]
        # Median in cylindrical coordinates is insensitive to the small, localized contact region.
        upper = np.median(self.local(guess), axis=0)
        ring = self.global_(np.tile(upper, (self.S, 1)))
        free = NativeCase(
            dict(
                m.a,
                plane_k=np.zeros_like(m.a["plane_k"]),
                loads=np.array(
                    [*m.c.loads[:2], 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0]
                ),
            ),
            workers=m.workers,
        )
        self.free_calls = 0
        try:
            ref = free.force(ring)
            ids = np.arange(self.n)
            h = 2 * np.sqrt(np.finfo(float).eps) * np.max(abs(ring))
            st = np.zeros((self.S, 2 * self.bw + 1, self.n))
            for color in range(3 * self.width):
                ix = ids[color :: 3 * self.width]
                j = 3 * ((ix // self.width) + (ix % self.width // 3) * self.N) + ix % 3
                p = ring.copy()
                p[j] += h
                df = self.local(free.force(p) - ref) / h
                for c in ix:
                    rows = ids[abs(ids // self.width - c // self.width) <= 1]
                    for ds in range(-m.radius, m.radius + 1):
                        st[ds, self.bw + rows - c, c] = df[ds, rows]
            bands = np.fft.rfft(st, axis=0)
            self.free_calls = free.calls
        finally:
            free.close()
        self.lus = []
        normal = m.a["normal"]
        self.radial_axes = tuple(
            i
            for i in range(3)
            if (normal[0] != 0 if i == 0 else normal[1] != 0 or normal[2] != 0)
        )
        outer = np.arange(self.N) * self.width + (self.L - 1) * 3
        pair = (outer[:, None] + self.radial_axes).ravel()
        rhs = np.eye(self.n, dtype=complex, order="F")[:, pair].copy(order="F")
        selected = np.empty((len(bands), len(pair), len(pair)), dtype=complex)
        for i, band in enumerate(bands):
            packed = np.zeros((3 * self.bw + 1, self.n), dtype=complex, order="F")
            packed[self.bw :] = band
            lu, piv, info = zgbtrf(packed, self.bw, self.bw, overwrite_ab=1)
            if info:
                raise ValueError(("Fourier band", i, info))
            self.lus.append((lu, piv))
            g, info = zgbtrs(lu, self.bw, self.bw, rhs, piv)
            if info:
                raise ValueError(("Fourier Green", i, info))
            selected[i] = g[pair]
        self.green = np.fft.irfft(selected, n=self.S, axis=0)
        self.stored_bytes = (
            sum(lu.nbytes + piv.nbytes for lu, piv in self.lus) + self.green.nbytes
        )

    def local(self, x):
        p = x.reshape(self.S, self.L, self.N, 3).transpose(0, 2, 1, 3)
        return np.stack(
            (
                p[..., 0],
                p[..., 1] * self.cos + p[..., 2] * self.sin,
                -p[..., 1] * self.sin + p[..., 2] * self.cos,
            ),
            axis=-1,
        ).reshape(self.S, self.n)

    def global_(self, x):
        p = x.reshape(self.S, self.N, self.L, 3)
        return np.ascontiguousarray(
            np.stack(
                (
                    p[..., 0],
                    p[..., 1] * self.cos - p[..., 2] * self.sin,
                    p[..., 1] * self.sin + p[..., 2] * self.cos,
                ),
                axis=-1,
            ).transpose(0, 2, 1, 3)
        ).ravel()

    def solve(self, f):
        rhs = np.fft.rfft(self.local(f), axis=0)
        modes = np.empty_like(rhs)
        for k, (lu, piv) in enumerate(self.lus):
            sol, info = zgbtrs(lu, self.bw, self.bw, rhs[k, :, None], piv)
            if info:
                raise ValueError(info)
            modes[k] = sol[:, 0]
        return self.global_(np.fft.irfft(modes, n=self.S, axis=0))

    def precondition(self, m, x):
        normal = m.a["normal"]
        xx = x.reshape(self.S, self.L, self.N, 3)
        sectors, profiles = np.nonzero(
            (xx[:, -1] @ normal < m.c.plane_offset) & (m.a["plane_k"] > 0)
        )
        loc = (sectors * self.L + self.L - 1) * self.N + profiles
        if not len(loc):
            return self.solve, 0
        if len(loc) > 2500:
            raise ValueError("contact correction budget")
        ds = (sectors[:, None] - sectors[None, :]) % self.S
        P = np.zeros((len(loc), len(loc)))
        u = np.column_stack(
            (
                np.full(loc.size, normal[0]),
                self.cs[sectors] * normal[1] + self.sn[sectors] * normal[2],
                -self.sn[sectors] * normal[1] + self.cs[sectors] * normal[2],
            )
        )
        for ai, i in enumerate(self.radial_axes):
            for aj, j in enumerate(self.radial_axes):
                P += (
                    self.green[
                        ds,
                        len(self.radial_axes) * profiles[:, None] + ai,
                        len(self.radial_axes) * profiles[None, :] + aj,
                    ]
                    * u[:, i, None]
                    * u[:, j]
                )
        P.flat[:: len(loc) + 1] -= 1.0 / m.a["plane_k"][profiles]
        lu = lu_factor(P, check_finite=False)

        def apply(b):
            z = self.solve(b)
            correction = np.zeros_like(z)
            correction.reshape(-1, 3)[loc] = (
                lu_solve(lu, z.reshape(-1, 3)[loc] @ normal, check_finite=False)[
                    :, None
                ]
                * normal
            )
            return z - self.solve(correction)

        return apply, len(loc)


def merit(f):
    a = np.linalg.norm(f.reshape(-1, 3), axis=1)
    return float(np.max(a) + np.mean(a))


def solve(m, x, ring, opt):
    t = perf_counter()
    f = m.force(x)
    trace = []
    step = 2 * np.sqrt(np.finfo(float).eps) * np.max(abs(x))
    for k in range(opt.iterations):
        norm = merit(f)
        record = dict(iteration=k, initialResidualN=norm, elapsed=perf_counter() - t)
        trace.append(record)
        if not np.isfinite(norm):
            raise ValueError("nonfinite target force")
        if norm <= m.c.threshold * 0.8:
            break
        if perf_counter() - t > opt.seconds:
            break
        start = perf_counter()
        inv, active = ring.precondition(m, x)
        calls = m.calls

        def jv(z):
            v = inv(z)
            h = step / max(np.max(abs(v)), 1e-30)
            return (m.force(x + h * v) - f) / h

        op = LinearOperator((m.nd, m.nd), matvec=jv, dtype=float)
        inner = []
        y, info = gmres(
            op,
            -f,
            rtol=opt.rtol,
            restart=opt.linear,
            maxiter=1,
            atol=0.0,
            callback=inner.append,
            callback_type="pr_norm",
        )
        v = inv(y)
        current = np.linalg.norm(f)
        w = min(1.0, opt.limit / np.max(abs(v)))
        for _ in range(9):
            if perf_counter() - t > opt.seconds:
                raise TimeoutError("target Krylov budget reached")
            new = x + w * v
            fn = m.force(new)
            if np.linalg.norm(fn) < current:
                break
            w *= 0.5
        else:
            record.update(failure="line search", calls=m.calls - calls, inner=inner[-1])
            break
        x, f = new, fn
        record.update(
            active=active,
            gmres=len(inner),
            gmresRelative=inner[-1],
            weight=w,
            calls=m.calls - calls,
            iterationSeconds=perf_counter() - start,
        )
        print(
            k,
            round(norm, 5),
            len(inner),
            round(inner[-1], 4),
            round(w, 4),
            round(record["iterationSeconds"], 3),
            flush=True,
        )
    return x, f, trace
