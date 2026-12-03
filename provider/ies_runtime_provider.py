#!/usr/bin/env python3
"""Fail-closed, local-only IES Runtime Contract v1 provider.

Only instances.inspect is implemented. All mutation operations remain unsupported.
The service exposes HTTP semantics over a Unix-domain socket and authorizes every
operation using Linux peer credentials plus a root-owned JSON scope policy.
"""
from __future__ import annotations

import hashlib
import http.client
import json
import os
import re
import socket
import socketserver
import sqlite3
import stat
import sys
import threading
import uuid
from datetime import datetime, timedelta, timezone
from http.server import BaseHTTPRequestHandler
from pathlib import Path
from contextlib import contextmanager
from urllib.parse import quote, urlencode

CONTRACT = "1.0.0"
PROVIDER_ID = "incus-local"
OPERATIONS = {
    "images.resolve": "ies.images.resolve",
    "images.publish": "ies.images.publish",
    "instances.inspect": "ies.instances.inspect",
    "instances.create": "ies.instances.create",
    "instances.start": "ies.instances.start",
    "instances.stop": "ies.instances.stop",
    "instances.delete": "ies.instances.delete",
}
SUPPORTED = {"instances.inspect"}
MAX_BODY = 1024 * 1024
NAME_RE = re.compile(r"^[A-Za-z0-9][A-Za-z0-9_.-]{0,62}$")


def utcnow():
    return datetime.now(timezone.utc).isoformat().replace("+00:00", "Z")


def canonical_digest(value):
    payload = json.dumps(value, sort_keys=True, separators=(",", ":")).encode()
    return "sha256:" + hashlib.sha256(payload).hexdigest()


class ProviderError(Exception):
    def __init__(self, code, message, status=400, retryable=False):
        super().__init__(message)
        self.code, self.status, self.retryable = code, status, retryable


class Policy:
    """UID-to-scope allowlist. Policy files must not be writable by group/other."""

    def __init__(self, path):
        self.path = Path(path)
        info = self.path.stat()
        if not stat.S_ISREG(info.st_mode) or stat.S_IMODE(info.st_mode) & 0o022:
            raise ValueError("policy must be a regular file not writable by group/other")
        if info.st_uid not in (0, os.geteuid()):
            raise ValueError("policy must be owned by root or the service uid")
        raw = json.loads(self.path.read_text(encoding="utf-8"))
        principals = raw.get("principals")
        if not isinstance(principals, list):
            raise ValueError("policy principals must be a list")
        self.scopes = {}
        for item in principals:
            if not isinstance(item, dict) or not isinstance(item.get("uid"), int):
                raise ValueError("each principal requires an integer uid")
            scopes = item.get("scopes")
            if not isinstance(scopes, list) or not all(isinstance(x, str) for x in scopes):
                raise ValueError("principal scopes must be a string list")
            self.scopes[item["uid"]] = set(scopes)

    def authorize(self, uid, scope):
        return scope in self.scopes.get(uid, set())


class UnixHTTPConnection(http.client.HTTPConnection):
    def __init__(self, socket_path, timeout):
        super().__init__("localhost", timeout=timeout)
        self.socket_path = socket_path

    def connect(self):
        self.sock = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
        self.sock.settimeout(self.timeout)
        self.sock.connect(self.socket_path)


class IncusClient:
    """Read-only Incus API client. It never invokes a shell or Incus CLI."""

    def __init__(self, socket_path="/var/lib/incus/unix.socket"):
        self.socket_path = socket_path

    def is_available(self):
        connection = UnixHTTPConnection(self.socket_path, timeout=0.25)
        try:
            connection.connect()
            return True
        except OSError:
            return False
        finally:
            connection.close()

    def inspect_instance(self, project, instance, timeout):
        query = urlencode({"project": project})
        path = f"/1.0/instances/{quote(instance, safe='')}?" + query
        connection = UnixHTTPConnection(self.socket_path, timeout)
        try:
            connection.request("GET", path, headers={"Accept": "application/json"})
            response = connection.getresponse()
            raw = response.read(MAX_BODY)
            if response.status == 404:
                raise ProviderError("RESOURCE_NOT_FOUND", "Incus instance not found", 404)
            if response.status < 200 or response.status >= 300:
                raise ProviderError("PROVIDER_UNAVAILABLE", "Incus API request failed", 503, True)
            envelope = json.loads(raw.decode("utf-8"))
            if envelope.get("type") != "sync" or envelope.get("status") != "Success":
                raise ProviderError("PROVIDER_UNAVAILABLE", "Incus API did not return a successful sync response", 503, True)
            metadata = envelope.get("metadata")
            if not isinstance(metadata, dict):
                raise ProviderError("INTERNAL_ERROR", "Incus API response metadata is malformed", 502)
            return metadata
        except (OSError, http.client.HTTPException, UnicodeDecodeError, json.JSONDecodeError) as exc:
            raise ProviderError("PROVIDER_UNAVAILABLE", "Unable to read the local Incus API", 503, True) from exc
        finally:
            connection.close()


