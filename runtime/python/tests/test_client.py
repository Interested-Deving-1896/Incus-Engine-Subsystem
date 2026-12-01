"""Regression tests for the IES Incus runtime client."""

from unittest.mock import AsyncMock, patch

import pytest

import ies_incus_runtime.client as client_module
from ies_incus_runtime import IncusClient


def make_client() -> IncusClient:
    with patch.object(client_module, "_RemoteConnection", return_value=AsyncMock()):
        return IncusClient(socket_path="/fake.sock")


def test_default_remote_is_local() -> None:
    client = make_client()
    assert client._active == "local"
    assert client.list_remote_names() == ["local"]


def test_add_and_switch_remote() -> None:
    client = make_client()
    with patch.object(client_module, "_RemoteConnection", return_value=AsyncMock()):
        client.add_remote("prod", url="https://prod.example.com")
    client.set_remote("prod")
    assert client._active == "prod"


def test_unknown_remote_is_rejected() -> None:
    client = make_client()
    with pytest.raises(KeyError):
        client.set_remote("missing")


def test_local_remote_cannot_be_removed() -> None:
    client = make_client()
    with pytest.raises(ValueError):
        client.remove_remote("local")


def test_removing_active_remote_falls_back_to_local() -> None:
    client = make_client()
    with patch.object(client_module, "_RemoteConnection", return_value=AsyncMock()):
        client.add_remote("temporary", url="https://temporary.example.com")
    client.set_remote("temporary")
    client.remove_remote("temporary")
    assert client._active == "local"
    assert "temporary" not in client.list_remote_names()


def test_client_exports_stable_error_type() -> None:
    from ies_incus_runtime import IncusError

    assert issubclass(IncusError, Exception)


def test_public_incus_api_surface_is_available() -> None:
    required = {
        "list_instances", "create_instance", "delete_instance",
        "change_instance_state", "exec_instance", "push_file", "pull_file",
        "list_images", "list_networks", "list_storage_pools",
        "list_profiles", "list_projects", "list_operations",
        "stream_events", "get_host_resources",
    }
    assert required.issubset(set(dir(IncusClient)))


@pytest.mark.asyncio
async def test_close_closes_each_connection() -> None:
    connection = AsyncMock()
    with patch.object(client_module, "_RemoteConnection", return_value=connection):
        client = IncusClient(socket_path="/fake.sock")
    await client.aclose()
    connection.aclose.assert_awaited_once()


def test_remove_remote_closes_connection_outside_event_loop() -> None:
    connection = AsyncMock()
    with patch.object(client_module, "_RemoteConnection", return_value=connection):
        client = IncusClient(socket_path="/fake.sock")
        client.add_remote("temporary", url="https://temporary.example.com")
        client.remove_remote("temporary")
    connection.aclose.assert_awaited_once()


def test_provider_metadata_is_versioned_and_machine_readable() -> None:
    from ies_incus_runtime import get_provider_metadata

    metadata = get_provider_metadata()
    assert metadata["provider_id"] == "ies-incus-runtime"
    assert metadata["runtime_api_major"] == 1
    assert "instance_lifecycle" in metadata["capabilities"]
    assert "events_and_operations" in metadata["capabilities"]
