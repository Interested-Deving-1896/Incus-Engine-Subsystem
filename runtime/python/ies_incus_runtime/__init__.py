"""Incus runtime client maintained by Incus Engine Subsystem."""

from .client import IncusClient, IncusError

__all__ = ["IncusClient", "IncusError", "get_provider_metadata"]
__version__ = "0.1.4"

RUNTIME_API_MAJOR = 1
RUNTIME_API_MINOR = 0
PROVIDER_CAPABILITIES = (
    "incus_connection",
    "instance_lifecycle",
    "instance_exec_and_files",
    "images",
    "networks_storage_profiles_projects",
    "events_and_operations",
    "host_capabilities",
)


def get_provider_metadata() -> dict[str, object]:
    """Return the provider identity, API version, and supported capabilities."""
    return {
        "provider_id": "ies-incus-runtime",
        "package_version": __version__,
        "runtime_api_major": RUNTIME_API_MAJOR,
        "runtime_api_minor": RUNTIME_API_MINOR,
        "capabilities": list(PROVIDER_CAPABILITIES),
    }
