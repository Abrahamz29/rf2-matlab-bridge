// Lagrangian reference contact for a translating, prescribed road plane.
// FEBio advances the tyre in physical time. No circumferential history march is used.
#include <algorithm>
#include <array>
#include <cmath>
#include <cstdio>
#include <vector>

#include <FECore/FECoreKernel.h>
#include <FECore/FEException.h>
#include <FECore/FEGlobalMatrix.h>
#include <FECore/FEGlobalVector.h>
#include <FECore/FELinearSystem.h>
#include <FECore/FEModel.h>
#include <FEBioMech/FEContactSurface.h>

namespace {

class ReferenceSurface final : public FEContactSurface {
public:
    explicit ReferenceSurface(FEModel* model) : FEContactSurface(model) {}
    FEMaterialPoint* CreateMaterialPoint() override { return new FEContactMaterialPoint; }
};

struct QuadraturePoint {
    std::array<double, 4> shape;
    double area;
};

struct ContactState {
    vec3d position, slip, traction;
    mat3d derivative;
    bool closed = false, sliding = false;
};

struct Plane {
    vec3d normal, current, previous;

    vec3d tangential(const vec3d& vector) const { return vector - normal * (normal * vector); }
};

class LagrangePlane final : public FEContactInterface {
public:
    explicit LagrangePlane(FEModel* model) : FEContactInterface(model), primary_(model), road_(model)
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
        if (!primary_.Init() || !road_.Init() || !configure()) return false;
        slip_.assign(point_count_, vec3d(0, 0, 0));
        accepted_time_ = GetFEModel()->GetCurrentTime();
        connect();
        return true;
    }

    void Serialize(DumpStream& archive) override
    {
        FEContactInterface::Serialize(archive);
        primary_.Serialize(archive);
        road_.Serialize(archive);
        archive & accepted_time_ & slip_;
        if (archive.IsLoading() && !archive.IsShallow()) {
            if (!configure() || point_count_ != slip_.size())
                throw FEException("Cannot restore tyre-lagrange-plane quadrature and history.");
            connect();
        }
    }

    void BuildMatrixProfile(FEGlobalMatrix& matrix) override
    {
        std::vector<int> equations;
        for (int i = 0; i < primary_.Elements(); ++i) {
            primary_.UnpackLM(primary_.Element(i), equations);
            matrix.build_add(equations);
        }
    }

    void LoadVector(FEGlobalVector& residual, const FETimeInfo& time) override
    {
        const auto plane = road_plane();
        const bool advance = time.currentTime > accepted_time_;
        std::vector<int> equations;
        size_t offset = 0;
        for (int i = 0; i < primary_.Elements(); ++i) {
            auto& face = primary_.Element(i);
            std::vector<double> force(12, 0.0);
            for (const auto& point : quadrature_[i]) {
                const auto state = evaluate(face, point, plane, slip_[offset++], advance, false);
                for (int a = 0; a < 4; ++a) {
                    const vec3d value = state.traction * (point.area * point.shape[a]);
                    for (int j = 0; j < 3; ++j) force[3*a + j] += value(j);
                }
            }
            primary_.UnpackLM(face, equations);
            residual.Assemble(face.m_node, equations, force);
        }
    }

