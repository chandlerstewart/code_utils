import json
import pytest
from pathlib import Path

from deploykit import DeployConfig, write_artifacts
from deploykit.generate import (
    generate_dockerfile,
    generate_dockerignore,
    generate_railway_json,
    generate_docker_compose,
    generate_github_actions,
)


# --- Dockerfile ---

def test_dockerfile_default():
    out = generate_dockerfile(DeployConfig())
    assert "FROM python:3.12-slim" in out
    assert "uvicorn main:app" in out
    assert "8000" in out


def test_dockerfile_custom_python():
    out = generate_dockerfile(DeployConfig(python_version="3.11"))
    assert "FROM python:3.11-slim" in out


def test_dockerfile_custom_app():
    out = generate_dockerfile(DeployConfig(app="mypackage.server:create_app"))
    assert "mypackage.server:create_app" in out


def test_dockerfile_custom_port():
    out = generate_dockerfile(DeployConfig(port=9000))
    assert "9000" in out


def test_dockerfile_pip_install():
    out = generate_dockerfile(DeployConfig())
    assert "pip install" in out
    assert "pyproject.toml" in out


# --- .dockerignore ---

def test_dockerignore_excludes_venv():
    out = generate_dockerignore()
    assert ".venv/" in out


def test_dockerignore_excludes_env_files():
    out = generate_dockerignore()
    assert ".env" in out


def test_dockerignore_excludes_git():
    out = generate_dockerignore()
    assert ".git/" in out


def test_dockerignore_excludes_tests():
    out = generate_dockerignore()
    assert "tests/" in out


# --- railway.json ---

def test_railway_json_is_valid_json():
    out = generate_railway_json(DeployConfig())
    parsed = json.loads(out)
    assert isinstance(parsed, dict)


def test_railway_json_has_schema():
    parsed = json.loads(generate_railway_json(DeployConfig()))
    assert "$schema" in parsed


def test_railway_json_build_uses_dockerfile():
    parsed = json.loads(generate_railway_json(DeployConfig()))
    assert parsed["build"]["builder"] == "DOCKERFILE"


def test_railway_json_no_start_command():
    # startCommand is omitted on purpose: Railway passes it without shell expansion,
    # so $PORT arrives as a literal string. The Dockerfile CMD handles it correctly.
    parsed = json.loads(generate_railway_json(DeployConfig()))
    assert "startCommand" not in parsed["deploy"]


def test_railway_json_health_check_default():
    parsed = json.loads(generate_railway_json(DeployConfig()))
    assert parsed["deploy"]["healthcheckPath"] == "/health"


def test_railway_json_health_check_custom():
    parsed = json.loads(generate_railway_json(DeployConfig(health_check="/ping")))
    assert parsed["deploy"]["healthcheckPath"] == "/ping"


def test_railway_json_restart_policy():
    parsed = json.loads(generate_railway_json(DeployConfig()))
    assert parsed["deploy"]["restartPolicyType"] == "ON_FAILURE"


# --- docker-compose.yml ---

def test_compose_contains_app_service():
    out = generate_docker_compose(DeployConfig())
    assert "build: ." in out
    assert "8000:8000" in out


def test_compose_no_postgres_by_default():
    out = generate_docker_compose(DeployConfig())
    assert "postgres" not in out


def test_compose_no_redis_by_default():
    out = generate_docker_compose(DeployConfig())
    assert "redis" not in out


def test_compose_with_postgres():
    out = generate_docker_compose(DeployConfig(postgres=True))
    assert "postgres:16-alpine" in out
    assert "DATABASE_URL" in out
    assert "5432" in out


def test_compose_with_redis():
    out = generate_docker_compose(DeployConfig(redis=True))
    assert "redis:7-alpine" in out
    assert "REDIS_URL" in out
    assert "6379" in out


def test_compose_with_both():
    out = generate_docker_compose(DeployConfig(postgres=True, redis=True))
    assert "postgres:16-alpine" in out
    assert "redis:7-alpine" in out
    assert "depends_on" in out


def test_compose_postgres_volume():
    out = generate_docker_compose(DeployConfig(postgres=True))
    assert "postgres_data" in out


def test_compose_custom_app_name():
    out = generate_docker_compose(DeployConfig(app_name="myservice", postgres=True))
    assert "myservice" in out


# --- GitHub Actions ---

def test_github_actions_triggers_on_main():
    out = generate_github_actions(DeployConfig())
    assert "branches: [main]" in out


def test_github_actions_uses_railway_token():
    out = generate_github_actions(DeployConfig())
    assert "RAILWAY_TOKEN" in out
    assert "secrets.RAILWAY_TOKEN" in out


def test_github_actions_runs_railway_up():
    out = generate_github_actions(DeployConfig())
    assert "railway up" in out


def test_github_actions_checks_out_code():
    out = generate_github_actions(DeployConfig())
    assert "actions/checkout" in out


# --- write_artifacts ---

def test_write_artifacts_creates_all_files(tmp_path):
    cfg = DeployConfig()
    written = write_artifacts(cfg, output_dir=tmp_path)
    assert len(written) == 5
    assert (tmp_path / "Dockerfile").exists()
    assert (tmp_path / ".dockerignore").exists()
    assert (tmp_path / "railway.json").exists()
    assert (tmp_path / "docker-compose.yml").exists()
    assert (tmp_path / ".github" / "workflows" / "deploy.yml").exists()


def test_write_artifacts_raises_on_existing_without_force(tmp_path):
    cfg = DeployConfig()
    write_artifacts(cfg, output_dir=tmp_path)
    with pytest.raises(FileExistsError, match="force"):
        write_artifacts(cfg, output_dir=tmp_path, force=False)


def test_write_artifacts_force_overwrites(tmp_path):
    cfg = DeployConfig()
    write_artifacts(cfg, output_dir=tmp_path)
    written = write_artifacts(cfg, output_dir=tmp_path, force=True)
    assert len(written) == 5


def test_write_artifacts_creates_github_dir(tmp_path):
    write_artifacts(DeployConfig(), output_dir=tmp_path)
    assert (tmp_path / ".github" / "workflows").is_dir()


def test_write_artifacts_content_is_correct(tmp_path):
    cfg = DeployConfig(postgres=True)
    write_artifacts(cfg, output_dir=tmp_path)
    dockerfile = (tmp_path / "Dockerfile").read_text()
    assert "FROM python:3.12-slim" in dockerfile
    compose = (tmp_path / "docker-compose.yml").read_text()
    assert "postgres" in compose
    railway = json.loads((tmp_path / "railway.json").read_text())
    assert railway["deploy"]["healthcheckPath"] == "/health"
