"""
scaffold.py — generate a new app skeleton inside this monorepo.

Usage (via CLI):
    deploykit new my_app --auth --db --postgres

Generates:
    my_app/
        app/__init__.py
        app/config.py
        app/models.py       (--db)
        app/auth.py         (--auth)
        app/main.py
        pyproject.toml
        .env.example
        Dockerfile          (monorepo-aware; build context = repo root)
        railway.json
        docker-compose.yml
        .github/workflows/deploy.yml
"""

from __future__ import annotations

import json
from dataclasses import dataclass, field
from pathlib import Path


@dataclass
class ScaffoldConfig:
    name: str                           # project/directory name, e.g. "my_app"
    auth: bool = True                   # include auth endpoints
    db: bool = True                     # include database setup
    postgres: bool = False              # postgres (else sqlite)
    redis: bool = False                 # include redis service
    stripe: bool = False                # include stripe billing
    storage: bool = False               # include file storage
    python_version: str = "3.12"
    port: int = 8001                    # API port (auto-assigned by ports.get_or_assign)
    web_port: int = 3001                # Web dev-server port


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

def _deps(cfg: ScaffoldConfig) -> list[str]:
    deps = ["backendkit", "configkit"]
    if cfg.db:
        deps.append("dbkit")
    if cfg.auth:
        deps.append("authkit")
    if cfg.stripe:
        deps.append("stripekit")
    if cfg.storage:
        deps.append("storagekit")
    deps.append(f"uvicorn[standard]>=0.30")
    deps.append("aiosqlite>=0.20")
    if cfg.postgres:
        deps.append("asyncpg>=0.29")
    return deps


def _local_libs(cfg: ScaffoldConfig) -> list[str]:
    """Ordered list of local kit directories to COPY+install in the Dockerfile."""
    libs = ["configkit", "backendkit"]
    if cfg.db:
        libs.append("dbkit")
    if cfg.auth:
        libs.append("authkit")
    if cfg.stripe:
        libs.append("stripekit")
    if cfg.storage:
        libs.append("storagekit")
    return libs


def _pip_arg(lib: str) -> str:
    """Return the pip install argument for a local lib (adds extras where needed)."""
    extras = {"backendkit": "[sqlite]", "dbkit": "[all]"}
    e = extras.get(lib, "")
    return f'"./libs/{lib}{e}"' if e else f"./libs/{lib}"


# ---------------------------------------------------------------------------
# Template generators
# ---------------------------------------------------------------------------

def _gen_init(cfg: ScaffoldConfig) -> str:
    return ""


def _gen_config(cfg: ScaffoldConfig) -> str:
    lines = ["from configkit import BaseConfig", "", "", "class Config(BaseConfig):"]
    if cfg.db:
        if cfg.postgres:
            lines.append(
                '    database_url: str = "postgresql+asyncpg://user:password@localhost:5432/app"'
            )
        else:
            lines.append('    database_url: str = "sqlite+aiosqlite:///./app.db"')
    if cfg.auth:
        lines.append('    jwt_secret: str = "change-me-in-production-32b"')
    if cfg.stripe:
        lines.append('    stripe_secret_key: str = ""')
        lines.append('    stripe_webhook_secret: str = ""')
    if cfg.storage:
        lines.append('    s3_bucket: str = ""')
        lines.append('    s3_region: str = "us-east-1"')
        lines.append('    aws_access_key_id: str = ""')
        lines.append('    aws_secret_access_key: str = ""')
    lines += ["", "", "config = Config.load()"]
    return "\n".join(lines) + "\n"


def _gen_models(cfg: ScaffoldConfig) -> str:
    return """\
from typing import Optional

from sqlmodel import Field

from dbkit import Model


class Item(Model, table=True):
    id: Optional[int] = Field(default=None, primary_key=True)
    name: str
    done: bool = False
"""


