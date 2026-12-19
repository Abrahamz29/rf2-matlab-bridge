// Steady contact on a kinematically prescribed plane in the axle frame.
// The primary surface consists of closed QUAD4 strips from mesh.py.
#include "friction_law.h"
#include <cstdio>
#include <limits>
#include <map>
#include <optional>
#include <FECore/FECoreKernel.h>
#include <FECore/FEException.h>
#include <FECore/FEGlobalMatrix.h>
#include <FECore/FEGlobalVector.h>
#include <FECore/FELinearSystem.h>
#include <FECore/FEMesh.h>
#include <FECore/FEModel.h>
#include <FECore/log.h>
#include <FEBioMech/FEContactSurface.h>

double RollingAngularSpeed(FEModel& model);

namespace {

using Vec2 = tyre::TangentialVector;

struct Sample {
    std::array<int, 4> local;
    std::array<double, 4> shape, derivative;
    double area, delta_theta;

    vec3d interpolate(const std::vector<vec3d>& nodes, const std::array<double, 4>& weights) const
    {
        vec3d value(0, 0, 0);
        for (int a = 0; a < 4; ++a) value += nodes[local[a]] * weights[a];
        return value;
    }
};

struct Strip {
    std::vector<int> nodes;
    std::vector<std::vector<Sample>> lanes;
    // Transient graph for one stiffness reformation. compact maps strip-local
    // node indices to rows of the contact matrix, or -1 outside its support.
    std::vector<int> active, compact;
};

struct RoadFrame {
    std::array<vec3d, 2> tangent;
    vec3d normal;
    double offset;

    double penetration(const vec3d& position) const { return offset - normal * position; }
    vec3d lift(const Vec2& shear) const { return tangent[0] * shear[0] + tangent[1] * shear[1]; }
};

struct Result {
    vec3d force{0, 0, 0};
    vec3d moment{0, 0, 0};
    double area = 0, penetration = 0, power = 0;
    int stick = 0, slip = 0, limited = 0;
};

class RollingSurface final : public FEContactSurface {
public:
    explicit RollingSurface(FEModel* model) : FEContactSurface(model) {}
    FEMaterialPoint* CreateMaterialPoint() override { return new FEContactMaterialPoint; }
    std::vector<int> equations(const std::vector<int>& nodes)
    {
        std::vector<int> lm;
        lm.reserve(nodes.size() * 3);
        for (int node : nodes) {
            const auto& id = m_pMesh->Node(node).m_ID;
            lm.insert(lm.end(), {id[m_dofX], id[m_dofY], id[m_dofZ]});
        }
        return lm;
    }
};

class RollingPlane final : public FEContactInterface {
public:
    explicit RollingPlane(FEModel* model)
        : FEContactInterface(model), primary_(model), road_(model)
    {
        primary_.SetContactInterface(this);
        road_.SetContactInterface(this);
        primary_.SetSibling(&road_);
        road_.SetSibling(&primary_);
    }

    FESurface* GetPrimarySurface() override { return &primary_; }
    FESurface* GetSecondarySurface() override { return &road_; }
    bool UseNodalIntegration() override { return false; }

    bool Init() override
    {
        if (!primary_.Init() || !road_.Init() || !primary_.Nodes() || !road_.Nodes())
            return false;
        if (!configure_table() || !valid_parameters()) {
            feLogError("Invalid tyre-ale-plane penalty, friction, temperature or velocity.");
            return false;
        }
        if (!build_strips()) {
            feLogError("tyre-ale-plane requires closed, positively swept QUAD4 strips.");
            return false;
        }
        return true;
    }

    void Serialize(DumpStream& archive) override
    {
        FEContactInterface::Serialize(archive);
        primary_.Serialize(archive);
        road_.Serialize(archive);
        if (archive.IsLoading() && !archive.IsShallow() && (!build_strips() || !configure_table()))
            throw FEException("Cannot reconstruct rolling contact strips on restart.");
    }

