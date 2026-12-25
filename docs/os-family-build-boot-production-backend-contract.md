# OS-family build, boot and production backend contract

## Decision

XnuLinux, NTLinux and GKILinux use the Incus Engine Subsystem (IES) as their shared Incus-facing execution and lifecycle foundation. Each OS family supplies its own backend adapter to IES. The adapters translate family-owned build and target definitions into IES/Agnostic Incus Engine (AIE) target descriptors and provider requests; they do not create parallel Incus clients, image registries, schedulers or guest lifecycle implementations.

IES is the common provider and runtime boundary, not the owner of each OS's source tree or build recipe. Each family repository remains authoritative for its source selection, patches, toolchains, kernel/configuration, ABI/KMI, boot chain, signing, artifact naming, compatibility policy and support claims.

## Ownership boundaries

- **FSA** owns source admission, immutable Git revisions, PR/MR-based synchronization, CI orchestration, evidence collection and review/promotion policy. Git synchronization is not delegated to Incus.
- **IES/AIE** owns the shared Incus-facing target contract, capability discovery, image/provider selection, disposable guest lifecycle, execution evidence and cleanup. Component implementations remain in their registered repositories.
- **Family backend adapters** map family-specific build/boot intent to the IES contract and preserve each family's compatibility boundaries.
- **BDFS** owns environment/userspace resolution, filesystem composition and blended namespaces. IES consumes declared BDFS outputs; it does not replace BDFS.
- **KIM** remains a downstream guest-management consumer/control plane. It may consume IES runtime contracts but is not a second Incus provider.
- **OS family repositories** own build recipes and artifact semantics. An IES execution result does not by itself certify an OS build or supported hardware target.

## Backend interface

Each family adapter must expose the same logical stages while preserving family-specific schemas:

1. **describe_target**: emit a versioned target descriptor with family, target identity, architecture, ABI, kernel/userspace requirements, immutable source revisions, toolchain/build identity, required capabilities, image format and resource bounds.
2. **resolve_capabilities**: ask IES/AIE for a side-effect-free capability plan. Unknown, missing or contradictory capabilities fail closed.
3. **build_artifact**: invoke the family-owned build pipeline in a declared BDFS environment/namespace. The result is an immutable artifact plus provenance, digest, license and build evidence.
4. **stage_image**: validate and import/reference the artifact through the IES image provider. Mutable aliases are discovery hints only; execution binds to immutable fingerprints/digests.
5. **boot_and_test**: request a disposable Incus container/VM only when the family/target has an explicitly qualified execution mode. Record actual native, cross-compiled, emulated or virtualized mode separately.
6. **attest_result**: bind source commit, toolchain, configuration, artifact digest, target descriptor, IES provider identity/version, Incus image/instance/operation IDs, test results and cleanup state.
7. **promote_or_deploy**: produce a reviewable candidate only after all target-specific gates pass. Production operations require a separate production adapter, explicit allowlist, scoped authorization, immutable artifact identity, independent review, rollback plan and readback.
8. **cleanup**: idempotently release disposable resources and report orphan/cleanup failures as blocking evidence.

Adapters must not pass arbitrary shell commands, host paths, raw devices, untrusted Incus endpoints, profiles, project names, credentials or unbounded resource requests to IES. Build commands remain inside family-owned, sandboxed build runners; IES receives typed target/workload requests.

## Family mapping

| Family | IES backend components | Adapter responsibilities | Explicit non-assumptions |
|---|---|---|---|
| XnuLinux | macOS toolkit; image server; common AIE/IES runtime | Map macOS targets to qualified VM/image capabilities; keep iOS and iPadOS as separate target families with their own toolchain, signing, firmware and device requirements. | macOS Incus support does not imply iOS/iPadOS guest boot, simulator, device, signing or artifact support. iOS/iPadOS remain unavailable until a dedicated backend and real target evidence exist. |
| NTLinux | Windows toolkit; Linux toolkit where appropriate; image server; common AIE/IES runtime | Keep Windows, ReactOS and LiberNT adapters separate; validate each image, boot mode, architecture, ABI, driver and integration path independently. | A Windows VM path does not establish ReactOS or LiberNT bootability or binary/driver compatibility. No sibling artifact reuse. |
| GKILinux | Linux toolkit for Linux build/test workloads; Waydroid toolkit only for separately declared Android userspace workloads; image server; common AIE/IES runtime | Keep GKI base-kernel builds, vendor/device overlays, Android userspace and downstream AOSP targets separate. Build and attest kernel artifacts in family-owned pipelines; use Incus only for a declared compatible test workload. | An Incus Linux guest is not an Android device. Waydroid userspace support does not prove GKI kernel boot, device-tree, vendor module, ABI/KMI, AVB or physical-device support. A GKI artifact is not automatically an Incus boot image. |

The registry's component names identify implementation candidates, not a blanket capability grant. A family adapter may use only components whose capability declaration and conformance evidence cover the exact requested target.

## Production and synchronization semantics

"Production synchronization" has two distinct meanings and must not be conflated:

- **Source synchronization:** FSA proposes or applies Git changes using immutable provenance, compatibility gates and PR/MR review. IES does not push Git refs, merge PRs or bypass FSA's authorization and review policy.
- **Artifact/guest production promotion:** the family adapter submits an immutable, already-qualified artifact to an IES production backend. This path remains disabled until the production provider, scoped authorization, target allowlist, readback, audit retention, rollback and independent approval are implemented and tested.

A successful source sync is not a successful build. A successful build is not a successful boot. A successful disposable boot is not production qualification. Each transition requires its own evidence and explicit gate.

## Required status model

Every family/target/backend tuple reports one of:

- **contract_only**: schema and mapping exist; no executable adapter.
- **mock_conformant**: adapter passes deterministic mock-provider tests only.
- **disposable_conformant**: exact target passes isolated Incus build/image/boot/test/cleanup checks.
- **production_qualified**: exact target and production provider pass security, reliability, rollback, audit and independent review gates.
- **blocked** or **unsupported**: required capability/evidence is missing or prohibited.

Do not infer a higher status from a successful workflow on another target, architecture or family. Store exact source and artifact digests and the IES/AIE contract/provider version for every result.

## Gate sequence

1. Schema and family-policy validation; no provider side effects.
2. Mock adapter conformance, including malformed requests, unknown capabilities, provenance mismatch, idempotency and failure cleanup.
3. Disposable Incus qualification on an explicitly designated host/project, with no production fallback.
4. Exact-target artifact build, image validation, boot and workload tests; retain redacted evidence and cleanup status.
5. Security review, licensing/provenance review, independent approval and rollback rehearsal.
6. Production adapter qualification and explicitly authorized canary.
7. Production promotion only for the exact qualified target/artifact/provider tuple.

Until these gates pass, the backend declaration must keep production_enabled false. No workflow may turn a missing provider into a local-host or production fallback.

## Current implementation boundary

The associated IES work is still proposed: Runtime Contract v1 is in draft PR #17, the experimental local provider in draft PR #18 supports read-only instances.inspect only, and the AIE image/test provider contract is in draft PR #19. These are not merged releases or production-ready execution capabilities. In particular, read-only inspection does not implement image import, instance creation/start, guest execution, export, deployment or cleanup.

This contract therefore establishes the architecture and consumer obligations; it does not claim that XnuLinux, NTLinux or GKILinux can currently be built or booted through IES. Those capabilities become available only after the relevant IES provider operations and each exact family adapter are implemented and independently qualified.