// M3. Steady rotation in a non-spinning, axle-centred frame.
// The solid is circumferentially homogeneous. The contact law is separate.
#include <algorithm>
#include <array>
#include <cmath>
#include <cstdio>
#include <set>
#include <vector>

#include <FECore/FECoreKernel.h>
#include <FECore/FEException.h>
#include <FECore/FEGlobalMatrix.h>
#include <FECore/FEGlobalVector.h>
#include <FECore/FELinearSystem.h>
#include <FECore/FEMesh.h>
#include <FECore/FEModel.h>
#include <FECore/log.h>
#include <FECore/units.h>
#include <FEBioMech/FE3FieldElasticSolidDomain.h>
#include <FEBioMech/FESolidAnalysis.h>
#include <FEBioMech/FESolidMaterial.h>
#include <FEBioMech/FESolidSolver2.h>

namespace {

class RollingSolver final : public FESolidSolver2 {
public:
    explicit RollingSolver(FEModel* model) : FESolidSolver2(model) {}
    bool InitStep(double time) override;
    double angular_speed() const { return omega_; }

    bool Residual(std::vector<double>& residual) override
    {
        if (!reported_) {
            std::puts("TYRE_ALE_SOLVER_RESIDUAL");
            reported_ = true;
        }
        return FESolidSolver2::Residual(residual);
    }

private:
    double omega_ = 0.0;
    bool reported_ = false;
    DECLARE_FECORE_CLASS();
};

BEGIN_FECORE_CLASS(RollingSolver, FESolidSolver2)
    ADD_PARAMETER(omega_, "angular_speed")->setUnits(UNIT_ANGULAR_VELOCITY);
END_FECORE_CLASS();

class SweepDomain final : public FE3FieldElasticSolidDomain {
public:
    explicit SweepDomain(FEModel* model) : FE3FieldElasticSolidDomain(model) {}

    bool prepare_sweep()
    {
        // Validate every material line against the reference sweep. A shared
        // ordered face at each end of each cell also closes the periodic seam.
        using Face = std::array<int, 4>;
        std::set<Face> starts, ends;
        const double pi = std::acos(-1.0);
        scales_.resize(Elements());
        for (int i = 0; i < Elements(); ++i) {
            auto& el = Element(i);
            if (!el.isActive() || el.Shape() != ET_HEX8 || el.GaussPoints() != 8) {
                feLogError("tyre-ale-three-field requires active, fully integrated HEX8 cells.");
                return false;
            }
            const auto& n = el.m_node;
            const Face start{n[0], n[3], n[7], n[4]};
            const Face end{n[1], n[2], n[6], n[5]};
            if (!starts.insert(start).second || !ends.insert(end).second) {
                feLogError("Duplicate circumferential face on element %d.", el.GetID());
                return false;
            }
            const auto& a = m_pMesh->Node(n[0]).m_r0;
            const auto& b = m_pMesh->Node(n[1]).m_r0;
            const double theta = std::atan2(a.y, -a.z);
            const double span = std::remainder(std::atan2(b.y, -b.z) - theta, 2 * pi);
            if (!(span > 0.0 && span < pi)) {
                feLogError("Invalid reference angular span on element %d.", el.GetID());
                return false;
            }
            for (int j = 0; j < 4; ++j) {
                const auto& p = m_pMesh->Node(start[j]).m_r0;
                const auto& q = m_pMesh->Node(end[j]).m_r0;
                const double r = std::hypot(p.y, p.z);
                const vec3d from(p.x, r * std::sin(theta), -r * std::cos(theta));
                const vec3d to(p.x, r * std::sin(theta + span), -r * std::cos(theta + span));
                if (!(r > 0.0 && (p - from).norm() < 1e-10 * r && (q - to).norm() < 1e-10 * r)) {
                    feLogError("Inconsistent x-axis sweep geometry on element %d.", el.GetID());
                    return false;
                }
            }
            scales_[i] = 2.0 / span;
        }
        if (starts.empty() || starts != ends) {
            feLogError("Each ALE domain must close around the entire circumference.");
            return false;
        }
        return true;
    }