class RuntimeProvider:
    def __init__(self, policy, database, incus, socket_path):
        self.policy = policy
        self.database = str(database)
        self.incus = incus
        self.socket_path = socket_path
        self.lock = threading.RLock()
        Path(self.database).parent.mkdir(parents=True, exist_ok=True)
        with self._db() as db:
            db.execute("""CREATE TABLE IF NOT EXISTS operations (
                request_id TEXT PRIMARY KEY,
                principal_uid INTEGER NOT NULL,
                idempotency_key TEXT NOT NULL,
                body_digest TEXT NOT NULL,
                response_json TEXT NOT NULL,
                UNIQUE(principal_uid, idempotency_key)
            )""")

    @contextmanager
    def _db(self):
        db = sqlite3.connect(self.database, timeout=10)
        db.row_factory = sqlite3.Row
        try:
            yield db
            db.commit()
        except Exception:
            db.rollback()
            raise
        finally:
            db.close()

    def _incus_available(self):
        probe = getattr(self.incus, "is_available", None)
        return True if probe is None else bool(probe())

    def descriptor(self):
        now = datetime.now(timezone.utc)
        available = self._incus_available()
        return {
            "contract_version": CONTRACT,
            "provider_id": PROVIDER_ID,
            "provider_version": "0.1.0",
            "service_state": "ready" if available else "degraded",
            "capabilities_path": "/v1/capabilities",
            "transports": [{
                "kind": "unix-domain-socket-json",
                "endpoint": self.socket_path,
                "peer_credentials_required": True
            }],
            "issued_at": now.isoformat().replace("+00:00", "Z"),
            "expires_at": (now + timedelta(minutes=5)).isoformat().replace("+00:00", "Z")
        }

    def capabilities(self):
        now = datetime.now(timezone.utc)
        available = self._incus_available()
        return {
            "contract_version": CONTRACT,
            "provider_id": PROVIDER_ID,
            "issued_at": now.isoformat().replace("+00:00", "Z"),
            "expires_at": (now + timedelta(minutes=2)).isoformat().replace("+00:00", "Z"),
            "capabilities": [
                {
                    "operation_id": operation,
                    "state": ("supported" if available else "unavailable")
                    if operation in SUPPORTED else "unsupported",
                    "scope": scope,
                    **({"reason": "The local Incus API socket is unavailable."}
                       if operation in SUPPORTED and not available else {}),
                    **({"reason": "This reference provider intentionally implements read-only inspection only."}
                       if operation not in SUPPORTED else {})
                }
                for operation, scope in OPERATIONS.items()
            ]
        }

    def _validate_request(self, request):
        required = {"contract_version", "request_id", "operation_id", "target",
                    "parameters", "timeout_ms", "idempotency_key"}
        if not isinstance(request, dict) or set(request) != required:
            raise ProviderError("INVALID_REQUEST", "Request fields do not match Runtime Contract v1")
        if request["contract_version"] != CONTRACT:
            raise ProviderError("CONTRACT_VERSION_UNSUPPORTED", "Only contract version 1.0.0 is supported", 426)
        try:
            uuid.UUID(request["request_id"])
        except (ValueError, TypeError, AttributeError) as exc:
            raise ProviderError("INVALID_REQUEST", "request_id must be a UUID") from exc
        operation = request["operation_id"]
        if operation not in OPERATIONS:
            raise ProviderError("CAPABILITY_UNSUPPORTED", "Unknown operation", 501)
        if operation not in SUPPORTED:
            raise ProviderError("CAPABILITY_UNSUPPORTED", "Operation is not implemented by this provider", 501)
        if not isinstance(request["timeout_ms"], int) or not 100 <= request["timeout_ms"] <= 300000:
            raise ProviderError("INVALID_REQUEST", "timeout_ms must be between 100 and 300000")
        key = request["idempotency_key"]
        if not isinstance(key, str) or not re.fullmatch(r"[A-Za-z0-9._:-]{16,128}", key):
            raise ProviderError("INVALID_REQUEST", "idempotency_key is malformed")
        target = request["target"]
        params = request["parameters"]
        if not isinstance(target, dict) or set(target) - {"project", "instance"}:
            raise ProviderError("INVALID_REQUEST", "inspect target accepts only project and instance")
        if not isinstance(params, dict) or params:
            raise ProviderError("INVALID_REQUEST", "instances.inspect does not accept parameters")
        project, instance = target.get("project", "default"), target.get("instance")
        if not isinstance(project, str) or not NAME_RE.fullmatch(project):
            raise ProviderError("INVALID_REQUEST", "project name is invalid")
        if not isinstance(instance, str) or not NAME_RE.fullmatch(instance):
            raise ProviderError("INVALID_REQUEST", "instance name is invalid")
        return project, instance

    def submit(self, request, uid):
        project, instance = self._validate_request(request)
        operation = request["operation_id"]
        scope = OPERATIONS[operation]
        if not self.policy.authorize(uid, scope):
            raise ProviderError("AUTHORIZATION_DENIED", "Caller is not authorized for this operation", 403)
        digest = canonical_digest(request)
        with self.lock, self._db() as db:
            prior = db.execute(
                "SELECT * FROM operations WHERE principal_uid=? AND idempotency_key=?",
                (uid, request["idempotency_key"])
            ).fetchone()
            if prior:
                if prior["body_digest"] != digest:
                    raise ProviderError("IDEMPOTENCY_CONFLICT", "Idempotency key was reused with a different request", 409)
                return json.loads(prior["response_json"]), 200
            submitted = utcnow()
            try:
                metadata = self.incus.inspect_instance(project, instance, request["timeout_ms"] / 1000)
                safe_result = {
                    key: metadata[key] for key in
                    ("name", "status", "status_code", "type", "architecture", "created_at", "last_used_at")
                    if key in metadata
                }
                response = {
                    "contract_version": CONTRACT,
                    "request_id": request["request_id"],
                    "operation_id": operation,
                    "state": "succeeded",
                    "submitted_at": submitted,
                    "completed_at": utcnow(),
                    "result": safe_result,
                    "evidence": {
                        "evidence_id": "ies-" + request["request_id"],
                        "provider_id": PROVIDER_ID,
                        "request_id": request["request_id"],
                        "operation_id": operation,
                        "observed_at": utcnow(),
                        "resource": {"kind": "instance", "reference": f"{project}/{instance}"},
                        "result_digest": canonical_digest(metadata),
                        "verification": {
                            "method": "incus-api-readback",
                            "reference": f"incus://local/{project}/instances/{instance}",
                            "verified_at": utcnow()
                        }
                    }
                }
            except ProviderError as exc:
                response = {
                    "contract_version": CONTRACT,
                    "request_id": request["request_id"],
                    "operation_id": operation,
                    "state": "failed",
                    "submitted_at": submitted,
                    "completed_at": utcnow(),
                    "error": {"code": exc.code, "message": str(exc), "retryable": exc.retryable,
                              "request_id": request["request_id"]}
                }
            db.execute(
                "INSERT INTO operations VALUES (?, ?, ?, ?, ?)",
                (request["request_id"], uid, request["idempotency_key"], digest,
                 json.dumps(response, separators=(",", ":")))
            )
            return response, 200 if response["state"] == "succeeded" else 502

    def get_operation(self, request_id, uid):
        with self._db() as db:
            row = db.execute("SELECT * FROM operations WHERE request_id=?", (request_id,)).fetchone()
        if not row or row["principal_uid"] != uid:
            raise ProviderError("RESOURCE_NOT_FOUND", "Operation not found", 404)
        return json.loads(row["response_json"])

    def cancel_operation(self, request_id, uid):
        result = self.get_operation(request_id, uid)
        if result["state"] in ("succeeded", "failed", "cancelled"):
            raise ProviderError("RESOURCE_CONFLICT", "Operation has already completed; it cannot be cancelled", 409)
        raise ProviderError("PROVIDER_UNAVAILABLE", "No cancellable operation is active", 409)