    void StiffnessMatrix(FELinearSystem& system, const FETimeInfo& time) override
    {
        if (mu_ > 0 && system.IsSymmetric())
            throw FEException("Frictional tyre-lagrange-plane requires symmetric_stiffness=0.");
        const auto plane = road_plane();
        const bool advance = time.currentTime > accepted_time_;
        std::vector<int> equations;
        size_t offset = 0;
        for (int i = 0; i < primary_.Elements(); ++i) {
            auto& face = primary_.Element(i);
            primary_.UnpackLM(face, equations);
            FEElementMatrix matrix(face, equations);
            matrix.zero();
            for (const auto& point : quadrature_[i]) {
                const auto state = evaluate(face, point, plane, slip_[offset++], advance, true);
                if (!state.closed) continue;
                for (int a = 0; a < 4; ++a)
                    for (int b = 0; b < 4; ++b) {
                        const double weight = point.area * point.shape[a] * point.shape[b];
                        for (int j = 0; j < 3; ++j)
                            for (int k = 0; k < 3; ++k)
                                matrix(3*a + j, 3*b + k) -= weight * state.derivative[j][k];
                    }
            }
            system.Assemble(matrix);
        }
    }

private:
    bool configure()
    {
        if (road_.Elements() != 1 || road_.Nodes() != 4 || primary_.Elements() == 0
            || angular_ < 1 || profile_ < 1 || !(kn_ > 0 && kt_ > 0 && mu_ >= 0)
            || !std::isfinite(kn_) || !std::isfinite(kt_) || !std::isfinite(mu_)) return false;
        quadrature_.assign(primary_.Elements(), {});
        point_count_ = 0;
        for (int i = 0; i < primary_.Elements(); ++i) {
            auto& face = primary_.Element(i);
            if (face.Nodes() != 4 || face.GaussPoints() != 4) return false;
            for (int x = 0; x < angular_; ++x)
                for (int y = 0; y < profile_; ++y)
                    for (int g = 0; g < 4; ++g) {
                        const double r = (2.0*x + 1 + face.gr(g))/angular_ - 1;
                        const double s = (2.0*y + 1 + face.gs(g))/profile_ - 1;
                        QuadraturePoint point;
                        double gr[4], gs[4];
                        face.shape_fnc(point.shape.data(), r, s);
                        face.shape_deriv(gr, gs, r, s);
                        vec3d dr(0, 0, 0), ds(0, 0, 0);
                        for (int a = 0; a < 4; ++a) {
                            const auto& node = GetMesh().Node(face.m_node[a]).m_r0;
                            dr += node * gr[a];
                            ds += node * gs[a];
                        }
                        point.area = (dr ^ ds).norm() * face.GaussWeights()[g] / angular_ / profile_;
                        if (!(point.area > 0 && std::isfinite(point.area))) return false;
                        quadrature_[i].push_back(point);
                        ++point_count_;
                    }
        }
        return true;
    }

    Plane road_plane()
    {
        const auto& face = road_.Element(0);
        const auto& a = GetMesh().Node(face.m_node[0]);
        const auto& b = GetMesh().Node(face.m_node[1]);
        const auto& c = GetMesh().Node(face.m_node[2]);
        vec3d normal = (b.m_r0 - a.m_r0) ^ (c.m_r0 - a.m_r0);
        if (!(normal.unit() > 0) || std::abs(normal.z) < 1e-10)
            throw FEException("tyre-lagrange-plane requires a nonvertical road plane.");
        if (normal.z < 0) normal = -normal;
        for (int i = 0; i < road_.Nodes(); ++i) {
            const auto& node = road_.Node(i);
            if (std::abs(normal * (node.m_r0 - a.m_r0)) > 1e-10
                || ((node.m_rt - node.m_r0) - (a.m_rt - a.m_r0)).norm() > 1e-9)
                throw FEException("tyre-lagrange-plane requires a planar road in pure translation.");
        }
        return {normal, a.m_rt, a.m_rp};
    }

    ContactState evaluate(const FESurfaceElement& face, const QuadraturePoint& point, const Plane& plane,
                          const vec3d& slip, bool advance, bool tangent)
    {
        ContactState result{};
        vec3d previous(0, 0, 0);
        for (int a = 0; a < 4; ++a) {
            const auto& node = GetMesh().Node(face.m_node[a]);
            result.position += node.m_rt * point.shape[a];
            previous += node.m_rp * point.shape[a];
        }
        const auto& normal = plane.normal;
        const double depth = normal * (plane.current - result.position);
        if (!std::isfinite(depth)) throw FEException("Non-finite gap in tyre-lagrange-plane.");
        if (depth <= 0) return result;

        const double pressure = kn_ * depth;
        const double limit = mu_ * pressure / kt_;
        const auto movement = plane.tangential((result.position - previous) - (plane.current - plane.previous));
        const double previous_depth = normal * (plane.previous - previous);
        // Linear entry interpolation excludes the part of the increment spent in flight.
        const double distance = depth - previous_depth;
        const bool entering = previous_depth < 0;
        const double fraction = advance ? (entering ? depth / distance : 1.0) : 0.0;
        const auto trial = slip + movement * fraction;
        const double length = trial.norm();
        result.closed = true;
        result.sliding = mu_ > 0 && length > limit;
        result.slip = mu_ == 0 ? vec3d(0, 0, 0) : (result.sliding ? trial * (limit / length) : trial);
        result.traction = normal * pressure - result.slip * kt_;
        if (!tangent) return result;

        const auto direction = result.sliding ? trial / length : vec3d(0, 0, 0);
        const double fraction_slope = advance && entering ? -previous_depth / (distance * distance) : 0;
        for (int k = 0; k < 3; ++k) {
            vec3d basis(0, 0, 0);
            basis(k) = 1;
            const double pressure_derivative = -kn_ * normal(k);
            auto derivative = normal * pressure_derivative;
            if (mu_ > 0) {
                const auto dt = plane.tangential(basis) * fraction - movement * (fraction_slope * normal(k));
                if (result.sliding) {
                    const auto ds = (dt - direction * (direction * dt)) * (pressure / length);
                    derivative -= (direction * pressure_derivative + ds) * mu_;
                } else derivative -= dt * kt_;
            }
            for (int j = 0; j < 3; ++j) result.derivative[j][k] = derivative(j);
        }
        return result;
    }

