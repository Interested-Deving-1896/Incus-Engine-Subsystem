# OS Build, Incus Image Delivery and Runtime Integration

## Purpose

The Incus Engine Subsystem (IES) coordinates end-to-end integration between
OS build engines, platform toolkits, image delivery infrastructure and Incus
runtime. It is not itself an OS build executor and does not absorb the source
trees of registered components.

## Component ownership

| Component | Responsibility | Boundary |
|---|---|---|
| [BDFS](https://github.com/Interested-Deving-1896/btrfs-dwarfs-framework) | Common OS build API and family backends | Builds and verifies artifacts; does not publish by default |
| [chromiumos-stage3](https://github.com/Interested-Deving-1896/chromiumos-stage3) | ChromiumOS stage3 family recipe/source adaptation | Supplies recipe and target-specific build steps; BDFS must pin and execute it under its own policy |
| [incus-image-server](https://github.com/Interested-Deving-1896/incus-image-server) | Incus image ingestion, wrapping, metadata, simplestreams serving | Consumes approved artifacts; does not claim source-build qualification |
| Platform toolkits | Guest-specific provisioning and lifecycle | Consume compatible images and validate guest behavior |
| Incus | Container and VM runtime | Imports and runs images; runtime qualification remains separate |

The machine-readable component registry is in [components.yml](../components.yml).

## Intended lifecycle

1. BDFS resolves an approved target and immutable upstream source/recipe lock.
2. BDFS executes the family backend in an isolated workspace and emits
   content-addressed artifacts plus a provenance/evidence manifest.
3. IES validates the compatibility tuple: BDFS backend and recipe, target
   profile, image format, image-server adapter, Incus version and toolkit.
4. incus-image-server validates and ingests the approved artifact, records
   any wrapper transformation and its input/output digests, and creates
   Incus-compatible metadata.
5. Publication to simplestreams requires its own explicit authorization.
   Mirror replication and release promotion are separate operations.
6. Incus import, boot, guest initialization and runtime tests produce
   independent evidence. None is inferred from a successful build or publish.

## ChromiumOS-specific path

The ChromiumOS source recipe is
[chromiumos-stage3](https://github.com/Interested-Deving-1896/chromiumos-stage3).
BDFS owns the future ChromiumOS backend and must pin the recipe commit,
ChromiumOS manifest/release, kernel/toolchain revisions, board and patch-set
digest before treating an output as reproducible. The current stage3 script
uses dynamically resolved upstream revisions; it is therefore an integration
candidate, not yet a reproducible BDFS build lock.

incus-image-server currently contains a second nested ChromiumOS stage3
builder and image wrapper. The nested builder selects R146, while the
standalone chromiumos-stage3 repository currently selects R144. The wrapper
resolves `reven` releases from `sebanc/chromiumos-stage3` and non-`reven`
releases from `OSPF1896/incus-image-server`, not from the standalone
Interested-Deving-1896/chromiumos-stage3 repository. Reconcile board configs,
overlays, patches, release consumers and output formats before migrating to
the standalone repository as BDFS's canonical owned recipe. Avoid duplicate
builds and do not treat a wrapper image as proof of stage3 build
qualification.

## Evidence and safety

Keep these states separate: source-resolved, build-complete,
artifact-verified, image-wrapped, image-ingested, integration-qualified,
published, mirrored, imported, boot-tested and runtime-qualified.

A build request must not implicitly publish, sign, mirror, deploy, import or
start an Incus guest. Each operation has its own policy and authorization.
No component may silently replace another component's source or recipe.