    void BuildMatrixProfile(FEGlobalMatrix& matrix) override
    {
        // FEBio 4.13 rebuilds the dynamic contact profile immediately before
        // each Newton stiffness reformation. An open sample resets the slip and
        // its derivatives. The union of closed QUAD4 supports therefore covers
        // all lanes, either direction and the entire upstream history.
        const auto frame = road_frame();
        for (auto& strip : strips_) {
            const auto nodes = positions(strip);
            strip.active.clear();
            strip.compact.assign(strip.nodes.size(), -1);
            for (const auto& lane : strip.lanes)
                for (const auto& sample : lane)
                    if (frame.penetration(sample.interpolate(nodes, sample.shape)) > 0)
                        for (int i : sample.local) strip.compact[i] = 0;
            for (size_t i = 0; i < strip.nodes.size(); ++i)
                if (strip.compact[i] >= 0) {
                    strip.compact[i] = static_cast<int>(strip.active.size());
                    strip.active.push_back(strip.nodes[i]);
                }
            if (strip.active.empty()) continue;
            auto lm = primary_.equations(strip.active);
            matrix.build_add(lm);
        }
    }

    void LoadVector(FEGlobalVector& residual, const FETimeInfo& time) override
    {
        const auto totals = assemble(&residual, nullptr);
        std::printf("TYRE_ALE_CONTACT_RESIDUAL Fx=%.17g Fy=%.17g Fz=%.17g Mx=%.17g "
                    "area0=%.17g max_penetration=%.17g stick=%d slip=%d dissipation_W=%.17g "
                    "time=%.17g limited=%d My=%.17g Mz=%.17g\n",
                    totals.force.x, totals.force.y, totals.force.z, totals.moment.x,
                    totals.area, totals.penetration, totals.stick, totals.slip, totals.power,
                    time.currentTime, totals.limited, totals.moment.y, totals.moment.z);
        std::fflush(stdout);
    }

    void StiffnessMatrix(FELinearSystem& system, const FETimeInfo&) override
    {
        if (system.IsSymmetric() && (mu_ > 0 || table_) && RollingAngularSpeed(*GetFEModel()) != 0.0)
            throw FEException("Frictional tyre-ale-plane requires symmetric_stiffness=0.");
        assemble(nullptr, &system);
        if (!reported_) {
            std::puts("TYRE_ALE_CONTACT_TANGENT");
            reported_ = true;
        }
    }

private:
    using Coefficient = tyre::TabulatedFriction::Coefficient;

    bool configure_table()
    {
        table_.reset();
        if (pressures_.empty() && speeds_.empty() && temperatures_.empty() && coefficients_.empty())
            return true;
        try {
            table_.emplace(pressures_, speeds_, temperatures_, coefficients_);
        } catch (const std::invalid_argument& error) {
            feLogError("%s", error.what());
            return false;
        }
        return true;
    }

    bool valid_parameters() const
    {
        return kn_ > 0 && std::isfinite(kn_) && mu_ >= 0 && std::isfinite(mu_)
            && kt_ >= 0 && std::isfinite(kt_) && ((mu_ == 0 && !table_) || kt_ > 0)
            && (!table_ || mu_ == 0)
            && temperature_ > 0 && std::isfinite(temperature_)
            && std::isfinite(road_x_) && std::isfinite(road_y_);
    }

