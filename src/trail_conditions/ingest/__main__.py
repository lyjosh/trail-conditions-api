"""Run catalog imports from reviewed local datasets."""

from argparse import ArgumentParser
from dataclasses import asdict
from datetime import datetime
import json
from pathlib import Path
import sys

from pydantic import TypeAdapter
from sqlalchemy.exc import SQLAlchemyError

from trail_conditions.catalog.schemas import Position, Source
from trail_conditions.database import DatabaseConfigurationError, get_session_factory
from trail_conditions.ingest.assembly import assemble_route, candidate_segments
from trail_conditions.ingest.candidates import write_candidates
from trail_conditions.ingest.dem import build_profile
from trail_conditions.ingest.gis import read_gpx, read_vector
from trail_conditions.ingest.importer import import_dataset
from trail_conditions.ingest.osm import read_osm
from trail_conditions.ingest.schemas import ImportDataset, RouteInput


def add_source_arguments(parser: ArgumentParser) -> None:
    for option in ("source", "source-id", "source-url", "license", "retrieved-at"):
        parser.add_argument(f"--{option}", required=True)


def source_arguments(args: object) -> Source:
    values = vars(args)
    return Source.model_validate({key: values[key] for key in Source.model_fields})


def main(argv: list[str] | None = None) -> int:
    parser = ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="command", required=True)
    load = commands.add_parser("import", help="Import a reviewed catalog JSON file")
    load.add_argument("path", type=Path)
    load.add_argument("--dry-run", action="store_true", help="Validate database changes and roll them back")
    for kind in ("vector", "gpx"):
        adapter = commands.add_parser(kind, help=f"Extract {kind} candidates for review")
        adapter.add_argument("path", type=Path)
        adapter.add_argument("output", type=Path)
        add_source_arguments(adapter)
        if kind == "vector":
            adapter.add_argument("--adapter", choices=["generic", "usgs", "usfs"], default="generic")
            adapter.add_argument("--crs")
            adapter.add_argument("--layer")
            adapter.add_argument("--id-field")
            adapter.add_argument("--name-field")
    osm = commands.add_parser("osm", help="Extract a local OSM PBF into separate ODbL candidates")
    osm.add_argument("path", type=Path)
    osm.add_argument("output", type=Path)
    osm.add_argument("--retrieved-at", type=datetime.fromisoformat, required=True)
    assemble = commands.add_parser("assemble", help="Assemble selected candidate lines for one reviewed route")
    assemble.add_argument("path", type=Path)
    assemble.add_argument("output", type=Path)
    assemble.add_argument("--trail-slug", required=True)
    assemble.add_argument("--start", nargs=2, metavar=("LONGITUDE", "LATITUDE"), type=float, required=True)
    assemble.add_argument("--route-type", choices=["loop", "out_and_back", "point_to_point"], required=True)
    assemble.add_argument("--difficulty", choices=["easy", "moderate", "hard"])
    assemble.add_argument("--member", action="append", required=True)
    assemble.add_argument("--join-tolerance-m", type=float, default=3)
    add_source_arguments(assemble)
    profile = commands.add_parser("profile", help="Sample one reviewed route against a local DEM")
    profile.add_argument("path", type=Path)
    profile.add_argument("output", type=Path)
    profile.add_argument("--trail-slug", required=True)
    profile.add_argument("--dem", type=Path, required=True)
    profile.add_argument("--spacing-m", type=float, default=30)
    add_source_arguments(profile)
    args = parser.parse_args(argv)
    try:
        if args.command == "profile":
            if args.path.resolve() == args.output.resolve():
                raise ValueError("Input and profile output must be different files")
            dataset = ImportDataset.model_validate_json(args.path.read_bytes())
            route = next((row for row in dataset.routes if row.trail_slug == args.trail_slug), None)
            if route is None:
                raise ValueError("Selected trail has no reviewed route in the input")
            derived = build_profile(route, args.dem, args.spacing_m, source_arguments(args))
            dataset.profiles = [row for row in dataset.profiles if row.trail_slug != route.trail_slug] + [derived]
            args.output.write_text(dataset.model_dump_json(indent=2) + "\n", encoding="utf-8")
            print(json.dumps({"samples": len(derived.samples), **derived.statistics()}))
            return 0
        if args.command == "assemble":
            if args.path.resolve() == args.output.resolve():
                raise ValueError("Input and assembled output must be different files")
            source = source_arguments(args)
            segments = candidate_segments(args.path, args.member, source.source, source.license)
            start = TypeAdapter(Position).validate_python(args.start)
            result = assemble_route(segments, start, args.route_type, args.join_tolerance_m)
            route = RouteInput(
                trail_slug=args.trail_slug, coordinates=result.coordinates, route_type=args.route_type,
                difficulty=args.difficulty, provenance=source,
            )
            args.output.write_text(ImportDataset(routes=[route]).model_dump_json(indent=2) + "\n", encoding="utf-8")
            print(json.dumps({"distance_m": round(result.distance_m, 1),
                              "largest_join_m": round(result.largest_join_m, 2)}))
            return 0
        if args.command in {"vector", "gpx", "osm"}:
            if args.path.resolve() == args.output.resolve():
                raise ValueError("Input and candidate output must be different files")
            if args.command == "osm":
                if args.retrieved_at.utcoffset() is None:
                    raise ValueError("--retrieved-at must include a timezone")
                features = read_osm(args.path, args.retrieved_at)
                print(json.dumps({"features": write_candidates(args.output, features)}))
                return 0
            source = source_arguments(args)
            if args.command == "vector":
                features = read_vector(
                    args.path, source, adapter=args.adapter, crs=args.crs, layer=args.layer,
                    id_field=args.id_field, name_field=args.name_field,
                )
            else:
                features = read_gpx(args.path, source)
            print(json.dumps({"features": write_candidates(args.output, features)}))
            return 0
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
    except ImportError:
        print("Install the project with the geo extra to use geospatial adapters", file=sys.stderr)
    except SQLAlchemyError:
        print("Import failed: database unavailable or a catalog constraint was violated", file=sys.stderr)
    return 1


if __name__ == "__main__":
    raise SystemExit(main())
