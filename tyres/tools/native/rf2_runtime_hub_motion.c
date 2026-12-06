#include "rf2_runtime_hub_motion.h"

#include <math.h>
#include <string.h>

/* Preserve the reference's separate CRT calls. MinGW can otherwise merge
   them into sincos, which rounds some angles differently. */
static double (*volatile hub_sin)(double) = sin;
static double (*volatile hub_cos)(double) = cos;

static int finite_vector(const double *values, size_t count) {
    for (size_t i = 0; i < count; ++i) {
        if (!isfinite(values[i])) return 0;
    }
    return 1;
}

int rf2_rt_hub_motion_prepare(const rf2_rt_body *initial, double dt, double camber_degrees,
    double longitudinal_velocity, double slip_ratio, double nominal_radius, rf2_hub_motion *out) {
    if (!initial || !out || !isfinite(dt) || dt <= 0. || !isfinite(camber_degrees) ||
        fabs(camber_degrees) > 5. || !isfinite(longitudinal_velocity) || longitudinal_velocity < 0. ||
        longitudinal_velocity > 50. || !isfinite(slip_ratio) || fabs(slip_ratio) > 1. ||
        !isfinite(nominal_radius) || nominal_radius <= 0. ||
        !finite_vector(initial->position, 3) || !finite_vector(initial->velocity, 3) ||
        !finite_vector(initial->angular_velocity, 3) || !finite_vector(initial->orientation, 9) ||
        !finite_vector(initial->force, 3) || !finite_vector(initial->torque, 3)) return -1;
    rf2_hub_motion prepared = {.initial = *initial, .dt = dt, .spin = initial->angular_velocity[0],
                              .cosine_camber = 1., .tilted = camber_degrees != 0.};
    if (prepared.tilted) {
        double angle = (camber_degrees * 3.141592653589793) * 0.005555555555555556;
        prepared.sine_camber = hub_sin(angle);
        prepared.cosine_camber = hub_cos(angle);
        prepared.spin = -(longitudinal_velocity * (1. + slip_ratio)) / nominal_radius;
    }
    if (!isfinite(prepared.spin)) return -2;
    *out = prepared;
    return 0;
}

int rf2_rt_hub_motion_query(const rf2_hub_motion *motion, size_t step, rf2_rt_body *out) {
    if (!motion || !out || step == 0 || step > 1000000) return -1;
    rf2_rt_body pose = motion->initial;
    double time = (double)(step - 1) * motion->dt;
    double angle = motion->spin * time;
    double sine = hub_sin(angle), cosine = hub_cos(angle);
    if (!isfinite(sine) || !isfinite(cosine)) return -2;
    if (motion->tilted) {
        double sg = motion->sine_camber, cg = motion->cosine_camber;
        double orientation[9] = {cg, -sg * cosine, sg * sine,
                                 sg, cg * cosine, -cg * sine, 0., sine, cosine};
        memcpy(pose.orientation, orientation, sizeof orientation);
    } else {
        double orientation[9] = {1., 0., 0., 0., cosine, -sine, 0., sine, cosine};
        memcpy(pose.orientation, orientation, sizeof orientation);
    }
    for (size_t i = 0; i < 3; ++i) pose.position[i] = pose.position[i] + pose.velocity[i] * time;
    if (!finite_vector(pose.position, 3)) return -2;
    *out = pose;
    return 0;
}

int rf2_rt_hub_control_input(const rf2_rt_ring *hub, rf2_rt_body *out) {
    if (!hub || !out || !finite_vector(hub->position, 3) || !finite_vector(hub->velocity, 3) ||
        !finite_vector(hub->orientation, 9) || !finite_vector(hub->angular_velocity, 3)) return -1;
    rf2_rt_body body = {0};
    memcpy(body.position, hub->position, sizeof body.position);
    memcpy(body.velocity, hub->velocity, sizeof body.velocity);
    memcpy(body.orientation, hub->orientation, sizeof body.orientation);
    memcpy(body.angular_velocity, hub->angular_velocity, sizeof body.angular_velocity);
    *out = body;
    return 0;
}

int rf2_rt_hub_control_step(const rf2_rt_ring *hub, const rf2_rt_body *reaction, double dt,
    double goal_load, int free_rolling, rf2_rt_ring *out) {
    if (!hub || !reaction || !out || dt != 1. / 2400. || !isfinite(goal_load) ||
        goal_load < -1. || goal_load > 20000. || (free_rolling != 0 && free_rolling != 1) ||
        hub->inverse_mass != 0.08695652173913043 || hub->principal_inertia[0] != 0.45 ||
        hub->principal_inertia[1] != 0.35 || hub->principal_inertia[2] != 0.35 ||
        !finite_vector(reaction->force, 3) || !finite_vector(reaction->torque, 3)) return -1;
    double force[3] = {0.}, torque[3] = {0.};
    if (free_rolling) {
        const double *o = hub->orientation;
        double axle_torque = (o[3] * reaction->torque[1] + o[0] * reaction->torque[0]) + o[6] * reaction->torque[2];
        torque[0] = o[0] * axle_torque + 0.;
        torque[1] = o[3] * axle_torque + 0.;
        torque[2] = o[6] * axle_torque + 0.;
    }
    if (goal_load > 0.) force[1] = (reaction->force[1] - goal_load) + 0.;
    return rf2_rt_ring_step(hub, dt, force, torque, out);
}
