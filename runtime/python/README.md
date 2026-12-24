# IES Incus Runtime (Python)

The Python runtime package is the first executable provider artifact published by
Incus Engine Subsystem (IES). It centralizes Incus transport, remote connection
management, lifecycle operations, event streaming, and host-resource access.

## Install

```bash
python -m pip install "ies-incus-runtime @ git+https://github.com/Interested-Deving-1896/Incus-Engine-Subsystem.git@<commit>#subdirectory=runtime/python"
```

Consumers should pin an immutable IES commit or released version. Do not track a
moving branch in production.

## Use

```python
from ies_incus_runtime import IncusClient, IncusError

client = IncusClient()  # local Incus Unix socket
instances = await client.list_instances()
await client.aclose()
```

The client preserves the existing KIM Incus client method surface for the initial
migration. `get_provider_metadata()` exposes the runtime API major/minor version
and the capabilities implemented by this package. Its public API is versioned independently from the IES consumer
capability contract. Consumers must retain a verified fallback until parity
tests pass for the operations they use.

## Compatibility and safety

- Python 3.11 or newer.
- Incus REST API transport through a local Unix socket or configured remote.
- Remote TLS certificate verification is enabled by default using the system
  trust store. For a private Incus CA, pass its PEM bundle as `tls_ca` when
  registering a remote. Client authentication requires both `tls_cert` and
  `tls_key`; supplying only one is rejected. Do not disable certificate
  verification in production.
- The runtime does not shell out to the Incus CLI.
- IES owns this implementation; downstream consumers must not fork or vendor
  divergent copies without an explicit compatibility plan.

See the IES consumer contract at
`contracts/consumers/kapsule-incus-manager/v1/capabilities.yml`.
