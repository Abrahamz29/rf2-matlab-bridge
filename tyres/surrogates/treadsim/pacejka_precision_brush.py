"""Dimensionless traction projection for the Pacejka carcass-state surrogate."""

import numpy as np
from numba import njit, prange


def brush_inputs(x):
    """Reduce the raw design to its independent local brush and carcass terms."""
    alpha = np.deg2rad(x[:, 1])
    gamma = np.deg2rad(x[:, 2] + x[:, 18])
    sin_gamma = np.sin(gamma)
    roll = 1 + x[:, 4]
    force = x[:, 5] * x[:, 14]
    length = x[:, 11]
    width = x[:, 13] / length
    turn = (x[:, 3] + 0.0001) / (roll * np.cos(alpha))
    rigid = x[:, 6] == 1
    row_slip = turn + length / x[:, 10] * (1 - x[:, 26]) * sin_gamma
    curvature = length / x[:, 10] * (1 - x[:, 27]) * sin_gamma
    camber_arm = np.clip(x[:, 24] * sin_gamma, -1, 1) * x[:, 12] / length
    yaw_scale = force * length / np.where(rigid, 1e7, x[:, 19])
    bend_scale = force * length / np.where(rigid, 1e7, x[:, 20])
    lateral_scale = force / (length * np.where(rigid, 1e7, x[:, 21]))
    return np.column_stack((
        x[:, 4] / roll, np.tan(alpha) / roll, row_slip * width, turn,
        curvature, np.deg2rad(x[:, 17]), width, camber_arm,
        x[:, 15] * x[:, 0] * np.cos(alpha) * roll, x[:, 16] / (2 * x[:, 14]),
        yaw_scale, bend_scale, (1 - x[:, 25]) * lateral_scale, x[:, 23],
        1e-5 / length, x[:, 7], x[:, 8], np.where(rigid, 1, x[:, 9]),
    ))


@njit(cache=True, error_model="numpy")
def _project(u, previous_fy, previous_moment):
    (slip_x, slip_y, row_slip, turn, camber_curve, ply_slope, width, camber_arm,
     speed_friction, stiffness, yaw_scale, bend_scale, lateral_scale, eps_yprime,
     leading_deformation, row_count, element_count, _) = u
    rows = int(row_count)
    elements = int(element_count)
    dx = 2 / elements
    slope = ply_slope + yaw_scale * previous_moment
    curvature = camber_curve - bend_scale * previous_fy
    centre = camber_arm - 0.5 * camber_curve + lateral_scale * previous_fy
    lateral_base = slip_y + slope
    lateral_gradient = turn + curvature
    sum_fx = sum_fy = sum_mz = 0.0
    for row in range(rows):
        row_sign = 0
        if rows == 2:
            row_sign = 2 * row - 1
        elif rows == 3:
            row_sign = row - 1
        ux = slip_x - row_sign * row_slip
        row_arm = centre + row_sign * width
        ex = ey = 0.0
        sliding = False
        for element in range(elements - 1):
            t = 1 - (element + 1) * dx
            uy = lateral_base + lateral_gradient * (t + 0.5 * dx)
            speed = np.sqrt(ux * ux + uy * uy)
            limit = (0.75 / stiffness) * (1 - t * t) / (1 + speed_friction * speed)
            trial_x = ex + ux * dx
            trial_y = ey + uy * dx
            trial2 = trial_x * trial_x + trial_y * trial_y
            if sliding or trial2 > limit * limit:
                previous_x, previous_y = ex, ey
                if element == 0:
                    previous_x = leading_deformation * ux / speed
                    previous_y = leading_deformation * uy / speed
                    trial_x = previous_x + ux * dx
                    trial_y = previous_y + uy * dx
                    trial2 = trial_x * trial_x + trial_y * trial_y
                ratio = (trial2 - limit * limit) / (2 * (previous_x * trial_x + previous_y * trial_y))
                if not sliding or ratio >= 0:
                    ex = trial_x - ratio * previous_x
                    ey = trial_y - ratio * previous_y
                    norm = np.sqrt(ex * ex + ey * ey)
                    ex *= limit / norm
                    ey *= limit / norm
                    sliding = True
                else:
                    sliding = trial2 > limit * limit
                    clip = limit / np.sqrt(trial2) if sliding else 1.0
                    ex, ey = clip * trial_x, clip * trial_y
            else:
                ex, ey = trial_x, trial_y
            sum_fx += ex
            sum_fy += ey
            sum_mz += t * ey - (row_arm + t * (slope + 0.5 * curvature * t)) * ex
    scale = stiffness * dx / rows
    moment = sum_mz * scale
    return sum_fx * scale, sum_fy * scale, moment, moment + sum_fx * scale * centre * eps_yprime


@njit(cache=True, error_model="numpy", parallel=True)
def project_batch(inputs, state):
    """Project one local contact pass from normalized [Fy, internal Mz]."""
    result = np.empty((len(inputs), 4))
    for i in prange(len(inputs)):
        result[i, :] = np.array(_project(inputs[i], state[i, 0], state[i, 1]))
    return result


@njit(cache=True, error_model="numpy", parallel=True)
def state_labels(inputs):
    """Return the first three and penultimate carcass states for offline training."""
    result = np.empty((len(inputs), 4, 2))
    for i in prange(len(inputs)):
        u = inputs[i]
        count = int(u[17])
        fy = moment = 0.0
        for j in range(max(3, count - 1)):
            _, fy, _, moment = _project(u, fy, moment)
            if j < 3:
                result[i, j, 0] = fy
                result[i, j, 1] = moment
        result[i, 3, 0] = fy if count > 1 else 0.0
        result[i, 3, 1] = moment if count > 1 else 0.0
    return result


def dimensional_outputs(x, normalized):
    """Restore the source units and final external aligning moment terms."""
    scale = x[:, 5] * x[:, 14]
    fx = normalized[:, 0] * scale
    fy = normalized[:, 1] * scale
    mz = normalized[:, 2] * scale * x[:, 11] - fx * (x[:, 28] + x[:, 6] * x[:, 22] * fy)
    return np.column_stack((fx, fy, mz))
