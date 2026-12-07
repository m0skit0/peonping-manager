"""Command-line entry point."""

import argparse
import sys
from pathlib import Path

from .local import discover


def main() -> int:
    parser = argparse.ArgumentParser(description="Browse Peon Ping packs")
    parser.add_argument("--peon-dir", type=Path, help="Peon Ping data directory")
    args = parser.parse_args()
    try:
        data, config, executable = discover(args.peon_dir)
    except ValueError as exc:
        print(f"peonping-manager: {exc}", file=sys.stderr)
        return 1
    from .app import PeonPingApp
    PeonPingApp(data, config, executable).run()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
