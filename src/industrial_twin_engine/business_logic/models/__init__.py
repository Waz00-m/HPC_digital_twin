"""Default built-in Digital Twin models across all 4 Pillars (Representation, Data Flow, Lifecycle, Intelligence)."""

from industrial_twin_engine.business_logic.models.connectivity_model import ConnectivityModel
from industrial_twin_engine.business_logic.models.constraints_governance_model import ConstraintsGovernanceModel
from industrial_twin_engine.business_logic.models.criticality_risk_model import CriticalityRiskModel
from industrial_twin_engine.business_logic.models.identity_model import IdentityModel
from industrial_twin_engine.business_logic.models.kpi_readiness_model import KPIReadinessModel
from industrial_twin_engine.business_logic.models.material_storage_model import MaterialStorageModel
from industrial_twin_engine.business_logic.models.simulation_model import PhysicalSimulationModel
from industrial_twin_engine.business_logic.models.state_lifecycle_model import StateLifecycleModel
from industrial_twin_engine.business_logic.models.telemetry_schema_model import TelemetrySchemaModel
from industrial_twin_engine.business_logic.models.topology_model import TopologyModel

DEFAULT_MODELS = (
    IdentityModel,
    TopologyModel,
    MaterialStorageModel,
    ConnectivityModel,
    TelemetrySchemaModel,
    StateLifecycleModel,
    ConstraintsGovernanceModel,
    CriticalityRiskModel,
    PhysicalSimulationModel,
    KPIReadinessModel,
)

__all__ = [
    "IdentityModel",
    "TopologyModel",
    "MaterialStorageModel",
    "ConnectivityModel",
    "TelemetrySchemaModel",
    "StateLifecycleModel",
    "ConstraintsGovernanceModel",
    "CriticalityRiskModel",
    "PhysicalSimulationModel",
    "KPIReadinessModel",
    "DEFAULT_MODELS",
]
