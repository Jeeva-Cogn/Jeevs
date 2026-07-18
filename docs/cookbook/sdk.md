# SDK cookbook

The `JeevsClient` speaks to the platform two ways with one interface.

## Local mode (in-process)

```python
from jeevs.platform import JeevsPlatform
from jeevs.sdk import JeevsClient

platform = JeevsPlatform()
await platform.start()
client = JeevsClient.local(platform)
assert client.is_local
```

## Remote mode (over the control plane)

```python
from jeevs.sdk import JeevsClient

client = JeevsClient(base_url="http://localhost:8000", api_key="...")
```

Both expose the same `submit` / `status` / `report` methods, so code written
against the client runs unchanged in either mode — develop locally, deploy
remotely. See
[`docs/control-plane/sdk-guide.md`](../control-plane/sdk-guide.md) for the
full surface.
