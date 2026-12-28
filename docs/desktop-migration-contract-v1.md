# Desktop migration contract v1

This is the versioned, transport-neutral message contract shared by the KDE Neon installer, BDFS, IES, KIM and the KDE System Settings integration.

- Schema: [contract.schema.json](../schemas/desktop-migration/v1/contract.schema.json)
- Contract version: `1.0`
- Status: **proposed contract; implementation and conformance validation pending**

## Ownership

- **Calamares** collects installer-time choices and consent and displays plan/status information. It does not implement backup, guest provisioning or restore.
- **BDFS** discovers explicitly selected source data, creates backup artifacts, verifies integrity and provides recovery metadata.
- **UltraSwitch** is an adapter candidate for supported source/transfer formats. It is not assumed to provide production migration until independently validated.
- **IES** advertises backend capabilities, provisions the selected guest and owns backend-specific import adapters.
- **KIM** is the long-lived guest-management control plane and exposes the same capability and operation model after installation.
- **KDE System Settings** is a desktop client of KIM/shared services; it must not duplicate migration or guest lifecycle logic.

## Contract flow

1. Client requests capabilities.
2. Client submits an explicit source selection and destination to request a plan.
3. BDFS/IES return portability classification, actions, estimated size and warnings.
4. Client presents the plan and obtains approval for the exact actions.
5. Backup and integrity verification precede provisioning/import.
6. Status events are surfaced consistently in the installer and desktop.
7. Source data is retained by default. Destructive cleanup, replacement or overwrite is outside v1 and requires a separate explicit confirmation and policy.

## Portability

- `portable-data`: user data can be transferred with documented compatibility constraints.
- `application-assisted`: application inventory/settings may be restored only through a supported application adapter.
- `os-specific`: requires a matching OS/runtime and backend.
- `unsupported`: do not offer an import action.

A matching CPU architecture does not by itself guarantee application or OS portability. Full-system cloning is not implied by this contract.

## Security and failure behavior

- No automatic source selection, source deletion, disk repartitioning, guest overwrite or restore.
- Use least-privilege services, authenticated local IPC, polkit authorization for privileged operations and explicit user consent.
- Never place credentials, secrets or raw personal data in plan/status messages or logs.
- Bind approval to the immutable plan ID and exact approved action set.
- Cancellation must stop new work safely and report completed/partial work; never delete the source backup as rollback.
- Verify checksums and destination capacity before import; report unsupported files and partial outcomes.

## Implementation gates

The schema is a design artifact, not a live endpoint. Before enabling UI actions, implement schema validation, API/D-Bus bindings, backend capability conformance tests, signed/verified backup manifests, restore preview, failure recovery and source-to-guest integration tests. Calamares must keep the migration module optional and disabled when the service is absent or capability discovery fails.
