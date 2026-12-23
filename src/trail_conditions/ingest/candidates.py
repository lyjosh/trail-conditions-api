"""Export reviewed-source candidates without publishing them to the API."""

from collections.abc import Iterable
import json
from pathlib import Path
from tempfile import NamedTemporaryFile
from typing import Any

from trail_conditions.catalog.schemas import Source


def feature(
    geometry: dict[str, Any] | None, kind: str, name: str | None, source: Source, **attributes: Any,
) -> dict[str, Any]:
    return {
        "type": "Feature",
        "geometry": geometry,
        "properties": {
            "kind": kind, "name": name, "provenance": source.model_dump(mode="json"), **attributes,
        },
    }


def write_candidates(path: Path, features: Iterable[dict[str, Any]]) -> int:
    """Stream a FeatureCollection and preserve the former output if extraction fails."""
    temporary: Path | None = None
    try:
        with NamedTemporaryFile(
            mode="w", encoding="utf-8", dir=path.parent, delete=False,
        ) as output:
            temporary = Path(output.name)
            output.write('{"type":"FeatureCollection","features":[\n')
            count = 0
            for item in features:
                if count:
                    output.write(",\n")
                json.dump(item, output, allow_nan=False, ensure_ascii=False)
                count += 1
            output.write("\n]}\n")
        temporary.replace(path)
        return count
    finally:
        if temporary is not None:
            temporary.unlink(missing_ok=True)
