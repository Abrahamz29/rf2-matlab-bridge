// M0 verifies the host/plugin boundary under static loading.
// The only new physical term is a frictionless, fixed, horizontal penalty plane.
#include <algorithm>
#include <cmath>
#include <cstdio>
#include <vector>

#include <FECore/FECoreKernel.h>
#include <FECore/FEException.h>
#include <FECore/FEGlobalMatrix.h>
#include <FECore/FEGlobalVector.h>
#include <FECore/FELinearSystem.h>
#include <FECore/FEModel.h>
#include <FECore/log.h>
#include <FECore/sdk.h>
#include <FECore/version.h>
#include <FEBioMech/FE3FieldElasticSolidDomain.h>
#include <FEBioMech/FEContactSurface.h>
#include <FEBioMech/FESolidAnalysis.h>
#include <FEBioMech/FESolidSolver2.h>

static_assert(FE_SDK_MAJOR_VERSION == 4 && FE_SDK_SUB_VERSION == 13,
              "Build the M0 plugin with FEBio 4.13 headers.");

namespace {

void report_once(const char* label, bool& reported)
{
    if (!reported) {
        std::puts(label);
        std::fflush(stdout);
        reported = true;
    }
}

class StaticSolver final : public FESolidSolver2 {
public:
    explicit StaticSolver(FEModel* model) : FESolidSolver2(model) {}

    bool InitStep(double time) override
    {
        if (GetFEModel()->GetCurrentStep()->m_nanalysis != FESolidAnalysis::STATIC) {
            feLogError("tyre-m0-solid supports static steps only.");
            return false;
        }
        return FESolidSolver2::InitStep(time);
    }

    bool Residual(std::vector<double>& residual) override
    {
        report_once("TYRE_M0_SOLVER_RESIDUAL", reported_);
        return FESolidSolver2::Residual(residual);
    }

private:
    bool reported_ = false;
};

class ThreeFieldDomain final : public FE3FieldElasticSolidDomain {
public:
    explicit ThreeFieldDomain(FEModel* model) : FE3FieldElasticSolidDomain(model) {}

    void InternalForces(FEGlobalVector& residual) override
    {
        report_once("TYRE_M0_DOMAIN_RESIDUAL", reported_residual_);
        FE3FieldElasticSolidDomain::InternalForces(residual);
    }

    void StiffnessMatrix(FELinearSystem& system) override
    {
        report_once("TYRE_M0_DOMAIN_TANGENT", reported_tangent_);
        FE3FieldElasticSolidDomain::StiffnessMatrix(system);
    }

private:
    bool reported_residual_ = false;
    bool reported_tangent_ = false;
};

class PlaneSurface final : public FEContactSurface {
public:
    explicit PlaneSurface(FEModel* model) : FEContactSurface(model) {}
    FEMaterialPoint* CreateMaterialPoint() override { return new FEContactMaterialPoint; }
};

class FixedPlane final : public FEContactInterface {
public:
    explicit FixedPlane(FEModel* model)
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
        if (!std::isfinite(penalty_) || penalty_ <= 0.0) {
            feLogError("tyre-m0-plane requires a positive finite penalty.");
            return false;
        }
        if (!primary_.Init() || !road_.Init() || !primary_.Nodes() || !road_.Nodes())
            return false;
        if (!horizontal(false)) {
            feLogError("tyre-m0-plane requires a horizontal secondary surface.");
            return false;
        }
        return true;
    }

    void Serialize(DumpStream& archive) override
    {
        FEContactInterface::Serialize(archive);
        primary_.Serialize(archive);
        road_.Serialize(archive);
    }

    void BuildMatrixProfile(FEGlobalMatrix& matrix) override
    {
        std::vector<int> lm;
        for (int i = 0; i < primary_.Elements(); ++i) {
            primary_.UnpackLM(primary_.Element(i), lm);
            matrix.build_add(lm);
        }
    }

