# BDFS consumer integration

BDFS (btrfs-dwarfs-framework) is registered as an optional consumer of Incus Engine Subsystem (IES).

- Consumer: [Interested-Deving-1896/btrfs-dwarfs-framework](https://github.com/Interested-Deving-1896/btrfs-dwarfs-framework)
- BDFS registration: [integrations/incus-engine-subsystem](https://github.com/Interested-Deving-1896/btrfs-dwarfs-framework/tree/main/integrations/incus-engine-subsystem)
- Related BDFS adapter: [integrations/incus-os](https://github.com/Interested-Deving-1896/btrfs-dwarfs-framework/tree/main/integrations/incus-os)
- Relationship: optional, independently versioned, contract-first
- Current state: registered / contract-only

## Responsibility boundaries

| Area | Authority |
|---|---|
| BTRFS/DwarFS workspace, snapshot and archive behavior | BDFS |
| IncusOS immutable-root and OS-update lifecycle | IncusOS / its upstream update tooling |
| Incus component registry, shared cross-platform contracts and compatibility coordination | IES |
| Container/VM runtime and daemon operations | Incus |

BDFS does not vendor IES source and does not transfer ownership of its own filesystem or IncusOS-specific behavior to IES.

## Runtime interface status

IES currently publishes `components.yml` as a component registry and describes its cross-repository architecture in the root README. That registry is not a runtime API. There is currently no declared stable HTTP endpoint, RPC transport, SDK, authentication model, capability-discovery response, or conformance suite for BDFS to consume.

For that reason, the first integration step registers the consumer and documents the boundary without inventing a callable service. BDFS keeps its local Incus CLI path and its own functionality operational independently of IES.

## Requirements before runtime delegation

Before BDFS or `bdfs-incusos` delegates an operation to IES, this repository must publish:

1. A versioned interface definition and compatibility policy.
2. A defined transport and authentication/authorization model.
3. Capability discovery with explicit unavailable/unsupported states.
4. Request/response schemas and stable error semantics.
5. Contract fixtures and positive/negative conformance tests.
6. A cross-repository test proving exact-version compatibility with BDFS.
7. Independent readback evidence showing the provider actually performed the requested operation.

Consumers must reject unsupported contract versions and malformed, stale or ambiguous capability evidence. Provider absence must not disable BDFS-only workspace, snapshot or archive operations.

## Status

This registration does not claim a live IES runtime integration or production readiness. Update this status only when the requirements above are implemented and verified against an exact IES release.
