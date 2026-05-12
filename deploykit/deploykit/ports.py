"""
ports.py — dev-port registry.

Stores per-project API + web port assignments in ~/.agentboard/ports.json
so multiple projects can run side-by-side without conflicts.

Both this module (Python/deploykit) and apps/example/dev.js (Node) read and
write the same file, so the registry is shared regardless of which tool
created the assignment.

Registry format:
  {
    "assignments": {
      "/abs/path/to/project": {"api_port": 8001, "web_port": 3001},
      ...
    }
  }
"""

from __future__ import annotations

import json
import socket
from pathlib import Path
from typing import NamedTuple

REGISTRY_PATH = Path.home() / ".agentboard" / "ports.json"

# Start allocating from 8001/3001 so the template defaults (8000/3000) remain
# available for a project that sets its own ports manually.
_API_BASE = 8001
_WEB_BASE = 3001


class PortPair(NamedTuple):
    api_port: int
    web_port: int


# ---------------------------------------------------------------------------
# Registry I/O
# ---------------------------------------------------------------------------

def _load() -> dict:
    if REGISTRY_PATH.exists():
        try:
            return json.loads(REGISTRY_PATH.read_text(encoding="utf-8"))
        except Exception:
            pass
    return {"assignments": {}}


def _save(data: dict) -> None:
    REGISTRY_PATH.parent.mkdir(parents=True, exist_ok=True)
    REGISTRY_PATH.write_text(json.dumps(data, indent=2) + "\n", encoding="utf-8")


# ---------------------------------------------------------------------------
# Port availability
# ---------------------------------------------------------------------------

def is_free(port: int) -> bool:
    """Return True if nothing is currently listening on localhost:{port}."""
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
        s.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
        try:
            s.bind(("127.0.0.1", port))
            return True
        except OSError:
            return False


def _next_free(start: int, exclude: set[int]) -> int:
    """Find the lowest port >= start that is not in `exclude` and is free."""
    port = start
    while port in exclude or not is_free(port):
        port += 1
    return port


# ---------------------------------------------------------------------------
# Public API
# ---------------------------------------------------------------------------

def get_or_assign(project_path: Path) -> PortPair:
    """
    Return registered ports for project_path, or allocate a fresh unique pair.
    The assignment is persisted so subsequent calls return the same values.
    """
    key = str(project_path.resolve())
    data = _load()
    assignments: dict = data.setdefault("assignments", {})

    if key in assignments:
        a = assignments[key]
        return PortPair(api_port=a["api_port"], web_port=a["web_port"])

    used_api = {v["api_port"] for v in assignments.values()}
    used_web = {v["web_port"] for v in assignments.values()}

    api_port = _next_free(_API_BASE, used_api)
    web_port = _next_free(_WEB_BASE, used_web)

    assignments[key] = {"api_port": api_port, "web_port": web_port}
    _save(data)
    return PortPair(api_port=api_port, web_port=web_port)


def release(project_path: Path) -> bool:
    """Remove a project's port assignment so the ports can be reused."""
    key = str(project_path.resolve())
    data = _load()
    if key in data.get("assignments", {}):
        del data["assignments"][key]
        _save(data)
        return True
    return False


def list_all() -> dict[str, PortPair]:
    """Return every current assignment keyed by absolute project path."""
    return {
        path: PortPair(api_port=v["api_port"], web_port=v["web_port"])
        for path, v in _load().get("assignments", {}).items()
    }