def _gen_auth(cfg: ScaffoldConfig) -> str:
    return """\
from pydantic import BaseModel
from backendkit import Endpoint
from authkit import AuthKit

from .config import config

auth = AuthKit(secret_key=config.jwt_secret)


# ── shared response ────────────────────────────────────────────────────────

class TokenResponse(BaseModel):
    access_token: str
    refresh_token: str
    token_type: str = "bearer"


# ── register ───────────────────────────────────────────────────────────────

class RegisterRequest(BaseModel):
    email: str
    password: str
    name: str


class RegisterEndpoint(Endpoint):
    request_type = RegisterRequest
    response_type = TokenResponse

    async def handle(self, request: RegisterRequest) -> TokenResponse:
        hashed = auth.hash_password(request.password)
        # TODO: persist user to the database using hashed password
        pair = auth.create_token_pair({"sub": request.email, "name": request.name})
        return TokenResponse(access_token=pair.access_token, refresh_token=pair.refresh_token)


# ── login ──────────────────────────────────────────────────────────────────

class LoginRequest(BaseModel):
    email: str
    password: str


class LoginEndpoint(Endpoint):
    request_type = LoginRequest
    response_type = TokenResponse

    async def handle(self, request: LoginRequest) -> TokenResponse:
        # TODO: fetch user from db, then:
        # auth.verify_password(request.password, user.hashed_password)
        pair = auth.create_token_pair({"sub": request.email})
        return TokenResponse(access_token=pair.access_token, refresh_token=pair.refresh_token)


# ── refresh ────────────────────────────────────────────────────────────────

class RefreshRequest(BaseModel):
    refresh_token: str


class RefreshEndpoint(Endpoint):
    request_type = RefreshRequest
    response_type = TokenResponse

    async def handle(self, request: RefreshRequest) -> TokenResponse:
        pair = auth.refresh(request.refresh_token)
        return TokenResponse(access_token=pair.access_token, refresh_token=pair.refresh_token)


# ── me ─────────────────────────────────────────────────────────────────────

class MeResponse(BaseModel):
    sub: str


class MeEndpoint(Endpoint):
    request_type = None
    response_type = MeResponse

    async def authenticate(self) -> None:
        self.claims = auth.verify_request(self.context)

    async def handle(self, request=None) -> MeResponse:
        return MeResponse(sub=self.claims["sub"])
"""


def _gen_main(cfg: ScaffoldConfig) -> str:
    lines = [
        "from backendkit import BackendKit",
        "",
        f'kit = BackendKit(title="{cfg.name}")',
        "app = kit.app",
        "",
        "",
        '@app.get("/health")',
        "async def health():",
        '    return {"status": "ok"}',
    ]

    if cfg.db:
        lines += [
            "",
            "",
            "# ── database ──────────────────────────────────────────────────────────────",
            "from dbkit import Database",
            "from .config import config",
            "",
            "db = Database(config.database_url)",
            "",
            "",
            "@app.on_event('startup')",
            "async def _startup() -> None:",
            "    await db.create_all()",
            "",
            "",
            "@app.on_event('shutdown')",
            "async def _shutdown() -> None:",
            "    await db.close()",
        ]

    if cfg.auth:
        lines += [
            "",
            "",
            "# ── auth ──────────────────────────────────────────────────────────────────",
            "from .auth import RegisterEndpoint, LoginEndpoint, RefreshEndpoint, MeEndpoint",
            "",
            'kit.endpoint("POST", "/auth/register")(RegisterEndpoint)',
            'kit.endpoint("POST", "/auth/login")(LoginEndpoint)',
            'kit.endpoint("POST", "/auth/refresh")(RefreshEndpoint)',
            'kit.endpoint("GET",  "/auth/me")(MeEndpoint)',
        ]

    return "\n".join(lines) + "\n"


def _gen_pyproject(cfg: ScaffoldConfig) -> str:
    pkg_name = cfg.name.replace("_", "-")
    dep_lines = "\n".join(f'    "{d}",' for d in _deps(cfg))
    return f"""\
[build-system]
requires = ["setuptools>=68", "wheel"]
build-backend = "setuptools.build_meta"

[project]
name = "{pkg_name}"
version = "0.1.0"
requires-python = ">={cfg.python_version}"
dependencies = [
{dep_lines}
]

[tool.setuptools.packages.find]
where = ["."]
include = ["app*"]
"""


def _gen_env_example(cfg: ScaffoldConfig) -> str:
    lines = ["# Copy to .env and fill in real values before running locally."]
    if cfg.db:
        if cfg.postgres:
            lines.append("DATABASE_URL=postgresql+asyncpg://user:password@localhost:5432/app")
        else:
            lines.append("DATABASE_URL=sqlite+aiosqlite:///./app.db")
    if cfg.auth:
        lines.append("JWT_SECRET=change-me-in-production-32b")
    if cfg.stripe:
        lines.append("STRIPE_SECRET_KEY=sk_test_...")
        lines.append("STRIPE_WEBHOOK_SECRET=whsec_...")
    if cfg.storage:
        lines.append("S3_BUCKET=my-bucket")
        lines.append("S3_REGION=us-east-1")
        lines.append("AWS_ACCESS_KEY_ID=...")
        lines.append("AWS_SECRET_ACCESS_KEY=...")
    return "\n".join(lines) + "\n"


