# AIE target descriptor

The target descriptor is the versioned, provider-neutral input exchanged by
FSA, BDFS and AIE adapters. It describes what must be built or tested; it is
not an Incus connection profile and is not an authorization document.

## Ownership and trust boundaries

- FSA binds the request to an immutable source revision and supplies CI/job provenance.
- BDFS resolves the requested OS, architecture, ABI, libc and userspace against its declared environment and blended-namespace capabilities.
- AIE negotiates a supported image format and execution mode with an explicitly configured provider.
- IES defines the cross-platform contract and compatibility surface.
- The consumer (initially KDE Neon Editions) declares build requirements such as chroot, live-build and loop_devices; it does not choose an endpoint, Incus project, privileged profile, host path or arbitrary device.

A target must never be treated as evidence that a host can satisfy it. The
provider must return an explicit capability decision; unsupported or unknown
capabilities fail closed. Execution mode is declared, not inferred from host
architecture or runtime presence.

## Schema and validator

- Normative JSON Schema: schemas/agnostic-incus-target.schema.json
- Dependency-free validator: python3 tools/validate-aie-target.py target.json
- Tests: python3 -m unittest discover -s tests -v

The schema rejects unknown properties. Resource bounds are explicit and
positive. Provenance requires a full Git commit identifier and SHA-256 source
digest. Host endpoints, project names, profile names, device mappings,
credentials and arbitrary host paths are intentionally absent.

## KDE Neon Editions first consumer profile

The first target profile should represent the current Ubuntu Noble / amd64
live-build workload as a VM, with explicit chroot, live-build and loop_devices
requirements and bounded resources. This is a request for capabilities, not
proof they exist. BDFS remains authoritative for the userspace/environment;
Incus VM support and image-format conversion must be qualified by AIE before
execution. No live workload is enabled by this descriptor-only implementation.

## Current implementation status

The KDE Neon consumer generator is implemented in
Interested-Deving-1896/kde-neon-editions at
deploy/generate-aie-target.py. It emits target intent for the four maintained
editions and pins the source commit plus Git-archive SHA-256 digest.

The BDFS repository review found that its current bdfs dev command manages
existing filesystem roots/workspaces; it does not yet build a general Ubuntu
Noble rootfs or resolve/export a verified Incus VM image. Therefore the
ubuntu-noble BDFS userspace request is not currently fulfilled. A BDFS
resolver must return unavailable until a real environment builder and
verified export/conversion path are implemented and qualified. The descriptor
must never be interpreted as a capability attestation or permission to launch.

The schema, validator and consumer generator are an executable contract slice,
not a completed AIE runtime. Incus provisioning, leases, execution, artifact
export and cleanup still require the mock-provider lifecycle implementation
and later separately authorized live qualification.

## Side-effect-free capability planning

The IES plan-only CLI consumes a validated target descriptor and a provider
capability manifest:

```bash
python3 tools/plan-aie-target.py target.json \
  --capabilities examples/bdfs-provider-capabilities.example.json
```

The example BDFS manifest intentionally contains no environments, so the
KDE Neon request returns an explicit unavailable decision. The planner never
contacts Incus and never creates resources. It returns ready only when one
declared environment matches the OS/version/architecture/ABI/libc/userspace,
all requested capabilities and execution mode, resource limits and image
format support. Every environment record must include a full immutable
revision and SHA-256 digest; those values are copied into the plan evidence. Unknown manifest fields (including endpoint smuggling),
invalid schemas and resource overcommit fail closed. An unavailable decision
returns a non-zero CLI exit code so downstream CI cannot accidentally proceed.

Tests include an empty BDFS registry (unavailable), a matching mock provider
(ready), missing capabilities, resource overcommit, unavailable providers,
endpoint smuggling and selection of a ready match over an unavailable one.
