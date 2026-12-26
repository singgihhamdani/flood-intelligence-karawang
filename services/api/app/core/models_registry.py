"""Central import registry so Alembic and SQLAlchemy metadata register all ORM models."""

from app.modules.areas.models import AdministrativeArea
from app.modules.audit.models import AuditLog
from app.modules.auth.models import Role, User, UserRole, UserSession
from app.modules.catalog.models import (
    AnalysisRun,
    AnalysisRunInput,
    DataAsset,
    DataQualityCheck,
    Dataset,
    MapLayer,
    Methodology,
)
from app.modules.events.models import FloodEvent, FloodEventArea
from app.modules.exposure.models import ExposureFeature, ExposureResult
from app.modules.hotspots.models import (
    InundationHotspot,
    InundationHotspotArea,
    InundationHotspotEvidence,
    InundationHotspotReview,
)
from app.modules.hydrology.models import HydrologicalUnit
from app.modules.jobs.models import ProcessingJob, ProcessingLog
from app.modules.rainfall.models import RainfallObservation
from app.modules.reference.models import Building, CriticalFacility, PopulationGrid, River
from app.modules.regions.models import Region
from app.modules.scenarios.models import FloodScenario, FloodScenarioFrame

__all__ = [
    "AdministrativeArea",
    "AnalysisRun",
    "AnalysisRunInput",
    "AuditLog",
    "Building",
    "CriticalFacility",
    "DataAsset",
    "DataQualityCheck",
    "Dataset",
    "ExposureFeature",
    "ExposureResult",
    "FloodEvent",
    "FloodEventArea",
    "FloodScenario",
    "FloodScenarioFrame",
    "HydrologicalUnit",
    "InundationHotspot",
    "InundationHotspotArea",
    "InundationHotspotEvidence",
    "InundationHotspotReview",
    "MapLayer",
    "Methodology",
    "PopulationGrid",
    "ProcessingJob",
    "ProcessingLog",
    "RainfallObservation",
    "Region",
    "River",
    "Role",
    "User",
    "UserRole",
    "UserSession",
]