    bool build_strips()
    {
        strips_.clear();
        if (subdivisions_ < 1 || profile_subdivisions_ < 1) return false;
        built_quadrature_ = {subdivisions_, profile_subdivisions_};
        const bool original_rule = subdivisions_ == 1 && profile_subdivisions_ == 1;
        using Edge = std::array<int, 2>;
        std::map<Edge, int> starts;
        for (int i = 0; i < primary_.Elements(); ++i) {
            auto& face = primary_.Element(i);
            if (face.Nodes() != 4 || face.GaussPoints() != 4) return false;
            Edge edge{face.m_node[0], face.m_node[3]};
            if (!starts.emplace(edge, i).second) return false;
        }
        while (!starts.empty()) {
            const Edge first = starts.begin()->first;
            Edge edge = first;
            std::vector<int> faces;
            Strip strip;
            do {
                auto it = starts.find(edge);
                if (it == starts.end()) return false;
                faces.push_back(it->second);
                strip.nodes.insert(strip.nodes.end(), edge.begin(), edge.end());
                const auto& n = primary_.Element(it->second).m_node;
                edge = {n[1], n[2]};
                starts.erase(it);
            } while (edge != first);
            if (faces.size() < 3 || faces.size() > std::numeric_limits<int>::max() / 6 / subdivisions_)
                return false;
            const int count = static_cast<int>(faces.size());
            strip.lanes.resize(2 * static_cast<size_t>(profile_subdivisions_));
            for (auto& lane : strip.lanes) lane.resize(2 * count * subdivisions_);
            for (int i = 0; i < count; ++i) {
                auto& face = primary_.Element(faces[i]);
                const auto& p = GetMesh().Node(face.m_node[0]).m_r0;
                const auto& q = GetMesh().Node(face.m_node[1]).m_r0;
                const double pi = std::acos(-1.0);
                const double span = std::remainder(std::atan2(q.y, -q.z) - std::atan2(p.y, -p.z),
                                                   2 * pi);
                if (!(span > 0 && span < pi)) return false;
                const int next = (i + 1) % count;
                for (int g = 0; g < 4; ++g) {
                    // FEBio quadrature order need not match material travel.
                    for (size_t across = 0; across < static_cast<size_t>(profile_subdivisions_); ++across) {
                        auto& lane = strip.lanes[2 * across + (face.gs(g) > 0)];
                        const double s = profile_subdivisions_ == 1 ? face.gs(g)
                            : (2.0 * across + 1 + face.gs(g)) / profile_subdivisions_ - 1;
                        for (int along = 0; along < subdivisions_; ++along) {
                            const int cell = i * subdivisions_ + along;
                            auto& sample = lane[2*cell + (face.gr(g) > 0)];
                            sample.local = {2*i, 2*next, 2*next + 1, 2*i + 1};
                            sample.delta_theta = span / (2 * subdivisions_);
                            if (original_rule) {
                                sample.area = primary_.jac0(face, g) * face.GaussWeights()[g];
                                for (int a = 0; a < 4; ++a) {
                                    sample.shape[a] = face.H(g)[a];
                                    sample.derivative[a] = face.Gr(g)[a] * (2 / span);
                                }
                            } else {
                                // Each profile abscissa follows its own material history.
                                // The gradients still use the full parent face.
                                const double r = (2.0 * along + 1 + face.gr(g)) / subdivisions_ - 1;
                                double gr[4], gs[4];
                                face.shape_fnc(sample.shape.data(), r, s);
                                face.shape_deriv(gr, gs, r, s);
                                vec3d dr(0, 0, 0), ds(0, 0, 0);
                                for (int a = 0; a < 4; ++a) {
                                    const auto& X = GetMesh().Node(face.m_node[a]).m_r0;
                                    dr += X * gr[a];
                                    ds += X * gs[a];
                                    sample.derivative[a] = gr[a] * (2 / span);
                                }
                                sample.area = (dr ^ ds).norm() * face.GaussWeights()[g]
                                            / subdivisions_ / profile_subdivisions_;
                            }
                            if (!(sample.area > 0 && std::isfinite(sample.area))) return false;
                        }
                    }
                }
            }
            strips_.push_back(std::move(strip));
        }
        return !strips_.empty();
    }

    RoadFrame road_frame()
    {
        // A rotation +gamma around Y gives n=(sin gamma,0,cos gamma).
        // e1 lies in XZ with positive X, e2 is the projection of +Y onto
        // the road, unchanged for camber. The secondary surface is prescribed.
        const auto& ids = road_.Element(0).m_node;
        const auto& a = GetMesh().Node(ids[0]).m_rt;
        const auto& b = GetMesh().Node(ids[1]).m_rt;
        const auto& c = GetMesh().Node(ids[2]).m_rt;
        vec3d n = (b - a) ^ (c - a);
        if (!(n.unit() > 0) || !(std::abs(n.z) > 1e-10))
            throw FEException("Invalid or vertical road plane in tyre-ale-plane.");
        if (n.z < 0) n = -n;
        const vec3d e1 = vec3d(n.z, 0, -n.x).normalized();
        const RoadFrame frame{{e1, n ^ e1}, n, n * a};
        for (int i = 0; i < road_.Nodes(); ++i)
            if (!(std::abs(frame.penetration(road_.Node(i).m_rt)) < 1e-10))
                throw FEException("tyre-ale-plane requires a planar secondary surface.");
        return frame;
    }

