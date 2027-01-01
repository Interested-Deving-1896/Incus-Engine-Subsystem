# Identity Federation Adapter Qualification

An adapter translates the BDFS principal contract into one target OS's native account model. It must not become an authority or expose a generic shell endpoint.

## Required operations

- `capabilities.inspect`: report supported fields and operations without mutation.
- `accounts.inspect`: enumerate only policy-authorized account metadata and map it to principal IDs.
- `accounts.plan`: deterministic, side-effect-free create/update/suspend/tombstone plan.
- `accounts.reconcile`: apply one approved plan with idempotency, transaction/recovery evidence, and independent readback. Disabled until separately qualified.

## Required adapter descriptor

Every adapter declares a stable ID, semantic version, platform, supported contract versions, supported fields, read/write direction for each field, privilege requirements, and qualification state. Unknown, stale, contract-only, or not-run adapters are unavailable for writes.

## Linux and systemd-homed

The first Linux adapter should support both ordinary NSS-managed accounts and systemd-homed as distinct account backends. The existing `homed-identity-check.sh` may be called only as a local health check after its security review; it is not the account CRUD adapter. Do not assume every Linux distribution has systemd-homed or a systemd init system.

UID/GID allocation is target-local. Prefer Incus idmapped ownership or an explicit mapping table; never assume that equal numeric IDs imply equal principals. Preserve supplementary groups only through explicit policy. Do not mount a host home writable inside multiple guests concurrently without a documented locking/consistency design.

## Android, macOS, Windows

Each platform toolkit owns its native implementation. Android user/profile IDs and app UIDs, macOS Directory Services identities, and Windows SIDs are not interchangeable with POSIX UIDs. Unsupported fields must be reported as unsupported rather than approximated.

## Test requirements

Adapters must include fixtures for name/ID collisions, existing unmanaged accounts, locked/suspended accounts, stale principal revisions, target recreation, partial failure, retry, tombstone retention, privilege drift, and metadata fidelity. Tests must not use the developer host's real account database.