    void InternalForces(FEGlobalVector& residual) override
    {
        FE3FieldElasticSolidDomain::InternalForces(residual);
        const auto* solver = current_solver();
        if (!solver) return;
        if (!reported_residual_) {
            std::puts("TYRE_ALE_DOMAIN_RESIDUAL");
            reported_residual_ = true;
        }
        const double omega = solver->angular_speed();
        if (omega == 0.0) return;
        if (!reported_spin_) {
            std::puts("TYRE_ALE_SPIN_ACTIVE");
            reported_spin_ = true;
        }
        // After integrating the convective acceleration by parts on each
        // closed material line, R_a += integral rho0 omega^2 N_a,theta x,theta dV0.
        std::vector<int> lm;
        std::vector<double> force(24);
        for (int i = 0; i < Elements(); ++i) {
            auto& el = Element(i);
            std::fill(force.begin(), force.end(), 0.0);
            std::array<vec3d, 8> relative;
            const vec3d origin = m_pMesh->Node(el.m_node[0]).m_rt;
            for (int a = 0; a < 8; ++a)
                relative[a] = m_pMesh->Node(el.m_node[a]).m_rt - origin;
            integrate(el, i, omega, [&](const double* gr, double weight) {
                vec3d dx(0, 0, 0);
                for (int b = 0; b < 8; ++b) dx += relative[b] * gr[b];
                for (int a = 0; a < 8; ++a) {
                    const vec3d f = dx * (weight * gr[a]);
                    force[3*a] += f.x;
                    force[3*a + 1] += f.y;
                    force[3*a + 2] += f.z;
                }
            });
            UnpackLM(el, lm);
            residual.Assemble(el.m_node, lm, force);
        }
    }

    void StiffnessMatrix(FELinearSystem& system) override
    {
        FE3FieldElasticSolidDomain::StiffnessMatrix(system);
        const auto* solver = current_solver();
        if (!solver) return;
        if (!reported_tangent_) {
            std::puts("TYRE_ALE_DOMAIN_TANGENT");
            reported_tangent_ = true;
        }
        const double omega = solver->angular_speed();
        if (omega == 0.0) return;
        std::vector<int> lm;
        for (int i = 0; i < Elements(); ++i) {
            auto& el = Element(i);
            UnpackLM(el, lm);
            FEElementMatrix ke(el, lm);
            ke.resize(24, 24);
            ke.zero();
            integrate(el, i, omega, [&](const double* gr, double weight) {
                // FEBio takes K = -dR/du; the reference measure is fixed.
                for (int a = 0; a < 8; ++a)
                    for (int b = 0; b < 8; ++b) {
                        const double kab = -weight * gr[a] * gr[b];
                        for (int d = 0; d < 3; ++d) ke[3*a + d][3*b + d] += kab;
                    }
            });
            system.Assemble(ke);
        }
    }

private:
    const RollingSolver* current_solver()
    {
        auto* step = GetFEModel()->GetCurrentStep();
        return step ? dynamic_cast<RollingSolver*>(step->GetFESolver()) : nullptr;
    }

    template <class Integrand>
    void integrate(FESolidElement& el, int i, double omega, Integrand add)
    {
        // The HEX8 first natural coordinate runs from -1 to +1 in angle.
        // Each of the two circumferential derivatives contributes 2/delta_theta.
        const double rate = omega * scales_.at(i);
        for (int q = 0; q < el.GaussPoints(); ++q) {
            const double rho = m_pMat->Density(*el.GetMaterialPoint(q));
            const double dv = detJ0(el, q) * el.GaussWeights()[q];
            const double weight = rho * dv * rate * rate;
            if (!(rho > 0.0 && dv > 0.0 && std::isfinite(weight)))
                throw FEException("Invalid reference mass or spin rate in tyre-ale-three-field.");
            add(el.Gr(q), weight);
        }
    }

    // Recomputed from reference geometry at each increment, including restarts.
    std::vector<double> scales_;
    bool reported_residual_ = false, reported_tangent_ = false, reported_spin_ = false;
};

bool RollingSolver::InitStep(double time)
{
    FEModel& model = *GetFEModel();
    if (model.GetCurrentStep()->m_nanalysis != FESolidAnalysis::STATIC) {
        feLogError("tyre-steady-rolling requires a STATIC step to avoid transient inertia.");
        return false;
    }
    if (!FESolidSolver2::InitStep(time)) return false; // evaluates load controllers
    if (!std::isfinite(omega_)) {
        feLogError("tyre-steady-rolling requires finite angular_speed in rad/s.");
        return false;
    }
    auto& mesh = model.GetMesh();
    int count = 0;
    for (int i = 0; i < mesh.Domains(); ++i) {
        auto* domain = dynamic_cast<SweepDomain*>(&mesh.Domain(i));
        if (domain) {
            if (!domain->prepare_sweep()) return false;
            ++count;
        }
    }
    if (!count) {
        feLogError("tyre-steady-rolling requires a tyre-ale-three-field domain.");
        return false;
    }
    std::printf("TYRE_ALE_INIT angular_speed=%.17g domains=%d\n", omega_, count);
    std::fflush(stdout);
    return true;
}

} // namespace

double RollingAngularSpeed(FEModel& model)
{
    auto* step = model.GetCurrentStep();
    auto* solver = step ? dynamic_cast<RollingSolver*>(step->GetFESolver()) : nullptr;
    return solver ? solver->angular_speed() : 0.0;
}

void RegisterSteadyRolling(FECoreKernel& kernel)
{
    REGISTER_FECORE_CLASS(RollingSolver, "tyre-steady-rolling");
    REGISTER_FECORE_CLASS(SweepDomain, "tyre-ale-three-field");
}
