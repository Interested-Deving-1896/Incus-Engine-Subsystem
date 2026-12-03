# IES local Runtime Contract v1 provider

**Status:** experimental reference implementation; not production-qualified.

This provider implements the v1 discovery endpoints and exactly one operation:
`instances.inspect`. All image and instance mutation operations are advertised as
`unsupported`. It does not execute shell commands, invoke the Incus CLI, change
host configuration, or modify instances.

## Security model

- HTTP semantics are exposed only through a Unix-domain socket.
- Linux `SO_PEERCRED` supplies the caller UID; bearer tokens are not accepted.
- A root-owned (or service-owned), non-group/world-writable JSON policy maps UIDs
  to explicit operation scopes. Missing policy entries and scopes are denied.
- The socket is created with mode `0660`; deployment must set its owning group
  deliberately before granting access.
- The Incus API is read through its local Unix socket using GET only.
- Request bodies are size-bounded; project and instance names are validated.
- SQLite persists operation responses and principal-scoped idempotency keys.
- Reusing an idempotency key with a different request is rejected.
- Responses expose a small allowlist of instance metadata; raw Incus configuration,
  volatile keys, credentials and network details are not returned.

Discovery is advisory and does not grant authorization. The service does not
enable any operation other than inspection. Cancellation is best-effort and an
already completed inspection cannot be cancelled.

## Configuration

Copy `provider/runtime-policy.example.json` to a root-owned file such as
`/etc/ies/runtime-policy.json`, change the UID to the intended local consumer,
and restrict permissions (for example `chmod 0600`). Do not add mutation scopes:
this provider does not implement them.

Environment variables:

| Variable | Default |
|---|---|
| `IES_SOCKET_PATH` | `/run/ies/runtime.sock` |
| `IES_POLICY_FILE` | `/etc/ies/runtime-policy.json` |
| `IES_STATE_DB` | `/var/lib/ies/runtime.sqlite3` |
| `IES_INCUS_SOCKET` | `/var/lib/incus/unix.socket` |

Run with Python 3.12 or later. The service account needs access to the Incus
Unix socket and write access to the state directory. Granting such access is a
host-administration decision and is not automated here.

## Validation and qualification limits

Run `python -m unittest discover -s tests/runtime_provider -v`. Tests use a
fake Incus API client and do not contact a real daemon. Before any production
use, add a hardened service unit, explicit socket ownership/group setup,
deployment-specific AppArmor/SELinux policy, real Incus integration tests,
consumer-side independent readback, operational monitoring, backup/retention
policy for the SQLite ledger, and security review. Remote HTTPS transport,
JWT issuer/audience validation, image operations, instance lifecycle mutations,
and multi-tenant policy are not implemented.
