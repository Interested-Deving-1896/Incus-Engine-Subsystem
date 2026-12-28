# Android/AOSP FUSE and storage integration

**Status:** research baseline and offline capability-profile contract; not a device qualification or runtime provider.
**Tracking:** [IES #35](https://github.com/Interested-Deving-1896/Incus-Engine-Subsystem/issues/35)

## Scope and ownership

Android storage is a platform-specific integration. Do not treat Android's FUSE stack as an interchangeable implementation of generic Linux libfuse.

- **IES** owns platform/provider discovery and Incus-facing orchestration contracts. A capability record does not grant authority to mount filesystems or change Android devices.
- **BDFS** owns filesystem semantics, source/artifact identity, integrity, and filesystem compatibility decisions. A FUSE adapter must preserve BDFS's read-only/reduced-userspace/artifact-only distinctions.
- **KPort** owns package recipes, package formats, target ABI/dependency qualification and package outputs. APK/AAB/AAR, AOSP system images, boot images and rootfs artifacts remain different artifact classes.
- **FSA** coordinates versioned contracts, source revisions, authorization and evidence; it does not override platform policy.
- The four Agnostic Kit Engines contribute build/runtime evidence through their own contracts; they do not become mount authorities.

## Source-backed research notes

### Trade Federation FuseMountManager and factory

Trade Federation's FuseMountManager is test/build infrastructure. Its API accepts a driver profile and source path, manages a mount point and tracks mount/unmount lifecycle and cleanup. FuseMountManagerFactory constructs a CAS-FUSE manager and checks for /dev/fuse as a readiness prerequisite. Neither API establishes that an ordinary Android application may create arbitrary mounts.

References:
- https://source.android.com/reference/tradefed/com/android/tradefed/build/FuseMountManager
- https://source.android.com/reference/tradefed/com/android/tradefed/build/FuseMountManagerFactory

### Scoped storage and MediaProvider

On modern Android, FUSE can mediate shared/external-storage access so MediaProvider can enforce per-app and per-user allow, deny and redaction policy. An adapter must preserve that mediation and must not treat a direct filesystem path as permission to bypass scoped-storage policy.

Reference: https://source.android.com/docs/core/storage/scoped

### AOSP libfuse

AOSP maintains platform/external/libfuse. Its API/protocol behavior, branch, patches and license must be audited at a pinned revision before reuse. Do not assume it is byte-for-byte or behaviorally interchangeable with an arbitrary upstream libfuse release.

Reference: https://android.googlesource.com/platform/external/libfuse/

### Android storage lifecycle

External storage lifecycle is coordinated by Android platform services, including vold and StorageManagerService, with device-specific fstab/fs_mgr configuration. A storage-volume configuration is not a grant of arbitrary mount authority.

Reference: https://source.android.com/docs/core/storage/config

### FUSE passthrough

FUSE passthrough is an optional optimization whose availability depends on Android release, kernel support and platform integration. Treat it as negotiated evidence with an explicit fallback, not as a baseline feature.

Reference: https://source.android.com/docs/core/storage/fuse-passthrough

### Community source audit (pinned snapshot; reuse not approved)

Both supplied repositories were inspected through their default master branches. They resolve to the same latest commit, d5f5d1dce80924b1a7766abf96c598e10361e3f0 (2019-11-01, "Updated Readme.md"), and the same source snapshot. This establishes content parity at that revision, not active maintenance or independent validation.

- https://github.com/Interested-Deving-1896/fuse-mainly-android/tree/d5f5d1dce80924b1a7766abf96c598e10361e3f0
- https://github.com/agnostic-apollo/fuse/tree/d5f5d1dce80924b1a7766abf96c598e10361e3f0

The README describes an old libfuse 2.9.7 lineage initially based on a LineageOS Android external-fuse tree, with Android/NDK/Termux patches. Its own README calls out an unresolved directory-entry permission-cache security issue and warns against assuming correct multi-user permission behavior. Treat that warning as a security-review blocker until source-level analysis establishes whether it applies to the intended build and kernel combination.

The checked tree contains COPYING (GPL-2.0), COPYING.LIB (LGPL-2.1) and an Android NDK build script whose header says MIT. This is a mixed per-file licensing signal, not a completed SPDX inventory or legal clearance. Do not classify the whole repository under a single license without auditing file-level headers and provenance.

The checked NDK script states that fusermount uses Bionic functions available from Android API 21, requires NDK r15 or later for the referenced timestamp members, and produces dynamically linked Android binaries. The README describes the rclone mount use case as requiring root. Therefore classify this source as an old Android/Termux-oriented libfuse/fusermount port and build helper—not as a general ordinary-app mount API, platform storage manager, or production-ready AOSP storage backend.

Before vendoring or linking either repository into a build, complete a file-level SPDX/license inventory, upstream ancestry and patch diff, security review of permission/cache behavior, reproducible build, supported Android/kernel/API matrix, privilege/SELinux analysis and maintenance plan. The two repositories are not approved dependencies by this research snapshot.

## Capability profile v1

Machine-readable profile schema: schemas/platform/android-fuse/v1/profile.schema.json. Fixtures: tests/platform_android_fuse/fixtures/.

The profile deliberately separates source present/source revision pinned, buildable, device detected, API compatible, mount-capable in a declared context, scoped-storage-policy compliant, verified by a stated test, and runtime qualified.

A successful /dev/fuse check or Trade Federation manager construction is only narrow readiness evidence. It must not be promoted to ordinary-app mount capability, policy compliance, or runtime qualification.

Every capability observation includes an explicit status, source/revision, observation time and evidence method. Unknown, stale, contradictory or malformed evidence fails closed for delegated operations. FUSE passthrough is supported only when the kernel feature and Android-side integration have both been observed; otherwise it remains unavailable/unknown.

## Compatibility matrix (initial)

| Environment | What can be evaluated | What must not be inferred |
|---|---|---|
| Emulator | Framework/API behavior and mock or emulator-specific test results | Production device kernel, vendor policy or passthrough support |
| AOSP test device | Device-specific framework/kernel integration under an authorized test harness | General support across Android devices |
| Rooted engineering build | Explicitly scoped privileged test behavior | Ordinary app permissions or production security posture |
| Ordinary production app | Public SDK/storage APIs and scoped-storage behavior | Arbitrary FUSE mount authority, root access or policy bypass |

## Offline validation and security boundary

The profile schema and fixtures are validated offline. Fixtures contain synthetic metadata only; they do not access a device, Incus host, mount namespace, /dev/fuse, ADB, vold or MediaProvider.

Explicitly out of scope: live mounts/unmounts, ADB or root mutations, fstab/boot changes, SELinux changes, kernel/module loading, privilege escalation, permission broadening, unauthorized data access, package installation, Incus provisioning, runtime activation, signing, publication, releases, deployments, mirror writes and merges. Device qualification requires separate authorization, a designated disposable device and reviewed cleanup authority.

## Exit criteria for later implementation

1. Pin and license-audit both community repositories and the relevant AOSP branches.
2. Reconcile this profile with IES runtime contracts #13/#15 and AIE #24 without creating another registry.
3. Add provider conformance tests and BDFS/KPort consumer contract tests against the same versioned profile.
4. Demonstrate exact API/kernel/SELinux/scoped-storage compatibility on a designated test device; keep emulator, engineering-build and production-app evidence separate.
5. Obtain independent review before promoting any capability beyond offline research.