    void LoadVector(FEGlobalVector& residual, const FETimeInfo&) override
    {
        const double z = plane_height();
        double load = 0.0, area = 0.0, depth = 0.0;
        std::vector<int> lm;
        for (int i = 0; i < primary_.Elements(); ++i) {
            auto& face = primary_.Element(i);
            std::vector<double> force(3 * face.Nodes(), 0.0);
            integrate(face, z, [&](const double* h, double da, double penetration) {
                const double df = penalty_ * penetration * da;
                for (int a = 0; a < face.Nodes(); ++a)
                    force[3 * a + 2] += h[a] * df;
                load += df;
                area += da;
                depth = std::max(depth, penetration);
            });
            primary_.UnpackLM(face, lm);
            residual.Assemble(face.m_node, lm, force);
        }
        std::printf("TYRE_M0_CONTACT_RESIDUAL Fz=%.17g area0=%.17g max_penetration=%.17g\n",
                    load, area, depth);
        if (load > 0.0) report_once("TYRE_M0_CONTACT_ACTIVE", reported_active_);
        std::fflush(stdout);
    }

    void StiffnessMatrix(FELinearSystem& system, const FETimeInfo&) override
    {
        const double z = plane_height();
        report_once("TYRE_M0_CONTACT_TANGENT", reported_tangent_);
        std::vector<int> lm;
        for (int i = 0; i < primary_.Elements(); ++i) {
            auto& face = primary_.Element(i);
            primary_.UnpackLM(face, lm);
            FEElementMatrix ke(face, lm);
            ke.zero();
            // FEBio uses K = -dR/du. Reference area and plane normal are constant.
            integrate(face, z, [&](const double* h, double da, double) {
                for (int a = 0; a < face.Nodes(); ++a)
                    for (int b = 0; b < face.Nodes(); ++b)
                        ke[3 * a + 2][3 * b + 2] += penalty_ * da * h[a] * h[b];
            });
            system.Assemble(ke);
        }
    }

private:
    // The secondary surface defines an infinite plane. Its nodes supply the
    // reference height only, so no road equations or road reactions are added.
    bool horizontal(bool current)
    {
        const double z = road_.Node(0).m_r0.z;
        const double tolerance = 1e-12 * std::max(1.0, std::abs(z));
        for (int i = 0; i < road_.Nodes(); ++i) {
            const auto& node = road_.Node(i);
            const double h = current ? node.m_rt.z : node.m_r0.z;
            if (!std::isfinite(h) || std::abs(h - z) > tolerance) return false;
        }
        return true;
    }

    double plane_height()
    {
        if (!horizontal(true))
            throw FEException("tyre-m0-plane does not support a moving road height.");
        return road_.Node(0).m_r0.z;
    }

    template <class Integrand>
    void integrate(FESurfaceElement& face, double z, Integrand add)
    {
        for (int q = 0; q < face.GaussPoints(); ++q) {
            const double penetration = z - primary_.Local2Global(face, q).z;
            if (!std::isfinite(penetration))
                throw FEException("Non-finite gap in tyre-m0-plane.");
            if (penetration <= 0.0) continue;
            const double da = primary_.jac0(face, q) * face.GaussWeights()[q];
            if (!std::isfinite(da) || da <= 0.0)
                throw FEException("Invalid reference area in tyre-m0-plane.");
            add(face.H(q), da, penetration);
        }
    }

    PlaneSurface primary_, road_;
    double penalty_ = 0.0;
    bool reported_tangent_ = false;
    bool reported_active_ = false;
    DECLARE_FECORE_CLASS();
};

BEGIN_FECORE_CLASS(FixedPlane, FEContactInterface)
    ADD_PARAMETER(penalty_, FE_RANGE_GREATER(0.0), "penalty");
END_FECORE_CLASS();

} // namespace

FECORE_PLUGIN unsigned int GetSDKVersion() { return FE_SDK_VERSION; }

void RegisterSteadyRolling(FECoreKernel& kernel);
void RegisterRollingContact(FECoreKernel& kernel);
void RegisterTransientContact(FECoreKernel& kernel);

FECORE_PLUGIN void PluginInitialize(FECoreKernel& kernel)
{
    FECoreKernel::SetInstance(&kernel);
    kernel.SetActiveModule("solid");
    REGISTER_FECORE_CLASS(StaticSolver, "tyre-m0-solid");
    REGISTER_FECORE_CLASS(ThreeFieldDomain, "tyre-m0-three-field");
    REGISTER_FECORE_CLASS(FixedPlane, "tyre-m0-plane");
    RegisterSteadyRolling(kernel);
    RegisterRollingContact(kernel);
    RegisterTransientContact(kernel);
}
