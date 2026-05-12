import json
import subprocess
import sys
from pathlib import Path

import pytest

from deploykit import ScaffoldConfig, scaffold_project
from deploykit.scaffold import (
    _gen_config,
    _gen_auth,
    _gen_models,
    _gen_main,
    _gen_pyproject,
    _gen_env_example,
    _gen_dockerfile,
    _gen_railway_json,
)


# ── config.py ─────────────────────────────────────────────────────────────────

def test_config_has_base_config():
    out = _gen_config(ScaffoldConfig(name="app"))
    assert "BaseConfig" in out
    assert "config = Config.load()" in out


def test_config_db_sqlite():
    out = _gen_config(ScaffoldConfig(name="app", db=True, postgres=False))
    assert "sqlite+aiosqlite" in out


def test_config_db_postgres():
    out = _gen_config(ScaffoldConfig(name="app", db=True, postgres=True))
    assert "postgresql+asyncpg" in out


def test_config_no_db():
    out = _gen_config(ScaffoldConfig(name="app", db=False))
    assert "database_url" not in out


def test_config_auth_includes_jwt_secret():
    out = _gen_config(ScaffoldConfig(name="app", auth=True))
    assert "jwt_secret" in out


def test_config_no_auth():
    out = _gen_config(ScaffoldConfig(name="app", auth=False))
    assert "jwt_secret" not in out


def test_config_stripe():
    out = _gen_config(ScaffoldConfig(name="app", stripe=True))
    assert "stripe_secret_key" in out
    assert "stripe_webhook_secret" in out


def test_config_storage():
    out = _gen_config(ScaffoldConfig(name="app", storage=True))
    assert "s3_bucket" in out
    assert "aws_access_key_id" in out


# ── models.py ─────────────────────────────────────────────────────────────────

def test_models_has_item():
    out = _gen_models(ScaffoldConfig(name="app"))
    assert "class Item" in out
    assert "Model" in out


def test_models_has_sqlmodel_import():
    out = _gen_models(ScaffoldConfig(name="app"))
    assert "from dbkit import Model" in out


# ── auth.py ───────────────────────────────────────────────────────────────────

def test_auth_has_all_endpoints():
    out = _gen_auth(ScaffoldConfig(name="app"))
    assert "RegisterEndpoint" in out
    assert "LoginEndpoint" in out
    assert "RefreshEndpoint" in out
    assert "MeEndpoint" in out


def test_auth_uses_authkit():
    out = _gen_auth(ScaffoldConfig(name="app"))
    assert "from authkit import AuthKit" in out
    assert "AuthKit(secret_key=config.jwt_secret)" in out


def test_auth_hash_password_called():
    out = _gen_auth(ScaffoldConfig(name="app"))
    assert "auth.hash_password" in out


def test_auth_verify_request_called():
    out = _gen_auth(ScaffoldConfig(name="app"))
    assert "auth.verify_request" in out


# ── main.py ───────────────────────────────────────────────────────────────────

def test_main_has_health_endpoint():
    out = _gen_main(ScaffoldConfig(name="app"))
    assert '/health' in out
    assert "status" in out


def test_main_has_backendkit():
    out = _gen_main(ScaffoldConfig(name="app"))
    assert "BackendKit" in out
    assert "app = kit.app" in out


def test_main_with_db_has_startup():
    out = _gen_main(ScaffoldConfig(name="app", db=True))
    assert "startup" in out
    assert "Database" in out


def test_main_without_db_no_startup():
    out = _gen_main(ScaffoldConfig(name="app", db=False))
    assert "Database" not in out


def test_main_with_auth_registers_endpoints():
    out = _gen_main(ScaffoldConfig(name="app", auth=True))
    assert "RegisterEndpoint" in out
    assert "/auth/register" in out
    assert "/auth/me" in out


def test_main_without_auth_no_auth_routes():
    out = _gen_main(ScaffoldConfig(name="app", auth=False))
    assert "RegisterEndpoint" not in out


# ── pyproject.toml ────────────────────────────────────────────────────────────