    void accept(double time)
    {
        if (time <= accepted_time_ || !IsActive()) return;
        const auto plane = road_plane();
        vec3d force(0, 0, 0), moment(0, 0, 0);
        double area = 0;
        size_t offset = 0, stick = 0, slide = 0;
        for (int i = 0; i < primary_.Elements(); ++i) {
            auto& face = primary_.Element(i);
            for (const auto& point : quadrature_[i]) {
                const auto state = evaluate(face, point, plane, slip_[offset], true, false);
                slip_[offset++] = state.slip;
                if (!state.closed) continue;
                const auto load = state.traction * point.area;
                force += load;
                moment += state.position ^ load;
                area += point.area;
                if (state.sliding) ++slide;
                else ++stick;
            }
        }
        accepted_time_ = time;
        std::printf("TYRE_LAGRANGE_CONTACT time=%.17g Fx=%.17g Fy=%.17g Fz=%.17g "
                    "Mx=%.17g My=%.17g Mz=%.17g area0=%.17g stick=%zu slip=%zu\n",
                    time, force.x, force.y, force.z, moment.x, moment.y, moment.z, area, stick, slide);
        std::fflush(stdout);
    }

    void connect()
    {
        if (connected_) return;
        // Resolve current interfaces from the model so callbacks never retain a deleted interface.
        // Commit before FEBio's own callback writes a restart archive.
        GetFEModel()->AddCallback([](FEModel* model, unsigned int event, void*) {
            for (int i = 0; i < model->SurfacePairConstraints(); ++i)
                if (auto* plane = dynamic_cast<LagrangePlane*>(model->SurfacePairConstraint(i))) {
                    if (event == CB_RESET) {
                        std::fill(plane->slip_.begin(), plane->slip_.end(), vec3d(0, 0, 0));
                        plane->accepted_time_ = model->GetCurrentTime();
                    } else plane->accept(model->GetCurrentTime());
                }
            return true;
        }, CB_MAJOR_ITERS | CB_RESET, nullptr, CallbackHandler::CB_ADD_FRONT);
        connected_ = true;
    }

    ReferenceSurface primary_, road_;
    std::vector<std::vector<QuadraturePoint>> quadrature_;
    std::vector<vec3d> slip_;
    size_t point_count_ = 0;
    double kn_ = 0, kt_ = 0, mu_ = 0, accepted_time_ = 0;
    int angular_ = 1, profile_ = 1;
    bool connected_ = false;
    DECLARE_FECORE_CLASS();
};

BEGIN_FECORE_CLASS(LagrangePlane, FEContactInterface)
    ADD_PARAMETER(kn_, FE_RANGE_GREATER(0.0), "penalty");
    ADD_PARAMETER(kt_, FE_RANGE_GREATER(0.0), "tangential_penalty");
    ADD_PARAMETER(mu_, FE_RANGE_GREATER_OR_EQUAL(0.0), "fric_coeff");
    ADD_PARAMETER(angular_, FE_RANGE_GREATER_OR_EQUAL(1), "angular_subdivisions");
    ADD_PARAMETER(profile_, FE_RANGE_GREATER_OR_EQUAL(1), "profile_subdivisions");
END_FECORE_CLASS();

} // namespace

void RegisterTransientContact(FECoreKernel& kernel)
{
    REGISTER_FECORE_CLASS(LagrangePlane, "tyre-lagrange-plane");
}
