import json
import subprocess
import sys
from pathlib import Path


def run_cli(*args, cwd=None):
    result = subprocess.run(
        [sys.executable, "-m", "deploykit.cli", *args],
        capture_output=True,
        text=True,
        cwd=cwd,
    )
    return result


def test_cli_init_creates_files(tmp_path):
    result = run_cli("init", "--output", str(tmp_path))
    assert result.returncode == 0
    assert (tmp_path / "Dockerfile").exists()
    assert (tmp_path / "railway.json").exists()
    assert (tmp_path / "docker-compose.yml").exists()
    assert (tmp_path / ".dockerignore").exists()
    assert (tmp_path / ".github" / "workflows" / "deploy.yml").exists()


def test_cli_init_prints_created_files(tmp_path):
    result = run_cli("init", "--output", str(tmp_path))
    assert "created" in result.stdout
    assert "5 files written" in result.stdout


def test_cli_init_prints_next_steps(tmp_path):
    result = run_cli("init", "--output", str(tmp_path))
    assert "Next steps" in result.stdout
    assert "railway.app" in result.stdout


def test_cli_init_custom_app(tmp_path):
    run_cli("init", "--app", "server:create_app", "--output", str(tmp_path))
    dockerfile = (tmp_path / "Dockerfile").read_text()
    assert "server:create_app" in dockerfile


def test_cli_init_with_postgres(tmp_path):
    run_cli("init", "--postgres", "--output", str(tmp_path))
    compose = (tmp_path / "docker-compose.yml").read_text()
    assert "postgres" in compose


def test_cli_init_with_redis(tmp_path):
    run_cli("init", "--redis", "--output", str(tmp_path))
    compose = (tmp_path / "docker-compose.yml").read_text()
    assert "redis" in compose


def test_cli_init_postgres_next_steps(tmp_path):
    result = run_cli("init", "--postgres", "--output", str(tmp_path))
    assert "PostgreSQL" in result.stdout


def test_cli_init_redis_next_steps(tmp_path):
    result = run_cli("init", "--redis", "--output", str(tmp_path))
    assert "Redis" in result.stdout


def test_cli_init_fails_on_existing_files(tmp_path):
    run_cli("init", "--output", str(tmp_path))
    result = run_cli("init", "--output", str(tmp_path))
    assert result.returncode == 1
    assert "error" in result.stderr.lower()


def test_cli_init_force_overwrites(tmp_path):
    run_cli("init", "--output", str(tmp_path))
    result = run_cli("init", "--force", "--output", str(tmp_path))
    assert result.returncode == 0


def test_cli_custom_health_check(tmp_path):
    run_cli("init", "--health", "/ping", "--output", str(tmp_path))
    railway = json.loads((tmp_path / "railway.json").read_text())
    assert railway["deploy"]["healthcheckPath"] == "/ping"


def test_cli_custom_python_version(tmp_path):
    run_cli("init", "--python", "3.11", "--output", str(tmp_path))
    dockerfile = (tmp_path / "Dockerfile").read_text()
    assert "python:3.11-slim" in dockerfile
