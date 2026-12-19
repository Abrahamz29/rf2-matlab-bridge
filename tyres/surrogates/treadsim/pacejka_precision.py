"""Hybrid Pacejka prediction from a learned carcass state and local traction."""

import numpy as np


def state_history(inputs):
    """Use three fixed projections as inputs to the terminal-state estimator."""
    from .pacejka_precision_brush import project_batch

    state = np.zeros((len(inputs), 2))
    history = np.zeros((len(inputs), 3, 2))
    for j in range(3):
        state = project_batch(inputs, state)[:, [1, 3]]
        history[:, j] = state
    return history


def _finite_step_guess(history):
    previous, current, latest = history.transpose(1, 0, 2)
    earlier_delta = current - previous
    latest_delta = latest - current
    divisor = np.sum(earlier_delta**2, axis=1) + 1e-14
    shared = np.sum(earlier_delta * latest_delta, axis=1) / divisor
    shrink = 1e-5 + 0.005 * divisor
    ratio = (earlier_delta * latest_delta + shrink[:, None] * shared[:, None]) / (earlier_delta**2 + shrink[:, None])
    ratio = np.clip(ratio, -1.05, 0.85)
    eighth_sum = ratio * (1 - ratio**8) / (1 - ratio)
    seed = latest + latest_delta * eighth_sum
    return seed, ratio


def accelerated_state(inputs, history, elements=32):
    """Estimate the finite-iteration state with a reduced contact sensitivity."""
    from .pacejka_precision_brush import project_batch

    seed, _ = _finite_step_guess(history)
    reduced = inputs.copy()
    reduced[:, 16] = elements
    projected = project_batch(inputs, seed)[:, [1, 3]]
    coarse = project_batch(reduced, seed)[:, [1, 3]]
    step = 0.0001
    sensitivity = np.empty((len(inputs), 2, 2))
    for j in range(2):
        delta = np.zeros(2)
        delta[j] = step
        sensitivity[:, :, j] = (project_batch(reduced, seed + delta)[:, [1, 3]] - coarse) / step
    a = 1 - sensitivity[:, 0, 0]
    b = -sensitivity[:, 0, 1]
    c = -sensitivity[:, 1, 0]
    d = 1 - sensitivity[:, 1, 1]
    determinant = a * d - b * c
    change_fy, change_mz = (projected - seed).T
    correction = np.column_stack((d * change_fy - b * change_mz, a * change_mz - c * change_fy))
    valid = np.isfinite(determinant) & (np.abs(determinant) >= 0.04)
    correction = np.divide(correction, determinant[:, None], out=np.zeros_like(correction), where=valid[:, None])
    root = seed + np.clip(correction, -0.5, 0.5)
    # Forecast the eighth remaining update to match the archived penultimate
    # state, including cases with a small residual oscillation at that point.
    error = history[:, 2] - root
    power = sensitivity @ sensitivity
    power = power @ power
    power = power @ power
    error = (power @ error[..., None])[..., 0]
    error = np.clip(error, -0.5, 0.5)
    return root + error, np.column_stack((root, error, sensitivity.reshape(-1, 4), projected - seed))


def state_encoding(inputs, history, physics=None):
    """Encode a reflected dimensionless design and its first contact responses."""
    u = inputs[:, :15].copy()
    u[:, 1] += u[:, 5]
    u[:, 3] += u[:, 4]
    candidates = u[:, [1, 2, 3, 7]]
    dominant = candidates[np.arange(len(u)), np.argmax(np.abs(candidates), axis=1)]
    direction = np.where(dominant < 0, -1.0, 1.0)
    u[:, [1, 2, 3, 4, 5, 7]] *= direction[:, None]
    trajectory = direction[:, None, None] * history
    seed, ratio = _finite_step_guess(trajectory)
    k = u[:, 9]
    ux = k * u[:, 0]
    uy = k * u[:, 1]
    turn = k * u[:, 3]
    combined = np.sqrt(ux**2 + uy**2 + turn**2 + (k * u[:, 2])**2)
    u[:, 0] = np.arcsinh(ux)
    u[:, 1] = np.arcsinh(uy)
    u[:, 2] = np.arcsinh(k * u[:, 2])
    u[:, 3] = np.arcsinh(turn)
    u[:, 8] = np.log1p(u[:, 8])
    u[:, 9] = np.log(k)
    u[:, 10:13] = np.log1p(u[:, 10:13])
    u[:, 14] = np.log(u[:, 14])
    increments = trajectory[:, 1:] - trajectory[:, :-1]
    scale = np.sqrt(np.sum((trajectory[:, 2] - trajectory[:, 1])**2 * [1, 4], axis=1) + (0.0025)**2)
    features = np.column_stack((u, np.arcsinh(combined), trajectory.reshape(-1, 6),
                                (increments / scale[:, None, None]).reshape(-1, 4), seed, ratio))
    if physics is not None:
        base, local = physics
        local = local.copy()
        local[:, [0, 1, 2, 3, 8, 9]] *= direction[:, None]
        scale = np.sqrt(3e-5**2 + 0.03 * np.sum(local[:, 2:4]**2 * [1, 4], axis=1)
                        + 0.001 * np.sum(local[:, 8:10]**2 * [1, 4], axis=1))
        features = np.column_stack((features, local, np.log(scale)))
        seed = direction[:, None] * base
    return features.astype(np.float32), seed, scale, direction


def estimate_state(inputs, history, offset, spread, layers, physics=None):
    features, seed, scale, direction = state_encoding(inputs, history, physics)
    value = (features - offset) / spread
    for weight, bias in layers[:-1]:
        value = value @ weight + bias
        value *= 1 / (1 + np.exp(-np.clip(value, -80, 80)))
    weight, bias = layers[-1]
    value = np.clip(value @ weight + bias, -5, 5)
    correction = np.sinh(value) * scale[:, None]
    neutral = np.all(inputs[:, [1, 2, 3, 4, 5, 7]] == 0, axis=1)
    correction[neutral] = 0
    return direction[:, None] * (seed + correction * [1, 0.5])


def predict_forces(x, offset=None, spread=None, layers=None, elements=32):
    """Predict force and moment for fixed-iteration Pacejka inputs."""
    from .pacejka_precision_brush import brush_inputs, dimensional_outputs, project_batch

    inputs = brush_inputs(x)
    state = np.zeros((len(x), 2))
    elastic = x[:, 6] == 0
    if elastic.any():
        u = inputs[elastic]
        history = state_history(u)
        physics = None if elements is None else accelerated_state(u, history, elements)
        state[elastic] = physics[0] if layers is None else estimate_state(u, history, offset, spread, layers, physics)
    return dimensional_outputs(x, project_batch(inputs, state))
