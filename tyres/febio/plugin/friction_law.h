#pragma once

#include <algorithm>
#include <array>
#include <cmath>
#include <cstddef>
#include <limits>
#include <stdexcept>
#include <utility>
#include <vector>

namespace tyre {

using TangentialVector = std::array<double, 2>;

struct FrictionPoint {
    double pressure_pa;
    double tangential_stiffness_pa_per_m;
    double temperature_k;
    double duration_s;
    TangentialVector relative_velocity_m_s;
    TangentialVector previous_elastic_slip_m;
};

struct FrictionResult {
    TangentialVector traction_pa{};
    TangentialVector elastic_slip_m{};
    double dissipation_w_m2 = 0.0;
    bool sliding = false;
    bool extrapolation_limited = false;
};

class FrictionLaw {
public:
    virtual ~FrictionLaw() = default;
    virtual FrictionResult Evaluate(const FrictionPoint& point) const = 0;
};

inline FrictionResult CoulombReturn(const FrictionPoint& point, double coefficient)
{
    const double pressure = point.pressure_pa;
    const double stiffness = point.tangential_stiffness_pa_per_m;
    const double duration = point.duration_s;
    if (!(std::isfinite(coefficient) && coefficient >= 0.0 &&
          std::isfinite(pressure) && pressure >= 0.0 &&
          std::isfinite(stiffness) && stiffness > 0.0 &&
          std::isfinite(duration) && duration > 0.0)) {
        throw std::invalid_argument("Invalid Coulomb contact parameters");
    }

    TangentialVector trial{};
    for (std::size_t axis = 0; axis < trial.size(); ++axis) {
        trial[axis] = std::fma(point.relative_velocity_m_s[axis], duration,
                               point.previous_elastic_slip_m[axis]);
    }
    const double trial_norm = std::hypot(trial[0], trial[1]);
    const double limit = pressure * coefficient;
    if (!std::isfinite(trial_norm) || !std::isfinite(limit)) {
        throw std::invalid_argument("Non-finite tangential contact trial state");
    }
    FrictionResult result;
    if (pressure == 0.0) return result;

    // Track recoverable slip in metres. Only its plastic increment dissipates energy.
    const double elastic_limit = limit / stiffness;
    const double recoverable_norm = std::min(trial_norm, elastic_limit);
    result.sliding = trial_norm > elastic_limit;
    if (trial_norm > 0.0) {
        const double magnitude = result.sliding ? limit : stiffness * trial_norm;
        for (std::size_t axis = 0; axis < trial.size(); ++axis) {
            const double direction = trial[axis] / trial_norm;
            result.traction_pa[axis] = -magnitude * direction;
            result.elastic_slip_m[axis] = recoverable_norm * direction;
        }
        result.dissipation_w_m2 = magnitude * ((trial_norm - recoverable_norm) / duration);
        if (!std::isfinite(result.dissipation_w_m2)) {
            throw std::invalid_argument("Non-finite contact dissipation");
        }
    }
    return result;
}

class CoulombFriction final : public FrictionLaw {
public:
    explicit CoulombFriction(double coefficient) : coefficient_(coefficient)
    {
        if (!std::isfinite(coefficient_) || coefficient_ < 0.0) {
            throw std::invalid_argument("Friction coefficient must be finite and nonnegative");
        }
    }
    FrictionResult Evaluate(const FrictionPoint& point) const override
    {
        return CoulombReturn(point, coefficient_);
    }

private:
    double coefficient_;
};

class TabulatedFriction final : public FrictionLaw {
public:
    struct Coefficient {
        double value;
        double derivative_pressure_pa;
        double derivative_speed_m_s;
        bool extrapolation_limited;
    };