def _gen_dockerfile(cfg: ScaffoldConfig) -> str:
    libs = _local_libs(cfg)
    copy_lines = "\n".join(f"COPY packages/{lib}/ ./libs/{lib}/" for lib in libs)
    install_args = "    " + " \\\n    ".join(_pip_arg(lib) for lib in libs)
    return f"""\
# Build context: the repo root.
#
# Local build:
#   docker build -f apps/{cfg.name}/api/Dockerfile -t {cfg.name}-api .
#
# For Railway: copy this file to the repo root as Dockerfile,
# then set dockerfilePath: "Dockerfile" in railway.json.
#
# Only the local kits declared in pyproject.toml are installed here.
# Add a COPY+install line when pyproject.toml gains a new local dep.

FROM python:{cfg.python_version}-slim

WORKDIR /app

# Install local kit libraries used by this app.
{copy_lines}
RUN pip install --no-cache-dir \\
{install_args}

# Install the app — pip resolves remaining deps from PyPI.
COPY apps/{cfg.name}/api/ ./apps/{cfg.name}/api/
RUN pip install --no-cache-dir ./apps/{cfg.name}/api
RUN cp -r ./apps/{cfg.name}/api/app ./app

CMD exec uvicorn app.main:app --host 0.0.0.0 --port ${{PORT:-{cfg.port}}}
"""


def _gen_railway_json(cfg: ScaffoldConfig) -> str:
    # startCommand is intentionally absent — Railway passes it without shell
    # expansion, so $PORT arrives as a literal string. CMD handles it correctly.
    return json.dumps(
        {
            "$schema": "https://railway.app/railway.schema.json",
            "build": {"builder": "DOCKERFILE", "dockerfilePath": "Dockerfile"},
            "deploy": {
                "healthcheckPath": "/health",
                "restartPolicyType": "ON_FAILURE",
                "restartPolicyMaxRetries": 10,
            },
        },
        indent=2,
    ) + "\n"


def _gen_docker_compose(cfg: ScaffoldConfig) -> str:
    """Minimal docker-compose for local development."""
    from .generate import DeployConfig, generate_docker_compose
    return generate_docker_compose(
        DeployConfig(
            app=f"app.main:app",
            port=cfg.port,
            app_name=cfg.name,
            postgres=cfg.postgres,
            redis=cfg.redis,
        )
    )


def _gen_github_actions(cfg: ScaffoldConfig) -> str:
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


# ---------------------------------------------------------------------------
# Root-level project files (written alongside api/ and web/, not inside them)
# ---------------------------------------------------------------------------

def _gen_dev_env(cfg: ScaffoldConfig) -> str:
    """The .env that dev.js reads for port assignments."""
    return (
        "# Development ports — auto-assigned by deploykit.\n"
        "# Change if these conflict with another project on your machine.\n"
        f"API_PORT={cfg.port}\n"
        f"WEB_PORT={cfg.web_port}\n"
    )


def _gen_root_package_json(cfg: ScaffoldConfig) -> str:
    return '{\n  "private": true,\n  "scripts": {\n    "dev": "node dev.js"\n  }\n}\n'


