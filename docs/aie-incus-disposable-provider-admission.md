# AIE disposable Incus provider admission boundary

## Purpose

This contract is the admission-policy layer required before implementing a live Incus transport. It is intentionally separate from the OS-neutral target descriptor and from the in-memory lifecycle fake:

- the target descriptor expresses what an OS-family workload needs;
- the mock lifecycle proves state-machine behavior without external resources;
- this policy constrains which disposable Incus resources a future provider may touch;
- a separately reviewed transport will perform the actual Incus API operations only after explicit operator designation and qualification.

## Fail-closed defaults

The version-1 policy schema fixes both `enabled` and `disposable_project.operator_designated` to `false`. The example contains no profile, image fingerprint, instance type or workload allowlists. It therefore cannot authorize a live operation.

A future operator-designated policy must be introduced through a reviewed schema version or policy extension. Do not edit the example to enable production or infer a disposable project from an Incus default remote.

## Admission inputs

Every request must provide exactly:

- project name, which must equal the explicitly designated disposable project;
- profile name from the profile allowlist;
- immutable 64-character image fingerprint from the image allowlist;
- instance type from the container/VM allowlist;
- workload identifier from a fixed workload registry (never arbitrary shell text);
- bounded CPU, memory and disk requests;
- a lease duration no greater than the policy maximum.

Unknown fields are rejected. Remote names, endpoint URLs, credentials, host paths, devices, raw command strings and production selectors are not accepted.

## Current executable behavior

`tools/aie_incus_admission.py` validates policy and request structure and emits a deterministic, side-effect-free decision. It always blocks live execution under the version-1 fail-closed policy. It does not open a socket, invoke the Incus CLI, import images, create/start/stop/delete instances, execute guest commands, export artifacts or clean up resources.

The unit tests cover malformed policy, unknown fields, project/profile/image/workload allowlists, instance-type restrictions, resource/lease bounds and attempts to enable live execution.

## Required next stage

A live provider remains blocked until all of the following exist:

1. An operator explicitly designates a disposable Incus host and project outside this repository change.
2. Scoped credentials and transport trust are provisioned without placing secrets in source, issues or logs.
3. A separately reviewed transport maps the admitted request to Incus API operations with no default-remote fallback.
4. Image import/fingerprint, instance lifecycle, fixed workload execution, export, cancellation, lease expiry and cleanup reconciliation pass mock and disposable-host conformance.
5. Provenance ties immutable source and BDFS namespace digests to image fingerprints, Incus operation/resource IDs, workload results and exported artifact digests.
6. Independent security review approves quotas, isolation, credential scope, evidence retention and rollback.

No live Incus or production capability is claimed by this contract.
