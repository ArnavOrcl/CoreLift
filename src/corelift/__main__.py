"""Command-line entry point for the current database workflow."""

import argparse
import json
import sys
from dataclasses import asdict

from .migration import MigrationError, migrate
from .profile import load_profile


def main() -> int:
    parser = argparse.ArgumentParser(description="Migrate a bank transaction batch into SQLite.")
    parser.add_argument("--profile", required=True, help="JSON profile for the source layout")
    parser.add_argument("--source", required=True, help="Source SQLite file")
    parser.add_argument("--target", required=True, help="Target SQLite file")
    args = parser.parse_args()
    try:
        report = migrate(args.source, args.target, load_profile(args.profile))
    except (MigrationError, OSError, ValueError, TypeError) as exc:
        print(f"Migration failed: {exc}", file=sys.stderr)
        return 1
    print(json.dumps(asdict(report), indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
