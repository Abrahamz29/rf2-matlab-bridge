"""Portable point evaluator for the archived Pacejka TreadSim script.

The algebra follows TreadSim.m from the carcass initialization through the
force, aligning moment, and trail calculation. Plotting is omitted.
"""

import numpy as np
from numba import njit, prange


@njit(cache=True, error_model="numpy")
def _sliding_step(ex_previous, ey_previous, e_previous, dsx, dsy, limit):
    """Apply the archived sliding update and return the gain for reattachment."""
    dx = ex_previous - dsx
    dy = ey_previous - dsy
    gain = (
        0.5
        * e_previous
        * (dx * dx + dy * dy - limit * limit)
        / (ex_previous * dx + ey_previous * dy)
    )
    ex = (1 - gain / e_previous) * ex_previous - dsx
    ey = (1 - gain / e_previous) * ey_previous - dsy
    norm = np.sqrt(ex * ex + ey * ey)
    return (limit / norm) * ex, (limit / norm) * ey, gain


@njit(cache=True, error_model="numpy")
def _evaluate_point(row, stabilize_endpoint):
    (
        speed,
        slip_angle_deg,
        camber_deg,
        turn_slip,
        kappa,
        normal_load,
        rigid,
        row_count,
        element_count,
        iterations,
        radius,
        half_length,
        half_width,
        bristle_offset,
        mu0,
        amu,
        slip_stiffness_per_load,
        ply_steer_deg,
        conicity_deg,
        yaw_stiffness,
        bend_stiffness,
        lateral_stiffness,
        rigid_correction,
        eps_yprime,
        eps_yroll,
        eps_yforce,
        eps_radius,
        eps_camber,
        lateral_offset,
    ) = row
    row_count = int(row_count)
    element_count = int(element_count)
    iterations = int(iterations)
    if rigid == 1:
        yaw_stiffness = 1e7
        bend_stiffness = 1e7
        lateral_stiffness = 1e7
        iterations = 1

    a2 = half_length * half_length
    a3 = a2 * half_length
    contact_stiffness = (
        1 / (row_count * 2 * half_length * half_length)
    ) * (slip_stiffness_per_load * normal_load)
    alpha = slip_angle_deg * np.pi / 180
    gamma = (camber_deg + conicity_deg) * np.pi / 180
    sin_gamma = np.sin(gamma)
    slope_initial = ply_steer_deg * np.pi / 180
    curvature_initial = (1 / radius) * (1 - eps_camber) * sin_gamma
    centre_initial = -0.5 * curvature_initial * a2
    camber_arm = eps_yroll * sin_gamma * half_width
    if abs(camber_arm) > half_width:
        camber_arm = half_width * np.sign(gamma)

    path_radius = half_length / (turn_slip + 0.0001)
    yaw_rate = -speed / path_radius
    vcx = speed * np.cos(alpha)
    vsx = -vcx * kappa
    vsy = -vcx * np.tan(alpha)
    vr = vcx - vsx
    omega = vr / radius
    dt = 2 * half_length / (element_count * vr)
    dx = 2 * half_length / element_count
    align_moment_internal = 0.0
    fx = 0.0
    fy = 0.0
    mz = 0.0
    for _ in range(iterations):
        belt_slope = slope_initial + align_moment_internal / yaw_stiffness
        belt_curvature = curvature_initial - fy / bend_stiffness
        lateral_deflection = fy / lateral_stiffness
        belt_centre = centre_initial + lateral_deflection
        effective_centre = belt_centre + camber_arm + (-eps_yforce * lateral_deflection)

        fx_left = fy_left = mz_left = 0.0
        fx_middle = fy_middle = mz_middle = 0.0
        fx_right = fy_right = mz_right = 0.0
        for row_index in range(1, row_count + 1):
            bristle_row = 0
            if row_count == 2:
                bristle_row = 2 * row_index - 3
            elif row_count == 3:
                bristle_row = row_index - 2
            row_offset = bristle_row * bristle_offset
            longitudinal_velocity = (
                vsx - row_offset * yaw_rate + row_offset * omega * (1 - eps_radius) * sin_gamma
            )
            xi = half_length
            e = ex = ey = 0.0
            row_fx = row_fy = row_mz = 0.0
            sliding = False
            for element in range(element_count):
                e_previous, ex_previous, ey_previous = e, ex, ey
                xi -= dx
                belt_derivative = belt_slope + belt_curvature * (xi + 0.5 * dx)
                moment_arm = effective_centre + belt_slope * xi + 0.5 * belt_curvature * xi * xi + row_offset
                lateral_velocity = vsy + (xi + 0.5 * dx) * yaw_rate - vr * belt_derivative
                bristle_speed = np.sqrt(
                    longitudinal_velocity * longitudinal_velocity + lateral_velocity * lateral_velocity
                )
                mu = mu0 / (1 + amu * bristle_speed)
                pressure = 0.75 * normal_load * (a2 - xi * xi) / (a3 * row_count)
                dsx = dt * longitudinal_velocity
                dsy = dt * lateral_velocity
                friction_limit = mu * pressure

                if sliding:
                    e = friction_limit / contact_stiffness
                    if element == 0:
                        e_previous = 0.00001
                        ex_previous = -e_previous * longitudinal_velocity / bristle_speed
                        ey_previous = -e_previous * lateral_velocity / bristle_speed
                    ex, ey, gain = _sliding_step(ex_previous, ey_previous, e_previous, dsx, dsy, e)
                    px = (ex / e) * mu * pressure
                    py = (ey / e) * mu * pressure
                    if gain < 0:
                        sliding = False
                        ex = -dsx + ex_previous
                        ey = -dsy + ey_previous
                        e = np.sqrt(ex * ex + ey * ey)
                        px = contact_stiffness * ex
                        py = contact_stiffness * ey
                        if contact_stiffness * e > friction_limit:
                            px = (ex / e) * mu * pressure
                            py = (ey / e) * mu * pressure
                            sliding = True
                else:
                    ex = -dsx + ex_previous
                    ey = -dsy + ey_previous
                    e = np.sqrt(ex * ex + ey * ey)
                    px = contact_stiffness * ex
                    py = contact_stiffness * ey
                    if contact_stiffness * e > friction_limit:
                        sliding = True
                        if element == 0:
                            e_previous = 0.00001
                            ex_previous = -e_previous * longitudinal_velocity / bristle_speed
                            ey_previous = -e_previous * lateral_velocity / bristle_speed
                        e = friction_limit / contact_stiffness
                        ex, ey, _ = _sliding_step(ex_previous, ey_previous, e_previous, dsx, dsy, e)
                        px = (ex / e) * mu * pressure
                        py = (ey / e) * mu * pressure

                if stabilize_endpoint and element == element_count - 1 and pressure == 0:
                    # The sliding projection divides by zero at exact zero
                    # pressure. Its traction limit there is zero.
                    if not np.isfinite(px):
                        px = 0.0
                    if not np.isfinite(py):
                        py = 0.0

                row_fx += px * 2 * half_length / element_count
                row_fy += py * 2 * half_length / element_count
                row_mz += (xi * py - moment_arm * px) * 2 * half_length / element_count

            if bristle_row < 0:
                fx_left, fy_left, mz_left = row_fx, row_fy, row_mz
            elif bristle_row > 0:
                fx_right, fy_right, mz_right = row_fx, row_fy, row_mz
            else:
                fx_middle, fy_middle, mz_middle = row_fx, row_fy, row_mz

        fx = fx_left + fx_right + fx_middle
        fy = fy_left + fy_right + fy_middle
        mz = mz_left + mz_right + mz_middle
        align_moment_internal = mz + fx * effective_centre * eps_yprime

    if rigid == 1:
        mz = mz - rigid_correction * fx * fy - lateral_offset * fx
    else:
        mz -= lateral_offset * fx
    trail = -mz / fy
    return fx, fy, mz, trail


@njit(cache=True, error_model="numpy", parallel=True)
def _evaluate_batch(values, stabilize_endpoint):
    result = np.full((len(values), 4), np.nan)
    for index in prange(len(values)):
        if np.all(np.isfinite(values[index])):
            fx, fy, mz, trail = _evaluate_point(values[index], stabilize_endpoint)
            result[index, 0] = fx
            result[index, 1] = fy
            result[index, 2] = mz
            result[index, 3] = trail
    return result


def evaluate_pacejka(values, *, stabilize_endpoint=True):
    """Return N × 4 arrays of Fx, Fy, Mz and trail for rows in pacejka.json order."""
    values = np.asarray(values, dtype=np.float64)
    if values.ndim != 2 or values.shape[1] != 29:
        raise ValueError("Pacejka reference expects N × 29 inputs in pacejka.json order")
    outputs = _evaluate_batch(np.ascontiguousarray(values), stabilize_endpoint)
    outputs[~np.isfinite(outputs)] = np.nan
    return outputs