class Handler(BaseHTTPRequestHandler):
    server_version = "IESRuntime/0.1"

    def log_message(self, fmt, *args):
        # Avoid logging request bodies, authorization material or peer metadata.
        sys.stderr.write("ies-runtime: " + (fmt % args) + "\n")

    def _uid(self):
        if not hasattr(socket, "SO_PEERCRED"):
            raise ProviderError("AUTHENTICATION_REQUIRED", "Peer credentials are unavailable", 401)
        credentials = self.connection.getsockopt(socket.SOL_SOCKET, socket.SO_PEERCRED, 12)
        _pid, uid, _gid = __import__("struct").unpack("3i", credentials)
        return uid

    def _send(self, status, payload):
        body = json.dumps(payload, separators=(",", ":")).encode()
        self.send_response(status)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        self.wfile.write(body)

    def _error(self, error):
        self._send(error.status, {
            "contract_version": CONTRACT,
            "error": {"code": error.code, "message": str(error),
                      "retryable": error.retryable}
        })

    def do_GET(self):
        try:
            if self.path == "/.well-known/ies-runtime":
                return self._send(200, self.server.provider.descriptor())
            if self.path == "/v1/capabilities":
                return self._send(200, self.server.provider.capabilities())
            match = re.fullmatch(r"/v1/operations/([0-9a-fA-F-]{36})", self.path)
            if match:
                return self._send(200, self.server.provider.get_operation(match.group(1), self._uid()))
            raise ProviderError("RESOURCE_NOT_FOUND", "Endpoint not found", 404)
        except ProviderError as exc:
            self._error(exc)

    def do_POST(self):
        try:
            if self.path != "/v1/operations":
                raise ProviderError("RESOURCE_NOT_FOUND", "Endpoint not found", 404)
            uid = self._uid()
            length = int(self.headers.get("Content-Length", "0"))
            if length <= 0 or length > MAX_BODY:
                raise ProviderError("INVALID_REQUEST", "Request body size is invalid", 413)
            try:
                request = json.loads(self.rfile.read(length).decode("utf-8"))
            except (UnicodeDecodeError, json.JSONDecodeError) as exc:
                raise ProviderError("INVALID_REQUEST", "Request body must be UTF-8 JSON") from exc
            payload, status = self.server.provider.submit(request, uid)
            self._send(status, payload)
        except (ProviderError, ValueError) as exc:
            self._error(exc if isinstance(exc, ProviderError) else ProviderError("INVALID_REQUEST", "Invalid request"))

    def do_DELETE(self):
        try:
            match = re.fullmatch(r"/v1/operations/([0-9a-fA-F-]{36})", self.path)
            if not match:
                raise ProviderError("RESOURCE_NOT_FOUND", "Endpoint not found", 404)
            result = self.server.provider.cancel_operation(match.group(1), self._uid())
            self._send(200, result)
        except ProviderError as exc:
            self._error(exc)


class UnixHTTPServer(socketserver.UnixStreamServer):
    allow_reuse_address = True
    def __init__(self, socket_path, provider):
        self.provider = provider
        super().__init__(socket_path, Handler)


def main():
    socket_path = os.environ.get("IES_SOCKET_PATH", "/run/ies/runtime.sock")
    policy_path = os.environ.get("IES_POLICY_FILE", "/etc/ies/runtime-policy.json")
    database = os.environ.get("IES_STATE_DB", "/var/lib/ies/runtime.sqlite3")
    incus_socket = os.environ.get("IES_INCUS_SOCKET", "/var/lib/incus/unix.socket")
    policy = Policy(policy_path)
    provider = RuntimeProvider(policy, database, IncusClient(incus_socket), socket_path)
    path = Path(socket_path)
    path.parent.mkdir(parents=True, exist_ok=True)
    if path.exists() or path.is_symlink():
        if not path.is_socket():
            raise SystemExit("refusing to replace a non-socket path")
        path.unlink()
    with UnixHTTPServer(socket_path, provider) as server:
        os.chmod(socket_path, 0o660)
        server.serve_forever()


if __name__ == "__main__":
    main()
