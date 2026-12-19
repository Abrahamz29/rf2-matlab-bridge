"""Numerical port of the archived ftreadsim.m with picture fixed at zero."""

import math

import numpy as np
from numba import njit, prange


@njit(cache=True)
def _insert(band, coupling, border, i, j, value):
    row, col = max(i, j), min(i, j)
    if row < band.shape[0]:
        band[row, row - col] += value
    elif col < band.shape[0]:
        coupling[col, row - band.shape[0]] += value
    else:
        border[row - band.shape[0], col - band.shape[0]] += value


@njit(cache=True)
def _belt(nbeam, nbristle, dx_contact, dx_free, ei, clat, cyaw, condensed=False):
    """Assemble Kc, placing the last belt node in a two-DOF border."""
    free_count = nbeam - nbristle + 1
    if condensed:
        nbeam = nbristle + 1
    m = 2 * (nbeam - 1)
    band = np.zeros((m, 4))
    coupling = np.zeros((m, 2))
    border = np.zeros((2, 2))
    for beam in range(nbeam):
        i = 2 * beam
        j = 2 * ((beam + 1) % nbeam)
        if condensed and beam >= nbristle - 1:
            count = free_count // 2 if beam == nbristle - 1 else free_count - free_count // 2
            stiffness = _free_span(count, dx_free, ei, clat, cyaw)
            nodes = (i, i + 1, j, j + 1)
            for u in range(4):
                for v in range(u + 1):
                    _insert(band, coupling, border, nodes[u], nodes[v], stiffness[u, v])
            continue
        dx = dx_contact if beam < nbristle - 1 else dx_free
        scale = ei / dx**3
        translation = 12 * scale
        bend_coupling = 6 * dx * scale
        rotation = 4 * dx**2 * scale
        ground_x = clat * dx / 2
        ground_yaw = cyaw * dx / 2
        _insert(band, coupling, border, i, i, translation + ground_x)
        _insert(band, coupling, border, j, j, translation + ground_x)
        _insert(band, coupling, border, i + 1, i + 1, rotation + ground_yaw)
        _insert(band, coupling, border, j + 1, j + 1, rotation + ground_yaw)
        _insert(band, coupling, border, i + 1, i, bend_coupling)
        _insert(band, coupling, border, j + 1, j, -bend_coupling)
        _insert(band, coupling, border, j, i, -translation)
        _insert(band, coupling, border, j, i + 1, -bend_coupling)
        _insert(band, coupling, border, j + 1, i, bend_coupling)
        _insert(band, coupling, border, j + 1, i + 1, rotation / 2)
    return band, coupling, border


@njit(cache=True)
def _join_spans(left, right):
    """Eliminate the common translation and rotation of two belt spans."""
    joint = left[2:, 2:] + right[:2, :2]
    coupling = np.empty((4, 2))
    coupling[:2] = left[:2, 2:]
    coupling[2:] = right[2:, :2]
    det = joint[0, 0] * joint[1, 1] - joint[0, 1] * joint[1, 0]
    stiffness = np.empty((4, 4))
    for i in range(4):
        c0, c1 = coupling[i]
        v0 = (c0 * joint[1, 1] - c1 * joint[1, 0]) / det
        v1 = (c1 * joint[0, 0] - c0 * joint[0, 1]) / det
        for j in range(i + 1):
            value = -(v0 * coupling[j, 0] + v1 * coupling[j, 1])
            stiffness[i, j] = stiffness[j, i] = value
    stiffness[:2, :2] += left[:2, :2]
    stiffness[2:, 2:] += right[2:, 2:]
    return stiffness


