# Kapsule Incus Manager consumer integration

Kapsule Incus Manager (KIM) is a registered downstream consumer of Incus
Engine Subsystem (IES).

## Dependency direction

`Incus-Engine-Subsystem (IES) -> kapsule-incus-manager (KIM)`

IES owns the shared Incus runtime implementation, provider metadata, and
subsystem capability contracts. KIM remains responsible for application
behavior and its REST, D-Bus, CLI, desktop, and web presentation surfaces.
IES must never import, invoke, or require KIM.

## Current runtime implementation

IES publishes the Python package `ies-incus-runtime` under `runtime/python`.
The current package version is `0.1.3` and exposes:

- Async local Unix-socket and remote Incus REST transport
- Multi-remote selection and lifecycle management
- Instance lifecycle, exec, file transfer, snapshots, and devices
- Incus images, networks, storage, profiles, projects, and cluster operations
- Operations and event streaming
- Incus host resource discovery
- Machine-readable provider identity, runtime API major/minor, and capability
  metadata through `ies_incus_runtime.get_provider_metadata()`

KIM pins the provider to immutable commit
`80438b6f34f180c2a83a57c2bebca50a117cc948`. Its historical
`kim.incus.client` import path is a compatibility facade over the IES package.
KIM validates the provider identity, runtime API major, and required
capabilities before daemon startup; incompatibility fails closed.

The machine-readable contract is
[`contracts/consumers/kapsule-incus-manager/v1/capabilities.yml`](../../contracts/consumers/kapsule-incus-manager/v1/capabilities.yml).
The consumer registry is `consumers.yml`.

## Remaining provider work

The package is the first executable runtime slice, not a complete cross-platform
engine API. Remaining work includes:

1. Operation-level contract tests and stable error semantics.
2. Incus server version and API-extension compatibility checks.
3. A stable image-server client contract and integration.
4. Platform-specific host capability providers beyond the generic Incus
   resources endpoint.
5. A reviewed remote TLS trust policy.
6. End-to-end parity verification through KIM REST, D-Bus, CLI, desktop, and
   web surfaces.

## Compatibility and ownership rules

- IES and KIM retain independent repositories and release lifecycles.
- KIM pins immutable IES commits or released versions; it must not track an
  unbounded branch as a production dependency.
- Unsupported runtime API major versions or missing required capabilities
  fail closed with an actionable diagnostic.
- Optional capabilities must be reported explicitly as they are implemented.
- IES may run consumer contract tests against KIM, but IES releases must not
  require KIM to build or operate.
- No source vendoring or Git submodule is implied by consumer registration.

## Completion criteria

The initial runtime hand-off and startup provider check are implemented. The
overall integration is complete only when the remaining provider work and
consumer parity tests pass for all supported operations and interfaces.
