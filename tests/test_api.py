import io

import pandas as pd
import pytest
from fastapi.testclient import TestClient

from api import settings
from api.app import app


@pytest.fixture(autouse=True)
def _tmp_dataset_dir(tmp_path, monkeypatch):
    monkeypatch.setattr(settings, "DATASET_DIR", tmp_path)


client = TestClient(app)

CUSTOM = {"archetype": "steady", "business_type": "coffee_shop", "scale": "UKE",
          "location_type": "office_district", "days": 120, "start_date": "2025-01-01", "seed": 9}


def create(body):
    return client.post("/api/v1/datasets", json=body)


def test_health():
    assert client.get("/api/v1/health").json() == {"status": "ok"}


def test_catalog_lists_every_option():
    body = client.get("/api/v1/catalog").json()
    assert {a["key"] for a in body["archetypes"]} == {
        "steady", "growing", "declining", "volatile", "seasonal", "event_based"}
    assert {s["key"] for s in body["scales"]} == {"UMI", "UKE", "UME"}
    office = next(l for l in body["location_types"] if l["key"] == "office_district")
    assert office == {"key": "office_district", "weekday_mult": 1.0, "weekend_mult": 0.4}
    assert body["shock_recoveries"] == ["full", "partial", "none"]


def test_presets_mirror_generator_defaults():
    presets = client.get("/api/v1/presets").json()
    assert len(presets) == 11
    assert len({p["id"] for p in presets}) == 11
    assert sum(p["group"] == "with_shock" for p in presets) == 3
    assert sum(p["group"] == "data_coverage" for p in presets) == 1
    assert "steady-warung_sembako-UMI-1" in {p["id"] for p in presets}


# The decision rule_based_v1 gives each preset's CSV (as_of 2025-12-31), checked by hand
# against the engine. The preset cards show expected_decision as a prediction, so it must match.
# If a preset or the engine's rules change, re-score the presets and update this table.
ENGINE_DECISIONS = {
    "steady-warung_sembako-UMI-1": "eligible",                 # 100
    "steady-coffee_shop-UKE-2": "eligible",                    # 100
    "growing-coffee_shop-UME-3": "eligible",                   # 100
    "declining-photocopy_shop-UMI-4": "manual_review",         # 55, trend fails (-30)
    "volatile-fried_chicken_stall-UKE-5": "manual_review",     # 60
    "seasonal-fried_chicken_stall-UMI-6": "eligible",          # 100
    "event_based-bazaar_vendor-UMI-7": "manual_review",        # 70, gaps fail; silent 38 days at the end
    "steady-warung_sembako-UMI-1-shock": "eligible",           # 100, full recovery
    "steady-coffee_shop-UKE-2-shock": "eligible",              # 83, partial recovery
    "seasonal-fried_chicken_stall-UMI-3-shock": "manual_review",  # score held: sales stopped (engine TD-021)
    "steady-warung_sembako-UMI-11": "not_assessed",            # 4 months of history, 6 needed
}


def test_preset_expected_decision_matches_engine():
    presets = client.get("/api/v1/presets").json()
    assert {p["id"]: p["expected_decision"] for p in presets} == ENGINE_DECISIONS


def test_dataset_expected_decision_counts_the_closure():
    ds = create({"preset_id": "seasonal-fried_chicken_stall-UMI-3-shock"}).json()
    assert ds["expected_decision"] == "manual_review"
    df = pd.read_csv(io.StringIO(client.get(f"/api/v1/datasets/{ds['dataset_id']}/csv").text))
    assert set(df["expected_decision"]) == {"manual_review"}
    assert "expected_eligible" not in df.columns


def test_generate_preset_then_preview_and_download():
    r = create({"preset_id": "steady-warung_sembako-UMI-1"})
    assert r.status_code == 201
    ds = r.json()
    assert ds["merchant_id"] == "SYN-steady-warung_sembako-UMI-1"
    assert ds["expected_decision"] == "eligible"
    assert ds["summary"]["period_end"] == "2025-12-31"
    assert ds["summary"]["suggested_as_of"] == "2025-12-31"
    assert ds["suggested_profile"]["mcc"] == "5411"

    assert client.get(f"/api/v1/datasets/{ds['dataset_id']}").json() == ds

    page = client.get(f"/api/v1/datasets/{ds['dataset_id']}/transactions?limit=5&offset=2").json()
    assert page["total"] == ds["summary"]["rows"]
    assert len(page["rows"]) == 5
    assert set(page["rows"][0]) >= {"merchant_id", "date", "amount", "rrn"}

    csv = client.get(f"/api/v1/datasets/{ds['dataset_id']}/csv")
    assert csv.status_code == 200
    assert csv.headers["content-type"].startswith("text/csv")
    assert "SYN-steady-warung_sembako-UMI-1.csv" in csv.headers["content-disposition"]
    df = pd.read_csv(io.BytesIO(csv.content))
    assert len(df) == ds["summary"]["rows"]


def test_permanent_closure_keeps_period_end_as_suggested_as_of():
    ds = create({"preset_id": "seasonal-fried_chicken_stall-UMI-3-shock"}).json()
    s = ds["summary"]
    assert s["last_transaction_date"] < s["period_end"]
    assert s["suggested_as_of"] == s["period_end"]


def test_short_history_preset():
    ds = create({"preset_id": "steady-warung_sembako-UMI-11"}).json()
    assert ds["expected_decision"] == "not_assessed"
    assert ds["summary"]["total_days"] == 120
    assert ds["summary"]["suggested_as_of"] == "2025-12-31"


@pytest.mark.parametrize("days, expected", [(179, "not_assessed"), (180, "eligible")])
def test_expected_decision_follows_the_engines_minimum_history(days, expected):
    assert create({"params": {**CUSTOM, "days": days}}).json()["expected_decision"] == expected


def test_custom_with_shock():
    body = {**CUSTOM, "shock": {"date": "2025-02-01", "duration_days": 10, "recovery": "partial"}}
    r = create({"params": body})
    assert r.status_code == 201
    assert r.json()["params"]["shock"]["recovery"] == "partial"


@pytest.mark.parametrize("body", [
    {"params": {**CUSTOM, "archetype": "event_based", "business_type": "bazaar_vendor",
                "shock": {"date": "2025-02-01", "duration_days": 5}}},
    {"params": {**CUSTOM, "shock": {"date": "2026-02-01", "duration_days": 5}}},
    {"params": {**CUSTOM, "archetype": "unknown"}},
    {"params": {**CUSTOM, "scale": "UBE"}},
    {"preset_id": "steady-warung_sembako-UMI-1", "params": CUSTOM},
    {},
])
def test_invalid_requests_are_422(body):
    assert create(body).status_code == 422


def test_unknown_preset_and_dataset_are_404():
    assert create({"preset_id": "nope"}).status_code == 404
    assert client.get("/api/v1/datasets/nope").status_code == 404
    assert client.get("/api/v1/datasets/nope/csv").status_code == 404