def test_pyproject_has_name():
    out = _gen_pyproject(ScaffoldConfig(name="my_app"))
    assert 'name = "my-app"' in out


def test_pyproject_has_backendkit():
    out = _gen_pyproject(ScaffoldConfig(name="app"))
    assert '"backendkit"' in out
    assert '"configkit"' in out


def test_pyproject_with_db_has_dbkit():
    out = _gen_pyproject(ScaffoldConfig(name="app", db=True))
    assert '"dbkit"' in out


def test_pyproject_without_db_no_dbkit():
    out = _gen_pyproject(ScaffoldConfig(name="app", db=False))
    assert '"dbkit"' not in out


def test_pyproject_with_auth_has_authkit():
    out = _gen_pyproject(ScaffoldConfig(name="app", auth=True))
    assert '"authkit"' in out


def test_pyproject_without_auth_no_authkit():
    out = _gen_pyproject(ScaffoldConfig(name="app", auth=False))
    assert '"authkit"' not in out


def test_pyproject_postgres_has_asyncpg():
    out = _gen_pyproject(ScaffoldConfig(name="app", postgres=True))
    assert "asyncpg" in out


# ── .env.example ─────────────────────────────────────────────────────────────

def test_env_example_has_db_url():
    out = _gen_env_example(ScaffoldConfig(name="app", db=True))
    assert "DATABASE_URL" in out


def test_env_example_no_db_url_when_no_db():
    out = _gen_env_example(ScaffoldConfig(name="app", db=False))
    assert "DATABASE_URL" not in out


def test_env_example_has_jwt_secret():
    out = _gen_env_example(ScaffoldConfig(name="app", auth=True))
    assert "JWT_SECRET" in out


def test_env_example_stripe():
    out = _gen_env_example(ScaffoldConfig(name="app", stripe=True))
    assert "STRIPE_SECRET_KEY" in out
    assert "STRIPE_WEBHOOK_SECRET" in out


def test_env_example_storage():
    out = _gen_env_example(ScaffoldConfig(name="app", storage=True))
    assert "S3_BUCKET" in out
    assert "AWS_ACCESS_KEY_ID" in out


# ── Dockerfile ────────────────────────────────────────────────────────────────

def test_dockerfile_copies_project():
    cfg = ScaffoldConfig(name="my_app")
    out = _gen_dockerfile(cfg)
    assert "COPY apps/my_app/api/" in out


def test_dockerfile_installs_configkit():
    out = _gen_dockerfile(ScaffoldConfig(name="app"))
    assert "packages/configkit" in out


def test_dockerfile_installs_authkit_when_auth():
    out = _gen_dockerfile(ScaffoldConfig(name="app", auth=True))
    assert "authkit" in out


def test_dockerfile_no_authkit_when_no_auth():
    out = _gen_dockerfile(ScaffoldConfig(name="app", auth=False))
    assert "authkit" not in out


def test_dockerfile_port_expansion():
    out = _gen_dockerfile(ScaffoldConfig(name="app", port=9000))
    assert "${PORT:-9000}" in out


def test_dockerfile_no_start_command_override():
    # CMD handles port; startCommand in railway.json would break $PORT expansion
    out = _gen_dockerfile(ScaffoldConfig(name="app"))
    assert "CMD uvicorn" in out
    assert "${PORT:-" in out


# ── railway.json ──────────────────────────────────────────────────────────────

def test_scaffold_railway_json_no_start_command():
    parsed = json.loads(_gen_railway_json(ScaffoldConfig(name="app")))
    assert "startCommand" not in parsed["deploy"]


def test_scaffold_railway_json_has_health_check():
    parsed = json.loads(_gen_railway_json(ScaffoldConfig(name="app")))
    assert parsed["deploy"]["healthcheckPath"] == "/health"


def test_scaffold_railway_json_uses_dockerfile_builder():
    parsed = json.loads(_gen_railway_json(ScaffoldConfig(name="app")))
    assert parsed["build"]["builder"] == "DOCKERFILE"


