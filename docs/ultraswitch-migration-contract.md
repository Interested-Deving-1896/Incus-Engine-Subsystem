# UltraSwitch migration integration contract

## Purpose and ownership

Define the IES side of a safe migration workflow coordinated by BDFS and presented through Kapsule Incus Manager (KIM). This is an architecture contract, not a claim that adapters or all guest targets are implemented.

- **BDFS:** source discovery, user-approved inventory, snapshots, backup bundles, integrity verification, retention and recovery.
- **UltraSwitch:** pluggable migration transport/format adapter only after protocol, implementation and security review.
- **IES:** host/guest capability discovery, backend compatibility, guest provisioning/lifecycle, import/export hooks and conformance tests.
- **KIM:** desktop/web/CLI experience, consent, progress, restore preview and reporting.
- **Distro userspaces:** thin clients to the same versioned API, not separate migration implementations.

## Guest capability contract

Each backend/toolkit must report host and guest architectures; supported OS families/versions; container versus VM mode; image formats and firmware/boot requirements; storage/network/accelerator requirements; import/export capabilities and limits; application package restoration support; snapshot, rollback and guest-overwrite capabilities. Capability data must be machine-readable, versioned and testable. Unsupported combinations fail closed.

## Workflow

1. Read-only discovery and compatibility assessment.
2. User-reviewed source inventory and item-level selection.
3. Consistent source snapshot and bundle creation by BDFS.
4. Bundle integrity/authenticity verification.
5. Explicit destination guest selection and provisioning approval.
6. Guest import using backend-specific adapter.
7. Post-restore validation and restored/transformed/skipped/failed report.
8. User verification before backup retention changes or cleanup.

The source remains intact. Guest replacement/overwrite, host replacement, partition changes and deletion require separate explicit authorization.

## Portability model

Classify items as `restorable`, `transformable`, `export-only`, `unsupported` or `excluded`. User data is the first portability target. Application inventory and package metadata can be preserved across architectures, but executable binaries and full OS images are architecture- and backend-dependent. Prefer native guest package managers over copying host binaries.

## Security requirements

Encryption in transit/at rest; keys outside bundles; signed/versioned manifests and hashes; secret exclusion by default; path traversal/symlink/hard-link/metadata validation; restore preview, capacity checks, conflict policy and rollback; no implicit guest overwrite or source deletion. Audit events must not contain secrets or file contents.

## KIM and distro access

KIM desktop, web and CLI invoke the same versioned IES/BDFS API and show consistent capability, consent and restore outcomes. Debian, Ubuntu, Devuan and KDE Neon integrations are thin packages/clients around that API and maintain no divergent migration logic.

## Implementation sequence

1. Publish capability schema and backend conformance tests.
2. Define BDFS migration-bundle schema and lifecycle API.
3. Add a mock backend and non-destructive end-to-end tests.
4. Implement portable user-data export/import for one supported Linux guest path.
5. Add KIM workflow and distro client entry points.
6. Add further OS/backend adapters only after compatibility and restore tests pass.
7. Consider full-system migration only with architecture-specific, recoverable test coverage.

## Current status

UltraSwitch is currently an early prototype, not a production transfer/restore engine. The BDFS integration currently stages a selected local directory into a BDFS development workspace only. IES registry inclusion is architectural registration, not working migration support.