def _gen_dev_js(_cfg: ScaffoldConfig) -> str:
    """
    Inline copy of apps/example/dev.js.
    Keep in sync with that file when making changes.
    """
    return r'''#!/usr/bin/env node
/**
 * dev.js — Start the API and web dev servers together.
 *
 * Reads API_PORT and WEB_PORT from .env, auto-assigns unique ports on first
 * run (saved to .env + ~/.agentboard/ports.json), and starts both servers.
 *
 * Usage: node dev.js   or   npm run dev
 */
"use strict";

const fs    = require("fs");
const path  = require("path");
const os    = require("os");
const { spawn } = require("child_process");

const root    = __dirname;
const envPath = path.join(root, ".env");

// ── Port registry (shared with deploykit/ports.py) ────────────────────────────
function registryPath() {
  return path.join(os.homedir(), ".agentboard", "ports.json");
}
function loadRegistry() {
  try {
    const p = registryPath();
    return fs.existsSync(p) ? JSON.parse(fs.readFileSync(p, "utf8")) : { assignments: {} };
  } catch { return { assignments: {} }; }
}
function saveRegistry(data) {
  try {
    const p = registryPath();
    fs.mkdirSync(path.dirname(p), { recursive: true });
    fs.writeFileSync(p, JSON.stringify(data, null, 2) + "\n");
  } catch (e) {
    process.stderr.write(`  Warning: could not save port registry: ${e.message}\n`);
  }
}
function autoAssignPorts() {
  const registry    = loadRegistry();
  const key         = path.resolve(root);
  const assignments = registry.assignments || {};

  if (assignments[key]) {
    const a = assignments[key];
    return { apiPort: String(a.api_port), webPort: String(a.web_port) };
  }

  const usedApi = new Set(Object.values(assignments).map((a) => a.api_port));
  const usedWeb = new Set(Object.values(assignments).map((a) => a.web_port));

  let apiPort = 8001; while (usedApi.has(apiPort)) apiPort++;
  let webPort = 3001; while (usedWeb.has(webPort)) webPort++;

  assignments[key]   = { api_port: apiPort, web_port: webPort };
  registry.assignments = assignments;
  saveRegistry(registry);
  return { apiPort: String(apiPort), webPort: String(webPort) };
}

// ── Parse .env ────────────────────────────────────────────────────────────────
function parseEnvFile(filePath) {
  const out = {};
  if (!fs.existsSync(filePath)) return out;
  fs.readFileSync(filePath, "utf8").split(/\r?\n/).forEach((line) => {
    const m = line.match(/^\s*([A-Za-z_][A-Za-z0-9_]*)\s*=\s*(.*?)\s*$/);
    if (m && !line.trimStart().startsWith("#")) {
      out[m[1]] = m[2].replace(/^["']|["']$/g, "");
    }
  });
  return out;
}

// ── Resolve ports ─────────────────────────────────────────────────────────────
let API_PORT, WEB_PORT;

if (fs.existsSync(envPath)) {
  const env = parseEnvFile(envPath);
  API_PORT  = env.API_PORT || "8000";
  WEB_PORT  = env.WEB_PORT || "3000";
} else {
  // First run — auto-assign unique ports and persist them
  const ports = autoAssignPorts();
  API_PORT = ports.apiPort;
  WEB_PORT = ports.webPort;
  fs.writeFileSync(
    envPath,
    `# Auto-assigned by dev.js — edit if needed\nAPI_PORT=${API_PORT}\nWEB_PORT=${WEB_PORT}\n`,
  );
  console.log(`\n  ✦  First run: assigned API_PORT=${API_PORT} WEB_PORT=${WEB_PORT} (saved to .env)`);
}

// ── Sync web/.env.local ───────────────────────────────────────────────────────
const webEnvLocal = path.join(root, "web", ".env.local");
const preserved   = fs.existsSync(webEnvLocal)
  ? fs.readFileSync(webEnvLocal, "utf8")
      .split(/\r?\n/)
      .filter((l) => l && !l.startsWith("NEXT_PUBLIC_API_URL="))
  : [];
preserved.unshift(`NEXT_PUBLIC_API_URL=http://localhost:${API_PORT}`);
fs.writeFileSync(webEnvLocal, preserved.join("\n") + "\n");

// ── Banner ────────────────────────────────────────────────────────────────────
console.log(`\n  ▶  API  →  http://localhost:${API_PORT}`);
console.log(`  ▶  Web  →  http://localhost:${WEB_PORT}`);
console.log("     Press Ctrl+C to stop both.\n");

// ── Locate uvicorn inside a virtual environment ───────────────────────────────
function findUvicorn(apiDir) {
  const isWin = process.platform === "win32";
  const scripts = isWin ? "Scripts" : "bin";
  const pyExe   = isWin ? "python.exe" : "python";
  const uvExe   = isWin ? "uvicorn.exe" : "uvicorn";
  const bases = [
    path.join(apiDir, ".venv"), path.join(apiDir, "venv"),
    path.join(root,   ".venv"), path.join(root,   "venv"),
  ];
  for (const base of bases) {
    const uv = path.join(base, scripts, uvExe);
    if (fs.existsSync(uv)) return { cmd: uv, extraArgs: [] };
  }
  for (const base of bases) {
    const py = path.join(base, scripts, pyExe);
    if (fs.existsSync(py)) return { cmd: py, extraArgs: ["-m", "uvicorn"] };
  }
  return { cmd: "uvicorn", extraArgs: [] };
}

// ── Launch processes ──────────────────────────────────────────────────────────
const isWin = process.platform === "win32";
const apiDir = path.join(root, "api");
const uv = findUvicorn(apiDir);

if (uv.extraArgs.length === 0 && uv.cmd === "uvicorn") {
  console.warn("  ⚠  No venv found — using system uvicorn (activate your venv if this fails).\n");
}

const api = spawn(
  uv.cmd,
  [...uv.extraArgs, "app.main:app", "--reload", "--port", API_PORT],
  { cwd: apiDir, stdio: "inherit", shell: isWin },
);
const web = spawn(
  "npm",
  ["run", "dev", "--", "--port", WEB_PORT],
  { cwd: path.join(root, "web"), stdio: "inherit", shell: isWin },
);

// ── Clean shutdown ────────────────────────────────────────────────────────────
let stopping = false;
function stop(reason) {
  if (stopping) return;
  stopping = true;
  if (reason) console.log(`\n  ${reason}`);
  console.log("  Stopping servers…");
  if (isWin) {
    if (api.pid) spawn("taskkill", ["/pid", String(api.pid), "/T", "/F"], { shell: true });
    if (web.pid) spawn("taskkill", ["/pid", String(web.pid), "/T", "/F"], { shell: true });
  } else {
    try { api.kill("SIGTERM"); } catch {}
    try { web.kill("SIGTERM"); } catch {}
  }
  setTimeout(() => process.exit(0), 800);
}

process.on("SIGINT",  () => stop());
process.on("SIGTERM", () => stop());
api.on("close", (code) => { if (!stopping && code !== 0 && code !== null) stop(`✗  API exited (${code})`); });
web.on("close", (code) => { if (!stopping && code !== 0 && code !== null) stop(`✗  Web exited (${code})`); });
'''