@njit(cache=True)
def _free_span(count, dx, ei, clat, cyaw):
    """Condense repeating free belt elements at their two endpoints."""
    scale = ei / dx**3
    lateral = clat * dx / (2 * scale)
    yaw = cyaw / (2 * dx * scale)
    element = np.array(((12 + lateral, 6, -12, 6), (6, 4 + yaw, -6, 2),
                        (-12, -6, 12 + lateral, -6), (6, 2, -6, 4 + yaw)))
    # Compose spans by powers of two. Use dx-scaled rotation at the joint.
    span = element
    used = False
    while count:
        if count % 2:
            span = _join_spans(span, element) if used else element
            used = True
        count //= 2
        if count:
            element = _join_spans(element, element)
    units = np.array((1., dx, 1., dx))
    return scale * span * units[:, None] * units[None, :]


@njit(cache=True)
def _factor_band(band):
    """Overwrite the lower symmetric band with its Cholesky factor."""
    for i in range(len(band)):
        start = max(0, i - 3)
        for j in range(start, i + 1):
            entry = band[i, i - j]
            for k in range(start, j):
                entry -= band[i, i - k] * band[j, j - k]
            if j == i:
                if entry <= 0 or not math.isfinite(entry):
                    return False
                band[i, 0] = math.sqrt(entry)
            else:
                band[i, i - j] = entry / band[j, 0]
    return True


@njit(cache=True)
def _solve_band(factor, rhs):
    for i in range(len(rhs)):
        for k in range(max(0, i - 3), i):
            rhs[i] -= factor[i, i - k] * rhs[k]
        rhs[i] /= factor[i, 0]
    for i in range(len(rhs) - 1, -1, -1):
        for k in range(i + 1, min(len(rhs), i + 4)):
            rhs[i] -= factor[k, k - i] * rhs[k]
        rhs[i] /= factor[i, 0]


