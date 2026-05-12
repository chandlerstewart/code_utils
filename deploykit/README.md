# deploykit

One command to scaffold production deployment files for a Python backend on Railway.

## Installation

```bash
pip install -e .
```

## Usage

Run this once in the root of your project:

```bash
deploykit init
```

With PostgreSQL and Redis:

```bash
deploykit init --postgres --redis
```

This generates 5 files:

```
Dockerfile
.dockerignore
railway.json
docker-compose.yml
.github/workflows/deploy.yml
```

---

## Options

```
deploykit init [OPTIONS]

--app MODULE:VAR     App entry point          (default: main:app)
--python VERSION     Python version           (default: 3.12)
--health PATH        Health check path        (default: /health)
--port PORT          App port                 (default: 8000)
--name NAME          Service name in compose  (default: app)
--postgres           Add PostgreSQL service
--redis              Add Redis service
--force              Overwrite existing files
--output DIR         Output directory         (default: current directory)
```

### Examples

```bash
# Custom entry point and Python version
deploykit init --app server:create_app --python 3.11

# Full stack with all services
deploykit init --postgres --redis --name myapp

# Re-generate, overwriting existing files
deploykit init --force
```

---

## Generated files

### `Dockerfile`

Production-ready image based on `python:3.12-slim`. Installs dependencies from `pyproject.toml`, then copies source. Uses Railway's `$PORT` env var automatically.

```dockerfile
FROM python:3.12-slim
WORKDIR /app
COPY pyproject.toml ./
RUN pip install --no-cache-dir .
COPY . .
CMD uvicorn main:app --host 0.0.0.0 --port ${PORT:-8000}
```

### `railway.json`

Tells Railway how to build and run your service. Points to the Dockerfile, sets the start command, and configures the health check path and restart policy.

### `docker-compose.yml`

Local development environment. Runs your app alongside any requested services:

```bash
docker compose up
```

With `--postgres`, a `postgres:16-alpine` container is added and `DATABASE_URL` is pre-wired. With `--redis`, a `redis:7-alpine` container is added and `REDIS_URL` is pre-wired.

### `.dockerignore`

Excludes `.venv`, `.env` files, `.git`, `__pycache__`, `tests`, and build artifacts from the Docker image.

### `.github/workflows/deploy.yml`

GitHub Actions workflow that deploys to Railway on every push to `main`. Requires `RAILWAY_TOKEN` to be set as a GitHub repository secret.

---

## Deploying to Railway

After running `deploykit init`:

1. Push your project to GitHub
2. Go to [railway.app](https://railway.app) → New Project → Deploy from GitHub repo
3. Select your repository — Railway picks up `railway.json` automatically
4. Add your environment variables in the Railway dashboard (Settings → Variables)
5. Add `RAILWAY_TOKEN` to your GitHub repository secrets (Settings → Secrets → Actions)
   - Get your token from Railway: Account Settings → Tokens
6. If using PostgreSQL: add the Postgres plugin in Railway, then copy `DATABASE_URL` into your variables
7. If using Redis: add the Redis plugin, then copy `REDIS_URL` into your variables

After that, every push to `main` deploys automatically.

---

## Using with backendkit

If your app is a `backendkit` project, make sure you have a `/health` endpoint registered. The simplest version:

```python
from pydantic import BaseModel
from backendkit import BackendKit, Endpoint

kit = BackendKit()

class HealthResponse(BaseModel):
    status: str = "ok"

@kit.endpoint("/health", method="GET")
class HealthEndpoint(Endpoint[BaseModel, HealthResponse]):
    async def handle(self, request) -> HealthResponse:
        return HealthResponse()
```