    // Dense table in pressure, speed, temperature order. Temperature varies fastest.
    TabulatedFriction(std::vector<double> pressure_pa, std::vector<double> speed_m_s,
                      std::vector<double> temperature_k, std::vector<double> coefficient)
        : pressure_(std::move(pressure_pa)), speed_(std::move(speed_m_s)),
          temperature_(std::move(temperature_k)), values_(std::move(coefficient))
    {
        check_axis(pressure_, 0.0);
        check_axis(speed_, 0.0);
        check_axis(temperature_, std::numeric_limits<double>::min());
        const auto values_per_pressure = values_.size() / pressure_.size();
        if (values_.size() % pressure_.size() != 0 ||
            values_per_pressure % speed_.size() != 0 ||
            values_per_pressure / speed_.size() != temperature_.size() ||
            std::any_of(values_.begin(), values_.end(), [](double value) {
                return !std::isfinite(value) || value < 0.0;
            })) {
            throw std::invalid_argument("Invalid table dimensions or friction coefficients");
        }
    }

    FrictionResult Evaluate(const FrictionPoint& point) const override
    {
        if (point.pressure_pa == 0.0) return CoulombReturn(point, 0.0);
        const double speed = std::hypot(point.relative_velocity_m_s[0], point.relative_velocity_m_s[1]);
        const auto coefficient = Interpolate(point.pressure_pa, speed, point.temperature_k);
        auto result = CoulombReturn(point, coefficient.value);
        result.extrapolation_limited = coefficient.extrapolation_limited;
        return result;
    }

    Coefficient Interpolate(double pressure_pa, double speed_m_s, double temperature_k) const
    {
        if (!(pressure_pa >= 0.0 && speed_m_s >= 0.0 && temperature_k > 0.0)) {
            throw std::invalid_argument("Invalid pressure, speed, or temperature for friction table");
        }
        const auto p = bracket(pressure_, pressure_pa);
        const auto v = bracket(speed_, speed_m_s);
        const auto t = bracket(temperature_, temperature_k);
        auto value = [&](std::size_t pi, std::size_t vi, std::size_t ti) {
            return values_[(pi * speed_.size() + vi) * temperature_.size() + ti];
        };
        auto blend = [](double a, double b, double weight) { return a + (b - a) * weight; };
        auto interpolate = [&](std::size_t pi, std::size_t vi) {
            return blend(value(pi, vi, t.low), value(pi, vi, t.high), t.weight);
        };
        const double c00 = interpolate(p.low, v.low);
        const double c01 = interpolate(p.low, v.high);
        const double c10 = interpolate(p.high, v.low);
        const double c11 = interpolate(p.high, v.high);
        const double low = blend(c00, c01, v.weight);
        const double high = blend(c10, c11, v.weight);
        const double dp = (p.high == p.low) ? 0.0 :
            (high - low) / (pressure_[p.high] - pressure_[p.low]);
        const double dv = (v.high == v.low) ? 0.0 :
            blend(c01 - c00, c11 - c10, p.weight) / (speed_[v.high] - speed_[v.low]);
        return {blend(low, high, p.weight), dp, dv, p.limited || v.limited || t.limited};
    }

private:
    struct Bracket {
        std::size_t low, high;
        double weight;
        bool limited;
    };

    static void check_axis(const std::vector<double>& axis, double minimum)
    {
        if (axis.empty() || !std::isfinite(axis.front()) || axis.front() < minimum) {
            throw std::invalid_argument("Invalid lower bound for friction table axis");
        }
        for (std::size_t i = 1; i < axis.size(); ++i) {
            if (!std::isfinite(axis[i]) || !(axis[i] > axis[i - 1])) {
                throw std::invalid_argument("Friction table axes must be strictly increasing and finite");
            }
        }
    }

    static Bracket bracket(const std::vector<double>& axis, double value)
    {
        if (!std::isfinite(value)) throw std::invalid_argument("Non-finite friction table input");
        if (value <= axis.front()) return {0, 0, 0.0, value < axis.front() && axis.size() > 1};
        const std::size_t last = axis.size() - 1;
        if (value >= axis.back()) return {last, last, 0.0, value > axis.back() && axis.size() > 1};
        const auto high = static_cast<std::size_t>(std::upper_bound(axis.begin(), axis.end(), value) - axis.begin());
        const auto low = high - 1;
        return {low, high, (value - axis[low]) / (axis[high] - axis[low]), false};
    }

    std::vector<double> pressure_, speed_, temperature_, values_;
};

} // namespace tyre
