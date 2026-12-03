"""Regression tests for the IES Incus runtime client."""

import ssl
from unittest.mock import AsyncMock, Mock, patch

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


def test_remote_tls_verification_defaults_to_system_trust() -> None:
    with patch.object(client_module.httpx, "AsyncClient") as async_client:
        client_module._RemoteConnection("secure", url="https://incus.example.test")
    assert async_client.call_args.kwargs["verify"] is True


def test_remote_tls_verification_accepts_explicit_ca_bundle() -> None:
    context = ssl.create_default_context()
    with (
        patch.object(
            client_module.ssl, "create_default_context", return_value=context
        ) as create_context,
        patch.object(client_module.httpx, "AsyncClient") as async_client,
    ):
        client_module._RemoteConnection(
            "secure", url="https://incus.example.test", tls_ca="/etc/ssl/incus-ca.pem"
        )
    create_context.assert_called_once_with(cafile="/etc/ssl/incus-ca.pem")
    assert async_client.call_args.kwargs["verify"] is context


def test_remote_requires_client_certificate_and_key_together() -> None:
    with (
        patch.object(client_module.httpx, "AsyncClient") as async_client,
        pytest.raises(ValueError, match="Both tls_cert and tls_key"),
    ):
        client_module._RemoteConnection(
            "secure", url="https://incus.example.test", tls_cert="/tmp/client.crt"
        )
    async_client.assert_not_called()


@pytest.mark.asyncio
async def test_remote_request_returns_incus_metadata() -> None:
    response = Mock()
    response.status_code = 200
    response.json.return_value = {"type": "sync", "metadata": {"name": "demo"}}
    http = AsyncMock()
    http.request.return_value = response
    with patch.object(client_module.httpx, "AsyncClient", return_value=http):
        connection = client_module._RemoteConnection(
            "test", url="https://incus.example.test"
        )
    result = await connection.request("GET", "/1.0/instances/demo")
    assert result == {"name": "demo"}
    http.request.assert_awaited_once_with("GET", "/1.0/instances/demo")


@pytest.mark.asyncio
async def test_remote_request_raises_typed_error_for_incus_api_failure() -> None:
    response = Mock()
    response.status_code = 403
    response.json.return_value = {
        "type": "error",
        "error": "not authorized",
        "error_code": 403,
    }
    http = AsyncMock()
    http.request.return_value = response
    with patch.object(client_module.httpx, "AsyncClient", return_value=http):
        connection = client_module._RemoteConnection(
            "test", url="https://incus.example.test"
        )
    with pytest.raises(client_module.IncusError, match="not authorized") as error:
        await connection.request("GET", "/1.0/instances")
    assert error.value.status_code == 403


@pytest.mark.asyncio
async def test_remote_request_handles_non_json_success_response() -> None:
    response = Mock()
    response.status_code = 200
    response.json.side_effect = ValueError("not JSON")
    http = AsyncMock()
    http.request.return_value = response
    with patch.object(client_module.httpx, "AsyncClient", return_value=http):
        connection = client_module._RemoteConnection(
            "test", url="https://incus.example.test"
        )
    assert await connection.request("GET", "/1.0/instances/demo/logs") == {}
    response.raise_for_status.assert_called_once_with()


@pytest.mark.asyncio
async def test_remote_request_propagates_http_transport_failures() -> None:
    http = AsyncMock()
    http.request.side_effect = client_module.httpx.ConnectError(
        "connection refused"
    )
    with patch.object(client_module.httpx, "AsyncClient", return_value=http):
        connection = client_module._RemoteConnection(
            "test", url="https://incus.example.test"
        )
    with pytest.raises(client_module.httpx.ConnectError, match="connection refused"):
        await connection.request("GET", "/1.0")