# ── scaffold_project ──────────────────────────────────────────────────────────

def test_scaffold_creates_all_files_with_auth_and_db(tmp_path):
    cfg = ScaffoldConfig(name="myapp", auth=True, db=True)
    written = scaffold_project(cfg, output_dir=tmp_path)
    paths = {Path(p).name for p in written}
    assert "__init__.py" in paths
    assert "config.py" in paths
    assert "models.py" in paths
    assert "auth.py" in paths
    assert "main.py" in paths
    assert "pyproject.toml" in paths
    assert ".env.example" in paths
    assert "Dockerfile" in paths
    assert "railway.json" in paths
    assert "docker-compose.yml" in paths
    assert "deploy.yml" in paths


def test_scaffold_no_models_without_db(tmp_path):
    cfg = ScaffoldConfig(name="myapp", db=False)
    written = scaffold_project(cfg, output_dir=tmp_path)
    assert not (tmp_path / "app" / "models.py").exists()


def test_scaffold_no_auth_without_auth(tmp_path):
    cfg = ScaffoldConfig(name="myapp", auth=False)
    written = scaffold_project(cfg, output_dir=tmp_path)
    assert not (tmp_path / "app" / "auth.py").exists()


def test_scaffold_raises_on_existing_without_force(tmp_path):
    cfg = ScaffoldConfig(name="myapp")
    scaffold_project(cfg, output_dir=tmp_path)
    with pytest.raises(FileExistsError, match="force"):
        scaffold_project(cfg, output_dir=tmp_path, force=False)


def test_scaffold_force_overwrites(tmp_path):
    cfg = ScaffoldConfig(name="myapp")
    scaffold_project(cfg, output_dir=tmp_path)
    written = scaffold_project(cfg, output_dir=tmp_path, force=True)
    assert len(written) > 0


def test_scaffold_creates_github_dir(tmp_path):
    scaffold_project(ScaffoldConfig(name="myapp"), output_dir=tmp_path)
    assert (tmp_path / ".github" / "workflows").is_dir()


# ── CLI: new command ──────────────────────────────────────────────────────────

def run_cli(*args, cwd=None):
    return subprocess.run(
        [sys.executable, "-m", "deploykit.cli", *args],
        capture_output=True, text=True, cwd=cwd,
    )


def test_cli_new_creates_project(tmp_path):
    result = run_cli("new", "my_project", "--output", str(tmp_path))
    assert result.returncode == 0, result.stderr
    # CLI puts the backend under apps/<name>/api/
    assert (tmp_path / "apps" / "my_project" / "api" / "app" / "main.py").exists()
    assert (tmp_path / "apps" / "my_project" / "api" / "pyproject.toml").exists()
    assert (tmp_path / "apps" / "my_project" / "api" / "Dockerfile").exists()


def test_cli_new_prints_next_steps(tmp_path):
    result = run_cli("new", "my_project", "--output", str(tmp_path))
    assert "Next steps" in result.stdout
    assert "Dockerfile" in result.stdout


def test_cli_new_no_auth_skips_auth_file(tmp_path):
    run_cli("new", "my_project", "--no-auth", "--output", str(tmp_path))
    assert not (tmp_path / "apps" / "my_project" / "api" / "app" / "auth.py").exists()


def test_cli_new_no_db_skips_models_file(tmp_path):
    run_cli("new", "my_project", "--no-db", "--output", str(tmp_path))
    assert not (tmp_path / "apps" / "my_project" / "api" / "app" / "models.py").exists()


def test_cli_new_fails_on_existing(tmp_path):
    run_cli("new", "my_project", "--output", str(tmp_path))
    result = run_cli("new", "my_project", "--output", str(tmp_path))
    assert result.returncode == 1
    assert "error" in result.stderr.lower()


def test_cli_new_force_overwrites(tmp_path):
    run_cli("new", "my_project", "--output", str(tmp_path))
    result = run_cli("new", "my_project", "--force", "--output", str(tmp_path))
    assert result.returncode == 0
