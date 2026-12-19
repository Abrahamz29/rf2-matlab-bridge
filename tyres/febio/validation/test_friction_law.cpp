#include "friction_law.h"

#include <cmath>
#include <iostream>
#include <stdexcept>

namespace {

void check(bool condition, const char* message)
{
    if (!condition) throw std::runtime_error(message);
}

void close(double actual, double expected, const char* message)
{
    check(std::abs(actual - expected) <= 1e-10 * std::max(1.0, std::abs(expected)), message);
}

template <class Function>
void rejects(Function operation, const char* message)
{
    try {
        operation();
    } catch (const std::invalid_argument&) {
        return;
    }
    throw std::runtime_error(message);
}

void stick_and_slip()
{
    tyre::FrictionPoint point{100000.0, 10000000.0, 320.0, 0.001, {1.0, 0.0}, {0.0, 0.0}};
    const tyre::CoulombFriction law(0.5);
    auto result = law.Evaluate(point);
    check(!result.sliding && result.dissipation_w_m2 == 0.0, "Elastic loading must stick");
    close(result.traction_pa[0], -10000.0, "Stick traction");
    close(result.elastic_slip_m[0], 0.001, "Elastic state");

    point.relative_velocity_m_s = {0.0, 0.0};
    point.previous_elastic_slip_m = result.elastic_slip_m;
    result = law.Evaluate(point);
    close(result.traction_pa[0], -10000.0, "Static tangential traction must survive zero local speed");
    check(!result.sliding && result.dissipation_w_m2 == 0.0, "Static sticking cannot dissipate");

    point.previous_elastic_slip_m = {};
    point.relative_velocity_m_s = {6.0, -8.0};
    result = law.Evaluate(point);
    check(result.sliding, "Large combined slip should slide");
    close(result.traction_pa[0], -30000.0, "Sliding shear axis 1");
    close(result.traction_pa[1], 40000.0, "Sliding shear axis 2");
    close(result.dissipation_w_m2, 250000.0, "Plastic dissipation in the first interval");
    point.previous_elastic_slip_m = result.elastic_slip_m;
    result = law.Evaluate(point);
    close(result.dissipation_w_m2, 500000.0, "Steady sliding dissipation");

    point.relative_velocity_m_s = {-6.0, 8.0};
    point.previous_elastic_slip_m = {};
    result = law.Evaluate(point);
    close(result.traction_pa[0], 30000.0, "Reversed sliding shear axis 1");
    close(result.traction_pa[1], -40000.0, "Reversed sliding shear axis 2");
    close(result.dissipation_w_m2, 250000.0, "Reversal must preserve dissipation");

    point.pressure_pa = 0.0;
    point.previous_elastic_slip_m = result.elastic_slip_m;
    result = law.Evaluate(point);
    check(!result.sliding && result.traction_pa == tyre::TangentialVector{} &&
          result.elastic_slip_m == tyre::TangentialVector{} && result.dissipation_w_m2 == 0.0,
          "Detachment must clear contact state");
}

void tables()
{
    const tyre::TabulatedFriction variable(
        {100000.0, 300000.0}, {0.0, 10.0}, {300.0, 340.0},
        {0.4, 0.5, 0.6, 0.7, 0.5, 0.6, 0.7, 0.8}
    );
    tyre::FrictionPoint point{200000.0, 1e8, 320.0, 0.01, {3.0, 4.0}, {}};
    auto result = variable.Evaluate(point);
    check(result.sliding && !result.extrapolation_limited, "Expected interpolation inside data");
    close(std::hypot(result.traction_pa[0], result.traction_pa[1]), 120000.0, "Trilinear value");
    const auto coefficient = variable.Interpolate(point.pressure_pa, 5.0, point.temperature_k);
    close(coefficient.derivative_pressure_pa, 5e-7, "Pressure derivative of friction coefficient");
    close(coefficient.derivative_speed_m_s, 0.02, "Speed derivative of friction coefficient");
    close(variable.Interpolate(point.pressure_pa, 12.0, point.temperature_k).derivative_speed_m_s,
          0.0, "Clamped table derivative");

    point.temperature_k = 350.0;
    result = variable.Evaluate(point);
    check(result.extrapolation_limited, "The data range limit should be exposed");
    close(std::hypot(result.traction_pa[0], result.traction_pa[1]), 130000.0, "Bounded temperature");

    const tyre::TabulatedFriction constant({0.0}, {0.0}, {300.0}, {0.65});
    const auto fixed = tyre::CoulombFriction(0.65).Evaluate(point);
    result = constant.Evaluate(point);
    check(result.traction_pa == fixed.traction_pa && result.elastic_slip_m == fixed.elastic_slip_m &&
          result.dissipation_w_m2 == fixed.dissipation_w_m2 && !result.extrapolation_limited,
          "A constant table must equal Coulomb friction");

    rejects([] { tyre::TabulatedFriction invalid({1.0, 1.0}, {0.0}, {300.0}, {0.5, 0.7}); },
            "Repeated knots should be rejected");
    rejects([] { tyre::TabulatedFriction invalid({0.0}, {0.0, 1.0}, {300.0}, {0.5}); },
            "Incomplete friction table should be rejected");
    rejects([&] { point.duration_s = 0.0; variable.Evaluate(point); },
            "A zero integration duration must be rejected");
}

} // namespace

int main()
{
    stick_and_slip();
    tables();
    std::cout << "Friction law: sticking, sliding, heat, detachment and table checks passed\n";
}
