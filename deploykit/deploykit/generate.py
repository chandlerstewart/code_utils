from __future__ import annotations

import json
from dataclasses import dataclass, field
from pathlib import Path


@dataclass
class DeployConfig:
    app: str = "main:app"
    python_version: str = "3.12"
    health_check: str = "/health"
    postgres: bool = False
    redis: bool = False
    port: int = 8000
    app_name: str = "app"


def generate_dockerfile(cfg: DeployConfig) -> str:
    return f"""\
FROM python:{cfg.python_version}-slim

WORKDIR /app

COPY pyproject.toml ./
RUN pip install --no-cache-dir .

COPY . .

CMD uvicorn {cfg.app} --host 0.0.0.0 --port ${{PORT:-{cfg.port}}}
"""


def generate_dockerignore() -> str:
    return """\
__pycache__/
*.pyc
*.pyo
.venv/
venv/
.env
.env.*
*.egg-info/
dist/
build/
.git/
.github/
.pytest_cache/
tests/
"""


def generate_railway_json(cfg: DeployConfig) -> str:
    # Note: startCommand is intentionally absent. Railway passes it to the shell
    # without expansion, so $PORT arrives as a literal string and uvicorn rejects it.
    # The Dockerfile CMD uses shell form which expands ${PORT:-<default>} correctly.
    config = {
        "$schema": "https://railway.app/railway.schema.json",
        "build": {
            "builder": "DOCKERFILE",
            "dockerfilePath": "Dockerfile",
        },
        "deploy": {
            "healthcheckPath": cfg.health_check,
            "restartPolicyType": "ON_FAILURE",
            "restartPolicyMaxRetries": 10,
        },
    }
    return json.dumps(config, indent=2) + "\n"


def generate_docker_compose(cfg: DeployConfig) -> str:
    services: dict = {
        cfg.app_name: {
            "build": ".",
            "ports": [f"{cfg.port}:{cfg.port}"],
            "env_file": [".env"],
            "environment": {},
            "depends_on": [],
        }
    }

    volumes: dict = {}

    if cfg.postgres:
        services[cfg.app_name]["environment"]["DATABASE_URL"] = (
            f"postgresql://postgres:postgres@db:5432/{cfg.app_name}"
        )
        services[cfg.app_name]["depends_on"].append("db")
        services["db"] = {
            "image": "postgres:16-alpine",
            "environment": {
                "POSTGRES_DB": cfg.app_name,
                "POSTGRES_USER": "postgres",
                "POSTGRES_PASSWORD": "postgres",
            },
            "ports": ["5432:5432"],
            "volumes": ["postgres_data:/var/lib/postgresql/data"],
        }
        volumes["postgres_data"] = None

    if cfg.redis:
        services[cfg.app_name]["environment"]["REDIS_URL"] = "redis://redis:6379"
        services[cfg.app_name]["depends_on"].append("redis")
        services["redis"] = {
            "image": "redis:7-alpine",
            "ports": ["6379:6379"],
        }

    if not services[cfg.app_name]["environment"]:
        del services[cfg.app_name]["environment"]
    if not services[cfg.app_name]["depends_on"]:
        del services[cfg.app_name]["depends_on"]

    return _render_yaml({"services": services, **({"volumes": volumes} if volumes else {})})


def generate_github_actions(cfg: DeployConfig) -> str:
    return f"""\
name: Deploy to Railway

on:
  push:
    branches: [main]

jobs:
  deploy:
    runs-on: ubuntu-latest
    steps:
      - uses: actions/checkout@v4

      - name: Install Railway CLI
        run: npm install -g @railway/cli

      - name: Deploy
        run: railway up --detach
        env:
          RAILWAY_TOKEN: ${{{{ secrets.RAILWAY_TOKEN }}}}
"""


# --- artifact writer ---

ARTIFACTS = {
    "Dockerfile": generate_dockerfile,
    ".dockerignore": lambda _: generate_dockerignore(),
    "railway.json": generate_railway_json,
    "docker-compose.yml": generate_docker_compose,
    ".github/workflows/deploy.yml": generate_github_actions,
}


def write_artifacts(
    cfg: DeployConfig,
    output_dir: Path = Path("."),
    force: bool = False,
) -> list[str]:
    """
    Write deployment files to output_dir. Returns list of written file paths.
    Raises FileExistsError if a file already exists and force=False.
    """
    written = []
    for filename, generator in ARTIFACTS.items():
        dest = output_dir / filename
        if dest.exists() and not force:
            raise FileExistsError(
                f"{dest} already exists — pass force=True or use --force to overwrite"
            )
        dest.parent.mkdir(parents=True, exist_ok=True)
        dest.write_text(generator(cfg), encoding="utf-8")
        written.append(str(dest))
    return written


# --- minimal YAML renderer (no PyYAML dependency) ---

def _render_yaml(obj, indent: int = 0) -> str:
    lines = []
    pad = "  " * indent
    if isinstance(obj, dict):
        for key, value in obj.items():
            if value is None:
                lines.append(f"{pad}{key}:")
            elif isinstance(value, (dict, list)):
                lines.append(f"{pad}{key}:")
                lines.append(_render_yaml(value, indent + 1))
            else:
                lines.append(f"{pad}{key}: {_yaml_scalar(value)}")
    elif isinstance(obj, list):
        for item in obj:
            if isinstance(item, (dict, list)):
                lines.append(f"{pad}-")
                lines.append(_render_yaml(item, indent + 1))
            else:
                lines.append(f"{pad}- {_yaml_scalar(item)}")
    return "\n".join(lines)


def _yaml_scalar(value) -> str:
    if isinstance(value, bool):
        return "true" if value else "false"
    if isinstance(value, str) and any(c in value for c in ":{},[]|>&*!,'\""):
        return f'"{value}"'
    return str(value)