    std::vector<vec3d> positions(const Strip& strip)
    {
        std::vector<vec3d> nodes;
        nodes.reserve(strip.nodes.size());
        for (int id : strip.nodes) nodes.push_back(GetMesh().Node(id).m_rt);
        return nodes;
    }

    Result assemble(FEGlobalVector* residual, FELinearSystem* system)
    {
        if (!valid_parameters()) throw FEException("Invalid rolling contact parameters.");
        if (built_quadrature_ != std::array<int, 2>{subdivisions_, profile_subdivisions_})
            throw FEException("Rolling contact subdivisions must stay constant during the analysis.");
        // There is no road unknown or reaction equation. Printed forces
        // and moments act on the tyre about the axle-frame origin.
        const auto frame = road_frame();
        const double omega = RollingAngularSpeed(*GetFEModel());
        Result totals;
        for (auto& strip : strips_) {
            // Trial residuals always scan the full surface, including changes
            // in the contact set during line searches or quasi-Newton updates.
            if (system && strip.compact.size() != strip.nodes.size())
                throw FEException("Missing rolling contact matrix profile.");
            const auto nodes = positions(strip);
            auto lm = primary_.equations(system ? strip.active : strip.nodes);
            std::vector<double> force(3 * strip.nodes.size(), 0.0);
            FEElementMatrix ke;
            if (system && !strip.active.empty()) {
                const int size = static_cast<int>(lm.size());
                ke.resize(size, size);
                ke.SetIndices(lm);
                ke.SetNodes(strip.active);
                ke.zero();
            }
            for (const auto& lane : strip.lanes)
                march(strip, lane, nodes, frame, omega, force, system ? &ke : nullptr, totals);
            if (system && check_tangent_) verify(strip, nodes, frame, omega, ke);
            if (system && !strip.active.empty()) system->Assemble(ke);
            if (residual) residual->Assemble(strip.nodes, lm, force);
        }
        return totals;
    }

    void verify(const Strip& strip, const std::vector<vec3d>& nodes, const RoadFrame& frame, double omega,
                const FEElementMatrix& ke) const
    {
        // A central difference on local copies never changes the model or the
        // history. Report active-set changes separately at nonsmooth switches.
        constexpr double h = 1e-9;
        const int n = static_cast<int>(nodes.size()) * 3;
        std::vector<double> direction(n), plus(n, 0), minus(n, 0);
        for (int j = 0; j < n; ++j) direction[j] = std::sin(1.37 * (j + 1));
        auto perturb = [&](double delta, std::vector<double>& force) {
            auto points = nodes;
            for (int j = 0; j < n; j += 3)
                points[j/3] += vec3d(direction[j], direction[j+1], direction[j+2]) * delta;
            Result result;
            for (const auto& lane : strip.lanes)
                march(strip, lane, points, frame, omega, force, nullptr, result);
            return result;
        };
        const auto a = perturb(h, plus);
        const auto b = perturb(-h, minus);
        if (a.area == 0 && b.area == 0) return;
        double error[2]{}, scale[2]{};
        for (int i = 0; i < n; i += 3) {
            vec3d analytic, numeric;
            for (int k = 0; k < 3; ++k) {
                const int row = strip.compact[i/3];
                if (row >= 0)
                    for (int j = 0; j < n; ++j) {
                        const int col = strip.compact[j/3];
                        if (col >= 0) analytic(k) += ke[3*row+k][3*col+j%3] * direction[j];
                    }
                numeric(k) = (minus[i+k] - plus[i+k]) / (2 * h);
            }
            for (int k = 0; k < 3; ++k) {
                const vec3d& basis = (k == 2 ? frame.normal : frame.tangent[k]);
                const int axis = (k == 2 ? 1 : 0);
                error[axis] = std::max(error[axis], std::abs(basis * (numeric - analytic)));
                scale[axis] = std::max(scale[axis], std::abs(basis * numeric));
            }
        }
        std::printf("TYRE_ALE_TANGENT_CHECK shear_relative=%.17g normal_relative=%.17g "
                    "shear_error_N_m=%.17g normal_error_N_m=%.17g same_counts=%d\n",
                    error[0] / std::max(1.0, scale[0]), error[1] / std::max(1.0, scale[1]),
                    error[0], error[1], a.stick == b.stick && a.slip == b.slip && a.area == b.area);
    }

