from __future__ import annotations

import argparse
import importlib
import sys


def main() -> None:
    parser = argparse.ArgumentParser(
        prog="taskkit",
        description="taskkit — async task queue helpers",
    )
    subparsers = parser.add_subparsers(dest="command", required=True)

    worker = subparsers.add_parser(
        "worker",
        help="Start an ARQ worker. Thin wrapper around 'arq' CLI.",
    )
    worker.add_argument(
        "worker_settings",
        metavar="MODULE:ATTR",
        help=(
            "Import path to your WorkerSettings class. "
            "Example: myapp.tasks.WorkerSettings"
        ),
    )
    worker.add_argument(
        "--burst",
        action="store_true",
        help="Run in burst mode — process all queued jobs then exit.",
    )

    args = parser.parse_args()

    if args.command == "worker":
        _run_worker(args.worker_settings, burst=args.burst)


def _run_worker(worker_path: str, burst: bool = False) -> None:
    """Delegate to arq's worker runner."""
    try:
        import arq.cli
    except ImportError:
        print("error: arq is not installed. Run: pip install arq", file=sys.stderr)
        sys.exit(1)

    # arq CLI expects the path as a positional arg; re-invoke through arq
    arq_args = [worker_path]
    if burst:
        arq_args.append("--burst")

    sys.argv = ["arq"] + arq_args
    arq.cli.cli()


if __name__ == "__main__":
    main()
