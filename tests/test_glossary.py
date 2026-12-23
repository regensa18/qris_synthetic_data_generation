"""GET /api/v1/glossary: help text for every request param, kept in sync with the schemas."""
import typing

import pytest
from fastapi.testclient import TestClient
from pydantic import BaseModel

from api import glossary
from api.app import app
from api.schemas import AdvancedParams, GeneralParams

client = TestClient(app)


def _sub_model(annotation):
    for t in (annotation, *typing.get_args(annotation)):
        if isinstance(t, type) and issubclass(t, BaseModel):
            return t
    return None


def request_paths(model: type[BaseModel], prefix: str) -> set[str]:
    """Every field path in a request body, including the sub-model fields themselves."""
    paths = set()
    for name, field in model.model_fields.items():
        path = f"{prefix}.{name}"
        paths.add(path)
        sub = _sub_model(field.annotation)
        if sub is not None:
            paths |= request_paths(sub, path)
    return paths


ALL_PATHS = request_paths(GeneralParams, "general") | request_paths(AdvancedParams, "advanced")
# Sub-models get their own section; their own entry just points there.
SECTION_PATHS = {"advanced.merchant", "advanced.volume", "advanced.pattern", "advanced.event"}


def test_every_request_field_is_explained_and_nothing_extra():
    assert set(glossary.FIELDS) | SECTION_PATHS == ALL_PATHS


@pytest.mark.parametrize("lang", ["id", "en"])
def test_glossary_lists_every_leaf_field_once(lang):
    r = client.get(f"/api/v1/glossary?lang={lang}")
    assert r.status_code == 200
    body = r.json()
    assert body["lang"] == lang
    listed = [f["path"] for s in body["sections"] for f in s["fields"]]
    assert len(listed) == len(set(listed))
    assert set(listed) == ALL_PATHS - SECTION_PATHS
    for s in body["sections"]:
        assert s["title"] and s["description"]
        for f in s["fields"]:
            assert f["label"] and f["description"]


def test_default_language_is_indonesian():
    body = client.get("/api/v1/glossary").json()
    assert body["lang"] == "id"
    assert body["sections"][0]["title"] == "Pengaturan umum"


def test_both_languages_have_every_text():
    texts = [*[s[k] for s in glossary.SECTIONS for k in ("title", "description")],
             *[v for f in glossary.FIELDS.values() for k, v in f.items()
               if k in ("label", "description", "unit", "default_note")],
             *[v[k] for kind in glossary.VALUES.values() for v in kind.values()
               for k in ("label", "description")]]
    for t in texts:
        assert set(t) == {"id", "en"} and all(t.values()), t


def test_enum_values_match_the_schema():
    by_path = {f["path"]: f for s in client.get("/api/v1/glossary").json()["sections"] for f in s["fields"]}
    for path, field in [("general.archetype", "archetype"), ("general.business_type", "business_type"),
                        ("general.scale", "scale"), ("general.location_type", "location_type")]:
        allowed = set(typing.get_args(GeneralParams.model_fields[field].annotation))
        assert {v["key"] for v in by_path[path]["values"]} == allowed
    assert {v["key"] for v in by_path["general.shock.recovery"]["values"]} == {"full", "partial", "none"}


def test_numbers_come_from_the_schema_and_generator():
    by_path = {f["path"]: f for s in client.get("/api/v1/glossary").json()["sections"] for f in s["fields"]}
    days = by_path["general.days"]
    assert (days["default"], days["min"], days["max"]) == (365, 30, 730)
    assert by_path["general.start_date"]["default"] == "2025-01-01"
    assert by_path["general.archetype"]["required"] is True
    rev = by_path["advanced.volume.base_daily_revenue"]
    assert rev["min"] == 0 and rev["min_exclusive"] is True and rev["max"] == 100_000_000
    assert rev["default"] is None and rev["default_note"]
    assert by_path["advanced.event.n_events"]["default"] == 4
    assert by_path["advanced.volume.amount_spread_sigma"]["default"] == 0.6


def test_unknown_language_is_422():
    assert client.get("/api/v1/glossary?lang=fr").status_code == 422