    void march(const Strip& strip, const std::vector<Sample>& lane, const std::vector<vec3d>& nodes,
               const RoadFrame& frame, double omega, std::vector<double>& force, FEElementMatrix* ke,
               Result& totals) const
    {
        // No trial state survives a residual or tangent evaluation. Start at
        // an open point so a contact patch crossing the mesh seam is continuous.
        const bool friction = omega != 0 && (mu_ > 0 || table_);
        const int n = static_cast<int>(lane.size());
        int start = 0;
        if (friction) {
            while (start < n &&
                   frame.penetration(lane[start].interpolate(nodes, lane[start].shape)) > 0) ++start;
            if (start == n) throw FEException("Rolling contact lane has no open entry point.");
        }
        Vec2 slip{};
        std::vector<Vec2> derivative(ke ? 3 * strip.active.size() : 0);
        bool previous_contact = false;
        for (int i = 0; i < n; ++i) {
            const auto& sample = lane[(start + n + (omega < 0 ? -i : i)) % n];
            const vec3d position = sample.interpolate(nodes, sample.shape);
            const double depth = frame.penetration(position);
            if (!std::isfinite(depth)) throw FEException("Non-finite contact gap.");
            if (depth <= 0) {
                if (previous_contact) {
                    slip = {};
                    std::fill(derivative.begin(), derivative.end(), Vec2{});
                }
                previous_contact = false;
                continue;
            }
            previous_contact = true;
            const double pressure = kn_ * depth;
            if (!std::isfinite(pressure)) throw FEException("Non-finite contact pressure.");
            tyre::FrictionResult result;
            Coefficient coefficient{mu_, 0, 0, false};
            tyre::FrictionPoint point{pressure, kt_, temperature_, 0.0, {}, slip};
            if (friction) {
                const vec3d velocity = sample.interpolate(nodes, sample.derivative) * omega;
                point.relative_velocity_m_s = {frame.tangent[0] * velocity - road_x_,
                                               frame.tangent[1] * velocity - road_y_};
                point.duration_s = sample.delta_theta / std::abs(omega);
                try {
                    if (table_) {
                        const auto& v = point.relative_velocity_m_s;
                        coefficient = table_->Interpolate(pressure, std::hypot(v[0], v[1]), temperature_);
                        if (coefficient.extrapolation_limited) ++totals.limited;
                    }
                    result = tyre::CoulombReturn(point, coefficient.value);
                } catch (const std::invalid_argument& error) {
                    throw FEException(error.what());
                }
                slip = result.elastic_slip_m;
                if (result.sliding) ++totals.slip;
                else ++totals.stick;
            }
            const vec3d f = (frame.lift(result.traction_pa) + frame.normal * pressure) * sample.area;
            for (int a = 0; a < 4; ++a) {
                const int row = 3 * sample.local[a];
                force[row] += sample.shape[a] * f.x;
                force[row + 1] += sample.shape[a] * f.y;
                force[row + 2] += sample.shape[a] * f.z;
            }
            totals.force += f;
            totals.moment += position ^ f;
            totals.area += sample.area;
            totals.penetration = std::max(totals.penetration, depth);
            totals.power += sample.area * result.dissipation_w_m2;
            if (ke) {
                Sample reduced = sample;
                for (int& index : reduced.local) {
                    index = strip.compact[index];
                    if (index < 0)
                        throw FEException("Rolling contact support changed during matrix assembly.");
                }
                tangent(reduced, frame, point, coefficient, result.sliding, omega, derivative, *ke);
            }
        }
    }

