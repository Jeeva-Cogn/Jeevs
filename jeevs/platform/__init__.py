"""The platform layer — one composition of the whole operating system.

Everything beneath this package is a contract or a component; this package
is where a *deployment* becomes real: the fifteen capability bundles over
the local providers (:mod:`.bundles`), their registration into the plugin
runtime and the governed binding of all 35 specialists to Prime
(:mod:`.assembly`), the production verifier and gate criteria
(:mod:`.verification`), the control-plane services — identity
(:mod:`.auth`), encrypted secrets (:mod:`.secrets`), layered settings
(:mod:`.settings`), projects/workspaces/sessions (:mod:`.managers`) — the
event stream bridge (:mod:`.events`), and the composition root itself
(:class:`JeevsPlatform`).

The FastAPI control plane (``jeevs.api``), the CLI (``jeevs.cli``), and
the SDK's local mode (``jeevs.sdk``) are three surfaces over this one
object. Nothing here modifies the frozen OS — the platform composes it.
"""

from jeevs.platform.assembly import (
    bind_governed_organization,
    register_bundles,
    standard_bundles,
)
from jeevs.platform.auth import SCOPES, ApiKeyService, AuditLog, AuthError, Identity
from jeevs.platform.events import EventStreamBridge, StreamedEvent
from jeevs.platform.managers import (
    ManagerError,
    ProjectManager,
    SessionManager,
    WorkspaceManager,
)
from jeevs.platform.platform import (
    JeevsPlatform,
    MissingCognition,
    Submission,
    default_provider_service,
    report_as_dict,
)
from jeevs.platform.secrets import SecretError, SecretsVault, generate_vault_key, redacted
from jeevs.platform.settings import SETTING_SCOPES, SettingsError, SettingsService
from jeevs.platform.verification import ClaimLedgerVerifier, EvidenceRequiredCriterion

__all__ = [
    "SCOPES",
    "SETTING_SCOPES",
    "ApiKeyService",
    "AuditLog",
    "AuthError",
    "ClaimLedgerVerifier",
    "EventStreamBridge",
    "EvidenceRequiredCriterion",
    "Identity",
    "JeevsPlatform",
    "ManagerError",
    "MissingCognition",
    "ProjectManager",
    "SecretError",
    "SecretsVault",
    "SessionManager",
    "SettingsError",
    "SettingsService",
    "StreamedEvent",
    "Submission",
    "WorkspaceManager",
    "bind_governed_organization",
    "default_provider_service",
    "generate_vault_key",
    "redacted",
    "register_bundles",
    "report_as_dict",
    "standard_bundles",
]
