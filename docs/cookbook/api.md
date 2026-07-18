# API cookbook

The FastAPI control plane is one app over one `JeevsPlatform`. Build it with
the factory and serve with uvicorn:

```python
from jeevs.api import create_app

app = create_app()          # factory; builds a keyless platform by default
```

```bash
uvicorn 'jeevs.api:create_app' --factory --host 0.0.0.0 --port 8000
```

Health and metrics are unauthenticated for operations:

```bash
curl -fsS http://localhost:8000/api/v1/health
curl -fsS http://localhost:8000/api/v1/metrics
```

Everything under `/api/v1` is versioned; the deployment artifacts in
[`deploy/`](../../deploy/) target this exact entry point. Provide
`ANTHROPIC_API_KEY` for model-backed generation — reads work without it.

Full endpoint reference:
[`docs/control-plane/api-reference.md`](../control-plane/api-reference.md).