@njit(cache=True)
def _reference_point(row, result, budget=0):
    gamma_deg, alpha_deg, kappa, speed, curvature = row[:5]
    nbristle, nrow, nbeam = int(row[5]), int(row[6]), int(row[7])
    load, max_iter, pressure, b, r0 = row[8], int(row[9]), row[10], row[11], row[12]
    mu0, amu, dmudp, cpx, cpy, c1, c2, cvert, cyaw, ei, clat, alpha_ply = row[13:]
    if (
        not np.isfinite(row).all()
        or nbristle < 1
        or nrow < 1
        or nbeam <= nbristle
        or max_iter < 1
        or kappa <= -1
        or abs(alpha_deg + alpha_ply) >= 90
        or min(speed, load, pressure, b, r0, mu0, cpx, cpy, c1, c2, cvert, cyaw, ei, clat) <= 0
        or min(amu, dmudp) < 0
        or c1 + c2 >= 1
        or row[5] != nbristle
        or row[6] != nrow
        or row[7] != nbeam
        or row[9] != max_iter
    ):
        return

    p0 = 2e5
    pressure_stiffness_factor = 0.4 + 0.6 * pressure / p0
    cvert = (cvert + cvert * 0.1 / 150 * (speed - 60 / 3.6) * 3.6) * pressure / p0
    defl_over_r0 = load / (cvert * r0)
    a = 0.4 * r0 * (defl_over_r0 + 2.25 * math.sqrt(defl_over_r0))
    dx_contact = 2 * a / nbristle
    dx_free = (2 * math.pi * r0 - dx_contact * (nbristle - 1)) / (nbeam - (nbristle - 1))
    if dx_free <= 0:
        return
    dy = 2 * b / nrow
    b0 = b - 0.5 * dy
    alpha = (alpha_deg + alpha_ply) * math.pi / 180
    sin_gamma = math.sin(gamma_deg * math.pi / 180)

    factor, coupling, border = _belt(
        nbeam, nbristle, dx_contact, dx_free, ei * pressure_stiffness_factor,
        clat * pressure_stiffness_factor, cyaw, budget > 0,
    )
    if not _factor_band(factor):
        return
    # Eliminate the open-chain variables, retaining the wrap around the belt
    # through the two coupled DOFs. This is equivalent to solving Kc*s1 = FM.
    w0 = coupling[:, 0].copy()
    w1 = coupling[:, 1].copy()
    _solve_band(factor, w0)
    _solve_band(factor, w1)
    s00 = border[0, 0]
    s01 = border[1, 0]
    s11 = border[1, 1]
    for i in range(len(factor)):
        s00 -= coupling[i, 0] * w0[i]
        s01 -= coupling[i, 0] * w1[i]
        s11 -= coupling[i, 1] * w1[i]
    det = s00 * s11 - s01 * s01
    if det <= 0:
        return

    psidot = -speed * curvature
    vcx = speed * math.cos(alpha)
    vsx = -vcx * kappa
    vsy = vcx * math.tan(alpha)
    vr = vcx - vsx
    omega = vr / r0
    time_step = 2 * a / (nbristle * vr)
    a2 = 2 * a
    pmax = load / (2 * b * (a2 - a2 * c1 / 2 - a2 * c2 / 3))
    x = np.empty(nbristle)
    pz = np.empty(nbristle)
    camber_slope = np.empty(nbristle)
    camber_displacement = np.empty(nbristle)
    xi = a + 0.5 * dx_contact
    for k in range(nbristle):
        xi -= dx_contact
        x[k] = xi
        angle = xi / r0 + math.pi / 2
        camber_slope[k] = sin_gamma * math.cos(angle)
        camber_displacement[k] = r0 * sin_gamma * math.sin(angle)
        x1 = a - xi
        if x1 <= c1 * a2:
            pz[k] = pmax * (x1 / a2 / c1)
        elif x1 <= a2 - a2 * c2:
            pz[k] = pmax
        else:
            pz[k] = pmax * (1 - (x1 - a2 + a2 * c2) ** 2 / (a2 * c2) ** 2)

    s1 = np.zeros(len(factor))
    fy_belt = np.zeros(nbristle)
    fx, fy, mz = 0.0, 0.0, 0.0
    last_step = min(max_iter, budget) if budget else max_iter
    for step in range(1, last_step + 1):
        if step > 1:
            s1[:] = 0
            for k in range(nbristle):
                s1[2 * k] = fy_belt[k]
            _solve_band(factor, s1)
            r0_border, r1_border = 0.0, 0.0
            for i in range(len(s1)):
                r0_border -= coupling[i, 0] * s1[i]
                r1_border -= coupling[i, 1] * s1[i]
            z0 = (s11 * r0_border - s01 * r1_border) / det
            z1 = (s00 * r1_border - s01 * r0_border) / det
            for i in range(2 * nbristle):
                s1[i] -= w0[i] * z0 + w1[i] * z1
        fy_belt[:] = 0
        fx_sum, fy_sum, mz_sum = 0.0, 0.0, 0.0
        for bristle_row in range(nrow):
            b_lr = b0 - bristle_row * dy
            vbx = vsx - b_lr * psidot + b_lr * omega * (0.8 - 1) * sin_gamma
            dsix = time_step * vbx
            ex, ey = 0.0, 0.0
            fx_row, fy_row, mz_row = 0.0, 0.0, 0.0
            for k in range(nbristle):
                slope = -math.sin(s1[2 * k + 1]) + camber_slope[k]
                y = s1[2 * k] + b_lr + camber_displacement[k]
                vby = vsy + (x[k] + 0.5 * dx_contact) * psidot - vr * slope
                sliding_speed = math.sqrt(vbx**2 + vby**2)
                p = pz[k] * (1 - b_lr * alpha)
                mu = (p / p0) ** (-dmudp) * (mu0 / (1 + amu * sliding_speed))
                ex -= dsix
                ey -= time_step * vby
                px = cpx * ex
                py = cpy * ey
                force_density = math.sqrt(px**2 + py**2)
                if force_density > mu * p:
                    cor = mu * p / force_density
                    slip_x = px / force_density
                    slip_y = py / force_density
                    if cor < 0.66:
                        displacement = math.sqrt(ex**2 + ey**2)
                        slip_x = slip_x * cor / 0.66 + (0.66 - cor) / 0.66 * ex / displacement
                        slip_y = slip_y * cor / 0.66 + (0.66 - cor) / 0.66 * ey / displacement
                    qa = (cpx * slip_x) ** 2 + (cpy * slip_y) ** 2
                    qb = 2 * cpx**2 * ex * slip_x + 2 * cpy**2 * ey * slip_y
                    qc = px**2 + py**2 - (mu * p) ** 2
                    # The MATLAB source takes the real part after the square root.
                    root = math.sqrt(max(0.0, qb**2 - 4 * qa * qc))
                    distance = (-qb + root) / (2 * qa)
                    ex += distance * slip_x
                    ey += distance * slip_y
                    px = cpx * ex
                    py = cpy * ey
                fx_row += px * dx_contact * dy
                fy_row += py * dx_contact * dy
                fy_belt[k] += py * dx_contact * dy
                mz_row += (x[k] * py - y * px) * dx_contact * dy
            fx_sum += fx_row
            fy_sum += fy_row
            mz_sum += mz_row
        combined_force = fx_sum + fy_sum + mz_sum
        converged = combined_force != 0 and abs(
            ((fx + fy + mz) - combined_force) / combined_force
        ) < 1e-3
        if result.shape[0] > 4:
            result[4] = fx_sum - fx
            result[5] = fy_sum - fy
            result[6] = mz_sum - mz
            result[7] = step
        fx, fy, mz = fx_sum, fy_sum, mz_sum
        if converged and step + 1 < max_iter:
            break
    else:
        if budget and last_step < max_iter:
            return
    result[0] = fx
    result[1] = fy
    result[2] = mz
    if fy != 0:
        result[3] = -mz / fy