# ---------------------------------------------------------------------------
# File manifest
# ---------------------------------------------------------------------------

# (filename, generator, condition)
_MANIFEST: list[tuple[str, object, object]] = [
    ("app/__init__.py",                   _gen_init,           None),
    ("app/config.py",                     _gen_config,         None),
    ("app/models.py",                     _gen_models,         lambda c: c.db),
    ("app/auth.py",                       _gen_auth,           lambda c: c.auth),
    ("app/main.py",                       _gen_main,           None),
    ("pyproject.toml",                    _gen_pyproject,      None),
    (".env.example",                      _gen_env_example,    None),
    ("Dockerfile",                        _gen_dockerfile,     None),
    ("railway.json",                      _gen_railway_json,   None),
    ("docker-compose.yml",                _gen_docker_compose, None),
    (".github/workflows/deploy.yml",      _gen_github_actions, None),
]


# Root files live alongside api/ and web/, not inside the api/ output_dir.
_ROOT_MANIFEST: list[tuple[str, object]] = [
    (".env",         _gen_dev_env),
    ("dev.js",       _gen_dev_js),
    ("package.json", _gen_root_package_json),
]


# ---------------------------------------------------------------------------
# Public API
# ---------------------------------------------------------------------------

def scaffold_project(
    cfg: ScaffoldConfig,
    output_dir: Path = Path("."),
    project_root: Path | None = None,
    force: bool = False,
) -> list[str]:
    """
    Write a new project skeleton to output_dir (the api/ directory).

    If project_root is supplied, also writes .env / dev.js / package.json
    there so `node dev.js` works from the project root immediately.

    Returns the list of all file paths written.
    Raises FileExistsError if any file already exists and force=False.
    """
    api_files = [
        (fname, gen)
        for fname, gen, cond in _MANIFEST
        if cond is None or cond(cfg)
    ]
    root_files = list(_ROOT_MANIFEST) if project_root else []

    if not force:
        for fname, _ in api_files:
            dest = output_dir / fname
            if dest.exists():
                raise FileExistsError(f"{dest} already exists — use --force to overwrite")
        for fname, _ in root_files:
            dest = project_root / fname  # type: ignore[operator]
            if dest.exists():
                raise FileExistsError(f"{dest} already exists — use --force to overwrite")

    written: list[str] = []

    for fname, gen in api_files:
        dest = output_dir / fname
        dest.parent.mkdir(parents=True, exist_ok=True)
        dest.write_text(gen(cfg), encoding="utf-8")
        written.append(str(dest))

    for fname, gen in root_files:
        dest = project_root / fname  # type: ignore[operator]
        dest.parent.mkdir(parents=True, exist_ok=True)
        dest.write_text(gen(cfg), encoding="utf-8")
        written.append(str(dest))

    return written
