from __future__ import annotations

import argparse
import sys
from pathlib import Path

from .generate import DeployConfig, write_artifacts
from .ports import get_or_assign, release, list_all
from .scaffold import ScaffoldConfig, scaffold_project


def main() -> None:
    parser = argparse.ArgumentParser(
        prog="deploykit",
        description="Scaffold and deploy Python backends built with the kit libraries.",
    )
    subparsers = parser.add_subparsers(dest="command", required=True)

    # ── init ──────────────────────────────────────────────────────────────────
    init = subparsers.add_parser(
        "init",
        help="Generate Railway deployment files for an existing app.",
    )
    init.add_argument("--app", default="main:app", metavar="MODULE:VAR",
                      help="App entry point (default: main:app)")
    init.add_argument("--python", default="3.12", metavar="VERSION",
                      dest="python_version", help="Python version (default: 3.12)")
    init.add_argument("--health", default="/health", metavar="PATH",
                      dest="health_check", help="Health check path (default: /health)")
    init.add_argument("--port", default=8000, type=int,
                      help="App port (default: 8000)")
    init.add_argument("--name", default="app", metavar="NAME", dest="app_name",
                      help="Service name used in docker-compose (default: app)")
    init.add_argument("--postgres", action="store_true", help="Add PostgreSQL service")
    init.add_argument("--redis", action="store_true", help="Add Redis service")
    init.add_argument("--output", default=".", metavar="DIR",
                      help="Output directory (default: current directory)")
    init.add_argument("--force", action="store_true", help="Overwrite existing files")

    # ── new ───────────────────────────────────────────────────────────────────
    new = subparsers.add_parser(
        "new",
        help="Scaffold a new app skeleton inside the monorepo.",
    )
    new.add_argument("name", help="Project name (used as directory name and package name)")
    new.add_argument("--no-auth", dest="auth", action="store_false", default=True,
                     help="Omit auth endpoints")
    new.add_argument("--no-db", dest="db", action="store_false", default=True,
                     help="Omit database setup")
    new.add_argument("--postgres", action="store_true",
                     help="Use PostgreSQL (default: SQLite for local dev)")
    new.add_argument("--redis", action="store_true", help="Add Redis service")
    new.add_argument("--stripe", action="store_true", help="Add Stripe billing")
    new.add_argument("--storage", action="store_true", help="Add S3/R2 file storage")
    new.add_argument("--python", default="3.12", metavar="VERSION",
                     dest="python_version", help="Python version (default: 3.12)")
    new.add_argument("--port", default=None, type=int,
                     help="API port (default: auto-assigned from registry)")
    new.add_argument("--web-port", default=None, type=int, dest="web_port",
                     help="Web dev-server port (default: auto-assigned from registry)")
    new.add_argument("--output", default=".", metavar="DIR",
                     help="Parent directory to create the project in (default: .)")
    new.add_argument("--force", action="store_true", help="Overwrite existing files")

    # ── ports ─────────────────────────────────────────────────────────────────
    ports_cmd = subparsers.add_parser(
        "ports",
        help="List or manage dev-port assignments.",
    )
    ports_sub = ports_cmd.add_subparsers(dest="ports_action", required=True)

    ports_sub.add_parser("list", help="Show all registered port assignments.")

    ports_release = ports_sub.add_parser("release", help="Free a project's port assignment.")
    ports_release.add_argument("project", metavar="PATH",
                               help="Absolute path to the project root")

    args = parser.parse_args()

    # ── handle init ───────────────────────────────────────────────────────────
    if args.command == "init":
        cfg = DeployConfig(
            app=args.app,
            python_version=args.python_version,
            health_check=args.health_check,
            port=args.port,
            app_name=args.app_name,
            postgres=args.postgres,
            redis=args.redis,
        )
        output_dir = Path(args.output)

        try:
            written = write_artifacts(cfg, output_dir=output_dir, force=args.force)
        except FileExistsError as e:
            print(f"error: {e}", file=sys.stderr)
            sys.exit(1)

        for path in written:
            print(f"  created  {path}")
        print(f"\nDone. {len(written)} files written.")
        print("\nNext steps:")
        print("  1. Push your project to GitHub")
        print("  2. Create a new project at railway.app and link your repo")
        print("  3. Add RAILWAY_TOKEN to your GitHub repo secrets")
        print("  4. Set your environment variables in the Railway dashboard")
        if cfg.postgres:
            print("  5. Add a PostgreSQL plugin in Railway and copy DATABASE_URL")
        if cfg.redis:
            step = 6 if cfg.postgres else 5
            print(f"  {step}. Add a Redis plugin in Railway and copy REDIS_URL")

    # ── handle new ────────────────────────────────────────────────────────────
    elif args.command == "new":
        project_root = Path(args.output) / "apps" / args.name
        output_dir   = project_root / "api"

        # Auto-assign ports unless the caller provided explicit overrides
        if args.port is None or args.web_port is None:
            pair = get_or_assign(project_root)
            api_port = args.port     if args.port     is not None else pair.api_port
            web_port = args.web_port if args.web_port is not None else pair.web_port
        else:
            api_port = args.port
            web_port = args.web_port

        cfg = ScaffoldConfig(
            name=args.name,
            auth=args.auth,
            db=args.db,
            postgres=args.postgres,
            redis=args.redis,
            stripe=args.stripe,
            storage=args.storage,
            python_version=args.python_version,
            port=api_port,
            web_port=web_port,
        )

        try:
            written = scaffold_project(
                cfg,
                output_dir=output_dir,
                project_root=project_root,
                force=args.force,
            )
        except FileExistsError as e:
            print(f"error: {e}", file=sys.stderr)
            sys.exit(1)

        for path in written:
            print(f"  created  {path}")
        print(f"\nDone. {len(written)} files written.")
        print(f"\n  API port : {api_port}")
        print(f"  Web port : {web_port}")
        _print_new_next_steps(cfg, args.name)

    # ── handle ports ──────────────────────────────────────────────────────────
    elif args.command == "ports":
        if args.ports_action == "list":
            assignments = list_all()
            if not assignments:
                print("No port assignments registered.")
            else:
                print(f"{'Project':<50}  {'API':>5}  {'Web':>5}")
                print("-" * 64)
                for project_path, pair in assignments.items():
                    name = project_path if len(project_path) <= 50 else "…" + project_path[-49:]
                    print(f"{name:<50}  {pair.api_port:>5}  {pair.web_port:>5}")

        elif args.ports_action == "release":
            freed = release(Path(args.project))
            if freed:
                print(f"Released ports for {args.project}")
            else:
                print(f"No assignment found for {args.project}", file=sys.stderr)
                sys.exit(1)


def _print_new_next_steps(cfg: ScaffoldConfig, name: str) -> None:
    print("\nNext steps:")
    print(f"  1. Copy the generated Dockerfile to the repo root so Railway can find it:")
    print(f"       cp apps/{name}/api/Dockerfile ./Dockerfile")
    print(f"  2. Copy and fill in the env file:")
    print(f"       cp apps/{name}/api/.env.example apps/{name}/api/.env")
    if cfg.auth:
        print(f"  3. Wire up real database calls in apps/{name}/api/app/auth.py (marked TODO)")
    print(f"\nLocal dev (from repo root):")
    print(f"       cd apps/{name}/api && pip install -e '.[dev]'")
    print(f"       uvicorn app.main:app --reload")
    print(f"\nDeploy:")
    print(f"       git add apps/{name}/ Dockerfile && git push")
    print(f"       # Railway auto-deploys on push to main")


if __name__ == "__main__":
    main()