@njit(cache=True, nogil=True, parallel=True)
def _evaluate(inputs):
    outputs = np.full((len(inputs), 4), np.nan)
    for i in prange(len(inputs)):
        _reference_point(inputs[i], outputs[i])
    return outputs


def evaluate(inputs):
    """Return [Fx, Fy, Mz, trail] for rows ordered as in de_hoogh.json."""
    inputs = np.ascontiguousarray(inputs, dtype=np.float64)
    if inputs.ndim != 2 or inputs.shape[1] != 25:
        raise ValueError("de Hoogh reference input must have shape (n, 25)")
    return _evaluate(inputs)


@njit(cache=True, nogil=True, parallel=True)
def _evaluate_with_diagnostics(inputs):
    outputs = np.full((len(inputs), 8), np.nan)
    for i in prange(len(inputs)):
        _reference_point(inputs[i], outputs[i])
    return outputs


def evaluate_with_diagnostics(inputs):
    """Return the unchanged reference labels, final load increment and iteration count."""
    inputs = np.ascontiguousarray(inputs, dtype=np.float64)
    if inputs.ndim != 2 or inputs.shape[1] != 25:
        raise ValueError("de Hoogh reference input must have shape (n, 25)")
    return _evaluate_with_diagnostics(inputs)


@njit(cache=True, nogil=True, parallel=True)
def _evaluate_condensed(inputs, budget):
    outputs = np.full((len(inputs), 4), np.nan)
    for i in prange(len(inputs)):
        _reference_point(inputs[i], outputs[i], budget)
    return outputs


def evaluate_condensed(inputs, budget=8):
    """Return loads from the reduced belt within a fixed contact budget.

    The free part of the ring is represented by its two end stiffnesses.
    Unresolved rows are NaN so the caller can use the trained surrogate.
    """
    inputs = np.ascontiguousarray(inputs, dtype=np.float64)
    if inputs.ndim != 2 or inputs.shape[1] != 25:
        raise ValueError("de Hoogh reference input must have shape (n, 25)")
    if not isinstance(budget, int) or budget < 1:
        raise ValueError("The contact budget must be a positive integer")
    return _evaluate_condensed(inputs, budget)
