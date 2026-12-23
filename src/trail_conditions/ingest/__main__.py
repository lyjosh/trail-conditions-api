"""Run catalog imports from reviewed local datasets."""

from argparse import ArgumentParser
from dataclasses import asdict
import json
from pathlib import Path
import sys

from sqlalchemy.exc import SQLAlchemyError

from trail_conditions.database import DatabaseConfigurationError, get_session_factory
from trail_conditions.ingest.importer import import_dataset
from trail_conditions.ingest.schemas import ImportDataset


def main(argv: list[str] | None = None) -> int:
    parser = ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="command", required=True)
    load = commands.add_parser("import", help="Import a reviewed catalog JSON file")
    load.add_argument("path", type=Path)
    load.add_argument("--dry-run", action="store_true", help="Validate database changes and roll them back")
    args = parser.parse_args(argv)
    try:
        dataset = ImportDataset.model_validate_json(args.path.read_bytes())
        with get_session_factory()() as session:
            result = import_dataset(session, dataset)
            if args.dry_run:
                session.rollback()
            else:
                session.commit()
        print(json.dumps({"dry_run": args.dry_run, **asdict(result)}))
        return 0
    except (OSError, ValueError, DatabaseConfigurationError) as error:
        print(f"Import failed: {error}", file=sys.stderr)
    except SQLAlchemyError:
        print("Import failed: database unavailable or a catalog constraint was violated", file=sys.stderr)
    return 1


if __name__ == "__main__":
    raise SystemExit(main())
