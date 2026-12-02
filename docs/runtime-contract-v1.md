# IES Runtime Contract v1

**Status:** Draft specification; publishing this contract does not imply a provider implementation or live endpoint.  
**Contract version:** `1.0.0`  
**Schemas:** `schemas/runtime/v1/`

## Purpose and ownership

This contract lets independently versioned consumers (including BDFS and KIM) discover IES capabilities and, only when explicitly enabled, request provider operations.

- IES owns provider orchestration and only the capabilities it explicitly advertises.
- Component repositories remain authoritative for their implementations.
- Consumers retain filesystem, workspace, snapshot, packaging and policy responsibilities.
- Incus remains the execution substrate. Registration alone grants no host, project, image or instance permissions.
- A component in `components.yml` is not automatically an available or authorized runtime capability.

## Versioning and compatibility

The contract version is independent of IES/component release versions and uses SemVer. MAJOR changes are wire/semantic breaking changes; MINOR changes add backward-compatible optional fields or operations; PATCH changes clarify behavior without changing the wire contract. Providers advertise the exact version. Consumers reject unknown major versions and fail closed for unknown operations, capability states, malformed evidence or stale discovery. Consumers ignore unknown optional response fields but never infer support for an unknown operation.

## Discovery

`/.well-known/ies-runtime` returns a descriptor conforming to `runtime-descriptor.schema.json`; `GET /v1/capabilities` returns `capabilities.schema.json`. Capability states are:

- `supported`: advertised; authorization is still required.
- `unavailable`: known capability temporarily unavailable.
- `unsupported`: not implemented.
- `degraded`: only documented reduced behavior is available.
- `unknown`: state cannot be established; MUST be treated as non-executable.

Discovery is advisory, time-bounded and never an authorization decision. Consumers refresh before delegation and honor `expires_at`.

## Transport and deployment

The v1 binding is UTF-8 JSON over HTTP semantics. Remote deployments MUST use HTTPS (TLS 1.2+); cleartext remote HTTP is forbidden. A local provider MAY expose identical routes over a Unix-domain socket, with restrictive socket permissions and peer-credential checks. Local transport does not bypass operation authorization. No default port, socket path, service manager or deployment mode is assumed.

## Identity and authorization

Every operation requires an authenticated caller. Remote deployments use a short-lived bearer token with provider-specific audience and operation scopes. Providers validate issuer, audience, expiry and scopes and bind the principal to resource/project policy. Local deployments authenticate peer identity and apply equivalent operation-level authorization.

Scopes: `ies.images.resolve`, `ies.images.publish`, `ies.instances.inspect`, `ies.instances.create`, `ies.instances.start`, `ies.instances.stop`, `ies.instances.delete`. Providers may apply narrower constraints. Discovery never grants scopes. Credentials MUST NOT appear in registry files, schemas, fixtures, URLs, logs or operation bodies.

Host configuration, storage destruction, kernel changes, network/firewall changes and arbitrary host command execution are outside v1.

## Operations

- `POST /v1/operations`: submit an operation request.
- `GET /v1/operations/{request_id}`: read operation state and evidence.
- `DELETE /v1/operations/{request_id}`: request best-effort cancellation. A provider reports `cancelled` only after confirming cancellation; completed work is not retroactively cancelled.

Operation IDs: `images.resolve`, `images.publish`, `instances.inspect`, `instances.create`, `instances.start`, `instances.stop`, `instances.delete`. Each is advertised independently. Delegation is allowed only when discovery says `supported`, authorization succeeds, the request validates and the target is within provider ownership.

Requests include caller-generated UUID `request_id`, bounded `timeout_ms`, and an `idempotency_key` for retry-safe mutation. Reusing a key with a different body MUST return `IDEMPOTENCY_CONFLICT`. Providers document idempotency-record retention. Timeout does not prove failure; consumers query request status before retrying.

## Errors

Stable codes in `error.schema.json`: `AUTHENTICATION_REQUIRED`, `AUTHORIZATION_DENIED`, `CAPABILITY_UNAVAILABLE`, `CAPABILITY_UNSUPPORTED`, `CONTRACT_VERSION_UNSUPPORTED`, `INVALID_REQUEST`, `RESOURCE_NOT_FOUND`, `RESOURCE_CONFLICT`, `IDEMPOTENCY_CONFLICT`, `OPERATION_TIMEOUT`, `OPERATION_CANCELLED`, `PROVIDER_UNAVAILABLE`, `INTERNAL_ERROR`. Messages are diagnostic and MUST NOT contain credentials.

## Evidence and independent readback

Successful mutations MUST include evidence identifying provider, request, operation, resource, observation time and result digest, plus a verification record using provider readback, consumer readback or Incus API readback. A consumer MUST NOT treat an unverified provider assertion as independent proof; consumer conformance tests perform independent readback where the operation/test environment permits it. Evidence is audit data, not a credential.

## Offline/advisory mode and fallback

If IES is absent, unreachable, incompatible, unauthorized, or reports `unknown`, `unavailable`, `unsupported` or `degraded` for a required capability, the consumer MUST NOT delegate that operation. It may continue consumer-owned work and use its documented local Incus fallback if policy permits. It must disclose fallback use and never claim IES performed the operation.

## Conformance and release gate

Provider conformance requires schema validation, positive/negative fixtures, authorization, idempotency/cancellation, timeout/error and evidence/readback tests. Consumer conformance requires fail-closed discovery, version negotiation, authorization handling and independent verification. Production-ready status requires an exact-version BDFS integration and at least one additional consumer (for example KIM) tested against a real provider. This repository currently publishes specification and fixtures only; no production provider is declared conformant.