    void tangent(const Sample& p, const RoadFrame& frame, const tyre::FrictionPoint& point,
                 const Coefficient& coefficient, bool sliding,
                 double omega, std::vector<Vec2>& ds, FEElementMatrix& ke) const
    {
        // K = -dR/du. Normal penalty per reference area, constant plane normal.
        for (int a = 0; a < 4; ++a)
            for (int b = 0; b < 4; ++b) {
                const double k = kn_ * p.area * p.shape[a] * p.shape[b];
                for (int i = 0; i < 3; ++i)
                    for (int j = 0; j < 3; ++j)
                        ke[3*p.local[a]+i][3*p.local[b]+j] += k * frame.normal(i) * frame.normal(j);
            }
        if (point.duration_s == 0) return;

        // Differentiate the trial slip, carrying all upstream sensitivities.
        for (int b = 0; b < 4; ++b)
            for (int axis = 0; axis < 2; ++axis)
                for (int j = 0; j < 3; ++j)
                    ds[3*p.local[b] + j][axis] += point.duration_s * omega * p.derivative[b]
                                                  * frame.tangent[axis](j);
        if (sliding) {
            // Return to s=(mu p/k_t) t/|t|. Include the pressure derivative
            // and the change of direction of trial slip t.
            Vec2 direction;
            for (int a = 0; a < 2; ++a)
                direction[a] = std::fma(point.relative_velocity_m_s[a], point.duration_s,
                                        point.previous_elastic_slip_m[a]);
            const double length = std::hypot(direction[0], direction[1]);
            for (auto& v : direction) v /= length;
            const double scale = (coefficient.value * point.pressure_pa / kt_) / length;
            for (auto& d : ds) {
                const double dot = d[0] * direction[0] + d[1] * direction[1];
                for (int a = 0; a < 2; ++a) d[a] = scale * (d[a] - direction[a] * dot);
            }
            // d(mu p) = (mu + p mu,p) dp + p mu,v d|v| at fixed temperature.
            const double dp = coefficient.value + point.pressure_pa * coefficient.derivative_pressure_pa;
            const auto& v = point.relative_velocity_m_s;
            const double speed = std::hypot(v[0], v[1]);
            const double dv = speed > 0 ? point.pressure_pa * coefficient.derivative_speed_m_s / speed : 0;
            const vec3d velocity = frame.lift(v);
            for (int b = 0; b < 4; ++b) {
                const vec3d gradient = velocity * ((dv * omega / kt_) * p.derivative[b])
                                     - frame.normal * ((dp * kn_ / kt_) * p.shape[b]);
                for (int a = 0; a < 2; ++a)
                    for (int j = 0; j < 3; ++j)
                        ds[3*p.local[b]+j][a] += gradient(j) * direction[a];
            }
        }
        for (int a = 0; a < 4; ++a) {
            const int row = 3 * p.local[a];
            const double weight = kt_ * p.area * p.shape[a];
            for (int j = 0; j < static_cast<int>(ds.size()); ++j) {
                const vec3d gradient = frame.lift(ds[j]) * weight;
                for (int i = 0; i < 3; ++i) ke[row+i][j] += gradient(i);
            }
        }
    }

    RollingSurface primary_, road_;
    std::vector<Strip> strips_;
    std::vector<double> pressures_, speeds_, temperatures_, coefficients_;
    std::optional<tyre::TabulatedFriction> table_;
    int subdivisions_ = 1, profile_subdivisions_ = 1;
    std::array<int, 2> built_quadrature_{};
    double kn_ = 0, kt_ = 0, mu_ = 0, temperature_ = 323.15, road_x_ = 0, road_y_ = 0;
    bool reported_ = false, check_tangent_ = false;
    DECLARE_FECORE_CLASS();
};

BEGIN_FECORE_CLASS(RollingPlane, FEContactInterface)
    ADD_PARAMETER(kn_, "penalty");
    ADD_PARAMETER(kt_, "tangential_penalty");
    ADD_PARAMETER(mu_, "fric_coeff");
    ADD_PARAMETER(temperature_, "temperature_k");
    ADD_PARAMETER(road_x_, "road_x");
    ADD_PARAMETER(road_y_, "road_y");
    ADD_PARAMETER(check_tangent_, "check_tangent");
    ADD_PARAMETER(subdivisions_, FE_RANGE_GREATER_OR_EQUAL(1), "angular_subdivisions");
    ADD_PARAMETER(profile_subdivisions_, FE_RANGE_GREATER_OR_EQUAL(1), "profile_subdivisions");
    ADD_PARAMETER(pressures_, "friction_pressure_pa");
    ADD_PARAMETER(speeds_, "friction_speed_m_s");
    ADD_PARAMETER(temperatures_, "friction_temperature_k");
    ADD_PARAMETER(coefficients_, "friction_coefficients");
END_FECORE_CLASS();

} // namespace

void RegisterRollingContact(FECoreKernel& kernel)
{
    REGISTER_FECORE_CLASS(RollingPlane, "tyre-ale-plane");
}
