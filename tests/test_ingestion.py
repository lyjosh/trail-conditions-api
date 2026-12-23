from collections.abc import Iterator
from os import getenv
from pathlib import Path
from uuid import uuid4

import pytest
from pydantic import ValidationError
from sqlalchemy import create_engine, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.engine import Engine
from sqlalchemy.orm import Session, sessionmaker

from trail_conditions.catalog.models import ElevationProfile, Peak, TrailRoute
from trail_conditions.ingest import __main__ as cli
from trail_conditions.ingest.importer import import_dataset
from trail_conditions.ingest.schemas import ImportDataset, ProfileInput, RouteInput
from trail_conditions.models import Trail
from trail_conditions.schemas import TrailRead
from trail_conditions.seed import load_trails


@pytest.fixture
def source() -> dict[str, str]:
    return {
        "source": "test-fixture",
        "source_id": uuid4().hex,
        "source_url": "https://example.com/fixture",
        "license": "synthetic test fixture",
        "retrieved_at": "2026-01-01T00:00:00Z",
    }


@pytest.fixture
def postgis() -> Iterator[Engine]:
    url = getenv("TRAIL_TEST_POSTGIS_URL")
    if not url:
        pytest.skip("Set TRAIL_TEST_POSTGIS_URL to a migrated PostgreSQL/PostGIS database")
    engine = create_engine(url, hide_parameters=True)
    try:
        yield engine
    finally:
        engine.dispose()


def test_import_rejects_bad_coordinates_and_duplicate_source(source: dict[str, str]) -> None:
    peak = {"slug": "test-peak", "name": "Test Peak", "coordinates": [200, 46], "provenance": source}
    with pytest.raises(ValidationError, match="less than or equal to 180"):
        ImportDataset.model_validate({"peaks": [peak]})

    peak["coordinates"] = [-122, 46]
    with pytest.raises(ValidationError, match="Duplicate peak source IDs"):
        ImportDataset.model_validate({"peaks": [peak, {**peak, "slug": "another-peak"}]})


def test_cli_dry_run_and_reimport(
    tmp_path: Path, source: dict[str, str], postgis: Engine,
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str],
) -> None:

    slug = f"test-{source['source_id']}"
    trail = load_trails()[0].model_dump(mode="json") | {"slug": slug}
    dataset = ImportDataset.model_validate({
        "trails": [trail],
        "routes": [{
            "trail_slug": slug, "coordinates": [[-123.5178, 47.9766], [-123.5150, 47.9770]],
            "route_type": "point_to_point", "provenance": source,
        }],
        "peaks": [{
            "slug": slug, "name": "Test Peak", "coordinates": [-122, 46], "provenance": source,
        }],
    })
    fixture = tmp_path / "input.json"
    fixture.write_text(dataset.model_dump_json(), encoding="utf-8")
    monkeypatch.setattr(cli, "get_session_factory", lambda: sessionmaker(bind=postgis))
    try:
        assert cli.main(["import", str(fixture), "--dry-run"]) == 0
        with Session(postgis) as db:
            assert db.get(Peak, slug) is None
            assert db.get(Trail, slug) is None

        assert cli.main(["import", str(fixture)]) == 0
        assert cli.main(["import", str(fixture)]) == 0
        output = capsys.readouterr().out.splitlines()
        assert '"routes_changed": 1' in output[-2]
        assert '"routes_changed": 0' in output[-1]
        assert '"peaks_changed": 0' in output[-1]
        with Session(postgis) as db:
            assert db.scalar(select(TrailRoute.distance_m).where(TrailRoute.trail_slug == slug)) > 0
            assert db.get(Peak, slug).source_id == source["source_id"]
    finally:
        with Session(postgis) as db, db.begin():
            for model in (Trail, Peak):
                row = db.get(model, slug)
                if row is not None:
                    db.delete(row)


def test_profile_reset_and_source_ownership_are_atomic(postgis: Engine, source: dict[str, str]) -> None:
    slug = f"test-{source['source_id']}"
    trail = TrailRead.model_validate(load_trails()[0].model_dump() | {"slug": slug})
    route = RouteInput.model_validate({
        "trail_slug": slug, "coordinates": [[-123.5178, 47.9766], [-123.515, 47.977]],
        "route_type": "point_to_point", "provenance": source,
    })
    with Session(postgis) as db:
        import_dataset(db, ImportDataset(trails=[trail], routes=[route]))
        length = db.get_one(TrailRoute, slug).distance_m
        profile = ProfileInput.model_validate({
            "trail_slug": slug, "spacing_m": 30, "method": "fixture",
            "samples": [{"distance_m": 0, "elevation_m": 500}, {"distance_m": length, "elevation_m": 550}],
            "provenance": source,
        })
        bundle = ImportDataset(routes=[route], profiles=[profile])
        assert import_dataset(db, bundle).profiles_changed == 1
        assert import_dataset(db, bundle).profiles_changed == 0
        assert db.get_one(ElevationProfile, slug).gain_m == 50

        alternate = RouteInput.model_validate(route.model_dump() | {
            "coordinates": [[-123.5178, 47.9766], [-123.514, 47.978]],
        })
        import_dataset(db, ImportDataset(routes=[alternate]))
        assert db.get(ElevationProfile, slug) is None
        assert db.get_one(TrailRoute, slug).distance_m > length

        other_slug = f"{slug}-extra"
        other = TrailRead.model_validate(trail.model_dump() | {"slug": other_slug})
        duplicate = RouteInput.model_validate(alternate.model_dump() | {"trail_slug": other_slug})
        with pytest.raises(IntegrityError):
            with db.begin_nested():
                import_dataset(db, ImportDataset(trails=[other], routes=[duplicate]))
        assert db.get(Trail, other_slug) is None
        assert db.get_one(TrailRoute, slug).source_id == source["source_id"]
