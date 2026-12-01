# Kapsule Incus Manager consumer integration

Kapsule Incus Manager (KIM) is a registered downstream consumer of the Incus
Engine Subsystem (IES). IES owns shared subsystem architecture, component
capability contracts, compatibility policy, and eventually the versioned
runtime interface consumed by KIM.

## Dependency direction

`Incus-Engine-Subsystem (IES) -> kapsule-incus-manager (KIM)`

IES must never import, invoke, or require KIM. KIM remains responsible for its
application behavior and its REST, D-Bus, CLI, desktop, and web presentation
surfaces.

## Current implementation boundary

This registration establishes the consumer relationship and a versioned
capability contract. It does **not** claim that IES currently ships a runtime
SDK or service. KIM currently owns its Incus REST client and remains operational
without an IES runtime artifact.

The machine-readable contract is
[`contracts/consumers/kapsule-incus-manager/v1/capabilities.yml`](../../contracts/consumers/kapsule-incus-manager/v1/capabilities.yml).
The consumer registry is `consumers.yml`.

## Required provider deliverables

Before KIM can declare a runtime dependency, IES must publish:

1. A versioned, installable or discoverable runtime interface.
2. A capability-discovery response with provider and contract versions.
3. Stable operation and error schemas for lifecycle, images, networking,
   storage, profiles, projects, events, and host capabilities.
4. Supported Incus-version and host-platform compatibility metadata.
5. Contract tests and a release/compatibility policy.

## Consumer migration

KIM will introduce an adapter boundary around its existing Incus client, then
implement an IES-backed adapter when the provider artifact is available. The
existing client remains the fallback until equivalent behavior is verified.
The migration must not duplicate application policy in IES or move KIM's
frontends into the subsystem repository.

## Release and compatibility rules

- IES and KIM retain independent repositories and release lifecycles.
- KIM pins a supported IES contract/runtime version; it must not track an
  unbounded branch as a production dependency.
- Unsupported major contract versions fail closed with an actionable
  compatibility diagnostic.
- Optional capabilities are discovered and reported explicitly.
- IES may run consumer contract tests against KIM, but IES releases must not
  require KIM to build or operate.
- No source vendoring or Git submodule is implied by consumer registration.

## End-to-end completion criteria

The integration is complete only when a released IES runtime artifact is
consumed by KIM, compatibility is checked at startup, contract tests pass, and
the same supported operations are verified through KIM's daemon and all
supported frontends. Until then the relationship is registered and contract-
defined, not a completed runtime dependency.


## Initial runtime implementation

IES now publishes `ies-incus-runtime` as a Python package under
`runtime/python`. KIM consumes the package from an immutable IES commit and
keeps its existing `kim.incus.client` import path as a compatibility facade.
The first release preserves the pre-existing KIM Incus client API surface.

The provider is intentionally marked as an initial runtime, not a complete
cross-platform engine API. Explicit capability/version negotiation,
operation-level contract tests, image-server integration, platform-specific
host capability providers, and frontend parity remain follow-up acceptance
gates.
