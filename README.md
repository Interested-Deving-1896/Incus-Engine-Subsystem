# Incus Engine Subsystem

A Linux, Android, macOS, and Windows Incus-based guest operating-system framework.

This repository is the integration and architecture entry point for the Incus platform components. Component implementations remain in their own repositories; this subsystem records their relationship and provides a stable place for cross-component architecture, integration contracts, and end-to-end validation.

## Component registry

| Component | Platform / scope | Responsibility | Repository |
|---|---|---|---|
| Linux toolkit | Linux | Linux guest and host-side Incus tooling | [incus-linux-toolkit](https://github.com/Interested-Deving-1896/incus-linux-toolkit) |
| Waydroid toolkit | Android / Waydroid | Android guest integration and Waydroid tooling | [incus-waydroid-toolkit](https://github.com/Interested-Deving-1896/incus-waydroid-toolkit) |
| macOS toolkit | macOS | macOS-specific Incus tooling and integration | [Incus-MacOS-Toolkit](https://github.com/Interested-Deving-1896/Incus-MacOS-Toolkit) |
| Windows toolkit | Windows | Windows-specific Incus tooling and integration | [incus-windows-toolkit](https://github.com/Interested-Deving-1896/incus-windows-toolkit) |
| Image server | Cross-platform image infrastructure | Incus image publication and serving | [incus-image-server](https://github.com/Interested-Deving-1896/incus-image-server) |
| UltraSwitch migration | Cross-platform (staged) | BDFS-coordinated migration bundle and compatible guest import contract; not production-ready | [BDFS integration](https://github.com/Interested-Deving-1896/btrfs-dwarfs-framework/tree/main/integrations/ultraswitch) |

The machine-readable registry is maintained in [components.yml](components.yml). The initial Python Incus runtime provider is published under [runtime/python](runtime/python/README.md).

## Offline runtime and AIE contracts

The draft [IES Runtime Contract v1](docs/runtime-contract-v1.md) defines provider discovery, capability negotiation, authorization boundaries, idempotency, cancellation, errors, and evidence/readback. Its JSON Schemas and fixtures are validated offline; it does not declare the existing Python runtime provider conformant to this contract.

The [agnostic Incus OS target contract](docs/agnostic-incus-os-provider-contract.md) and [target descriptor](docs/agnostic-incus-target-descriptor.md) define immutable, OS-family-neutral target inputs and a side-effect-free planner. The planner can report whether a declared provider capability manifest matches a target; it does not provision a guest or prove that a target boots.

The [disposable Incus admission policy](docs/aie-incus-disposable-provider-admission.md) is deliberately fail-closed. The included admission evaluator and mock lifecycle are offline test components only: they do not connect to Incus, create instances, execute workloads, or clean up host resources. Live provider activation remains disabled and requires a separately designated disposable Incus environment, scoped credentials, quotas, cleanup authority, and independent qualification.

## Integration principles

- **Repository ownership stays explicit.** Each component repository remains independently versioned and is the source of truth for its implementation.
- **Cross-platform contracts belong here.** Shared interfaces, compatibility matrices, integration tests, and subsystem-level documentation should be coordinated from this repository.
- **No implicit code vendoring.** Registering a component does not copy, rewrite, or merge its source tree into this repository.
- **Incus remains the common engine.** Platform toolkits integrate with the Incus engine while preserving platform-specific packaging and lifecycle behavior.
- **Image infrastructure is a first-class component.** The image server is part of the subsystem architecture, not an unrelated utility.
- **Migration is capability-gated.** A registered migration integration does not imply that every guest backend, OS or architecture can import every source system.

## Planned integration work

1. Evolve the initial Python Incus runtime provider into a fully versioned capability-negotiated interface for downstream consumers.
2. Add a compatibility matrix covering Incus versions, host platforms, guest targets, and image formats.
3. Add cross-repository integration checks and release coordination.
4. Document the build, image publication, provisioning, and guest lifecycle paths end-to-end.
5. Define and validate the BDFS/UltraSwitch migration contract, including per-backend capability reporting, user consent, import, rollback and restore conformance.

See [the UltraSwitch migration contract](docs/ultraswitch-migration-contract.md). It is an architecture contract; production migration is not yet implemented.

## Ecosystem automation

The subsystem is registered with [Fork-Sync-All](https://github.com/Interested-Deving-1896/fork-sync-all) for the `infra-core` profile. OSP/OOC mirror setup is managed centrally by the Fork-Sync-All mirror workflows; this repository does not independently push to downstream mirrors.

## Architecture

This repository is the subsystem-level integration registry and contract boundary for the Incus platform. It does not contain or vendor the implementations of its registered components.

The current component graph is defined by [components.yml](components.yml):

- **Incus Linux Toolkit** — Linux-specific Incus tooling and guest integration.
- **Incus Waydroid Toolkit** — Android and Waydroid guest integration.
- **Incus macOS Toolkit** — macOS-specific Incus tooling and integration.
- **Incus Windows Toolkit** — Windows-specific Incus tooling and integration.
- **Incus Image Server** — cross-platform Incus image publication and serving infrastructure.

Incus is the common engine. Each component remains independently versioned and owns its implementation, platform-specific dependencies, packaging, and lifecycle. This repository owns the cross-component registry, compatibility contracts, and subsystem-level integration policy. A registry entry is not proof that a component currently passes an end-to-end integration test.

## CI

### Subsystem-specific validation

The `Validate component registry` workflow checks `components.yml` on pushes and pull requests. It validates the YAML structure, required fields, schema version, unique component IDs and repository identifiers, and canonical `owner/name` repository references. It does not build the component repositories or claim that cross-platform guest images boot successfully.

### Fork-Sync-All inherited automation

This repository is registered with Fork-Sync-All's `infra-core` template profile. Its workflow directory therefore also contains shared automation for pull-request handling, configuration and workflow validation, README/documentation maintenance, token and quota monitoring, OTA, and other repository hygiene. Those workflows are inherited automation, not evidence of subsystem-specific build/test coverage. FSA-only validators must be guarded or adapted for this consumer so they do not assume the presence of Fork-Sync-All's own configuration and scripts.

### Current validation boundary

Automated component builds, cross-repository API compatibility tests, image publication tests, and VM boot tests are not yet established by this repository's component-registry workflow. They remain planned integration coverage and should be added as the component contracts become executable and testable.
