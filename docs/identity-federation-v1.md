# BDFS–IES Federated Identity Contract v1

## Goal

Provide one stable logical person/principal across the host and multiple Incus guests, while each operating system retains its native account database and security model. A principal can map to different local account names, UIDs/GIDs, home paths, or Windows SIDs. Numeric IDs are not globally portable identifiers.

This is a federation contract, not a claim that Linux, Android, macOS, and Windows share a single native account format.

## Ownership

- **BDFS is the canonical identity authority** for principal IDs, approved profile attributes, revision history, provenance, policy, and reconciliation intent. BDFS owns the home-data lifecycle and BTRFS/DwarFS snapshot/restore mechanisms.
- **IES is the guest execution boundary.** It discovers guest identity capabilities and invokes a platform adapter only after policy and approval checks. Incus supplies isolation and lifecycle; it does not become the identity database.
- **Platform toolkits implement native adapters:** Linux, Waydroid/Android, macOS, and Windows. Each adapter reports capabilities and local mappings; unsupported operations remain unavailable.
- **KIM is a management client/consumer** for user-visible guest selection and lifecycle. It does not own identity truth or bypass IES.
- **FSA coordinates source/repository/PR provenance** and CI. It is not an identity provider and does not copy credentials.

## How the existing BDFS pieces fit

### `bdfs home` (`userspace/cli/bdfs_home.c`)

The existing C command manages a local user's home directory as a BTRFS subvolume, snapshots, and DwarFS demotion. It resolves users through the local NSS passwd database. It is a home-storage lifecycle tool, not a cross-machine account synchronizer.

Integrate it as the **home-data backend** after identity mapping is established. A principal-to-local-account mapping selects the correct home path; BDFS then snapshots/exports/imports permitted home data. Home data transfer must be separate from account provisioning and must preserve ownership/ACL/xattr semantics or report fidelity loss.

### `homed-identity-check.sh`

The current script checks one systemd-homed host identity file against the embedded `.identity` file and may re-sign/repair it using a local private key, change ownership, restart systemd-homed, and run `homectl update`. It is a local systemd-homed repair utility, not a federation protocol.

Keep it as an optional **Linux systemd-homed health/consistency adapter**. Do not invoke it as a generic guest synchronizer, copy its private key to guests, or treat its JSON/timestamps as the canonical cross-platform principal record. Before unattended use, separately harden its privileged config loading, path handling, key use, and mutation/rollback behavior.

## Identity model

- `principalId` is a stable UUID and the only cross-platform identity key.
- Every host/guest has a `targetId` and a native account mapping. A Linux UID/GID, Android app/user namespace ID, macOS UID, or Windows SID is target-local metadata.
- A preferred username is a hint, not a unique global key. Collisions are resolved by policy and explicit mapping, never by silently renaming an existing account.
- The authority revision is monotonic per principal. Every observation and proposal records target, adapter version, source revision, timestamp, and evidence.
- Account state supports active, suspended, and tombstoned. Deletion is a tombstone first; destructive removal is a separately approved target operation.

## Directionality and conflict policy

- **Authority → target:** approved profile and account-state changes can be planned and then reconciled to a guest.
- **Target → authority:** guests may submit proposals/observations. They cannot directly overwrite authority-controlled fields.
- **Guest ↔ guest:** all changes route through BDFS authority; there is no direct guest-to-guest trust or replication path.
- Host-originated updates are authoritative only for fields explicitly assigned to the host authority. Guest-originated changes are accepted only for fields the policy marks guest-writable.
- Concurrent changes are detected by principal revision and per-field provenance. Never use last-write-wins for usernames, account state, UID/GID/SID, group membership, privilege, or home ownership. Conflicts are surfaced for explicit resolution.
- A reconciliation request is idempotent and bound to principal revision, target, policy, and approval. A stale revision, unknown adapter, unsupported capability, ambiguous mapping, or missing approval fails closed.

## Credential and privilege boundary

Never synchronize password hashes, private keys, systemd-homed signing keys, SSH private keys, Kerberos tickets, browser/session tokens, MFA seeds, recovery codes, or OS login databases. Authentication should use a separate federation mechanism (for example, an explicitly configured OIDC/SSO or short-lived SSH certificate provider) and each platform's native credential store.

Never copy host UID 0/root or administrator privileges into guests. Group membership, sudo/admin rights, service accounts, device access, and capabilities are separate privileged policy grants; default deny. A guest must not be able to elevate the host or another guest by changing a profile field.

## Lifecycle and safety stages

1. Discover target and adapter capabilities (read-only).
2. Inspect local accounts and report mapping/drift (read-only).
3. Resolve principal mapping and produce deterministic plan (no writes).
4. Obtain explicit policy approval for the exact target and field set.
5. Reconcile one target transactionally, with preflight, backup/recovery evidence, idempotency key, and post-write readback.
6. Record result and expose drift/conflicts; do not fan out automatically until each target independently passes its own gate.

Initial contract status is **contract-only / not production-ready**. Existing IES runtime PRs describe a read-only Incus inspection provider and in-memory lifecycle fakes; they do not implement guest account provisioning or execution. This document does not enable live Incus operations or mutate any host/guest.

## Cross-platform adapter capability matrix

| Platform | Native identity representation | Initial integration target | Status |
|---|---|---|---|
| Linux | NSS account, UID/GID, groups, home; optional systemd-homed | Read-only inspection and mapping; later per-distro adapter | Contract only |
| Android / Waydroid | Android user/profile and app UID namespaces | Separate Android user/profile adapter; no Linux passwd assumptions | Contract only |
| macOS | Directory Services / local account UID and groups | Native macOS adapter | Contract only |
| Windows | Local/domain account SID and group membership | Windows account/SID adapter | Contract only |

## Schemas

- `schemas/identity-federation/v1/principal.schema.json`
- `schemas/identity-federation/v1/reconcile-request.schema.json`

The schemas deliberately contain no credential or secret fields. Reconciliation mode requires a non-empty approval reference and explicit non-dry-run intent. Target-to-authority requests are restricted to inspect/plan proposals.

## Acceptance gates

- Schema and fixture validation, including unknown-field and secret-field rejection.
- Read-only Linux/systemd-homed adapter with NSS/homectl inspection only.
- Read-only Incus target discovery using the existing IES Runtime Contract v1 boundary.
- Mock adapters for Android, macOS, and Windows before any native write implementation.
- Deterministic conflict, idempotency, stale-revision, tombstone, and rollback tests.
- Disposable guest integration tests per OS family.
- Independent security review and explicit authorization before any account mutation, credential integration, or production rollout.
