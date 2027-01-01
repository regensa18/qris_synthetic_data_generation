"""POST /api/v1/datasets/custom: general params plus optional advanced overrides."""
import io
import tempfile
import filecmp

import pandas as pd
import pytest
from fastapi.testclient import TestClient

import generator as g
from api import settings
from api.app import app


@pytest.fixture(autouse=True)
def _tmp_dataset_dir(tmp_path, monkeypatch):
    monkeypatch.setattr(settings, "DATASET_DIR", tmp_path)


client = TestClient(app)

GENERAL = {"archetype": "steady", "business_type": "coffee_shop", "scale": "UKE",
           "location_type": "office_district", "days": 120, "start_date": "2025-01-01"}
EVENT_GENERAL = {"archetype": "event_based", "business_type": "bazaar_vendor", "days": 120,
                 "start_date": "2025-01-01"}


def create(general=GENERAL, advanced=None):
    body = {"general": general}
    if advanced is not None:
        body["advanced"] = advanced
    return client.post("/api/v1/datasets/custom", json=body)


def csv_of(ds) -> pd.DataFrame:
    r = client.get(f"/api/v1/datasets/{ds['dataset_id']}/csv")
    assert r.status_code == 200
    return pd.read_csv(io.BytesIO(r.content), dtype={"rrn": str})


def test_general_only_returns_same_dataset_shape():
    r = create()
    assert r.status_code == 201
    ds = r.json()
    assert ds["advanced"] is None
    assert ds["preset_id"] is None
    assert ds["params"]["seed"] is None
    assert ds["expected_decision"] == "not_assessed"   # 120 days, the engine needs 180
    assert ds["summary"]["period_end"] == "2025-04-30"
    assert set(ds) == set(client.post("/api/v1/datasets", json={"params": GENERAL}).json())


def test_same_seed_gives_identical_csv_and_other_seed_differs():
    a = csv_of(create(advanced={"seed": 42}).json())
    b = csv_of(create(advanced={"seed": 42}).json())
    c = csv_of(create(advanced={"seed": 43}).json())
    pd.testing.assert_frame_equal(a, b)
    assert a["rrn"].is_unique
    assert not a["amount"].equals(c["amount"])


def test_generator_is_fully_reproducible_from_seed():
    d1, d2 = tempfile.mkdtemp(), tempfile.mkdtemp()
    kwargs = dict(archetype_name="volatile", business_type="fried_chicken_stall", seed=7,
                  shock_date="2025-03-01", shock_duration_days=5, shock_recovery="partial")
    assert filecmp.cmp(g.generate_and_save_merchant(d1, **kwargs),
                       g.generate_and_save_merchant(d2, **kwargs), shallow=False)


def test_merchant_identity():
    ds = create(advanced={"seed": 1, "merchant": {"merchant_id": "SYN-DEMO-001",
                                                   "business_name": "Kopi Pak Budi"}}).json()
    assert ds["merchant_id"] == "SYN-DEMO-001"
    assert ds["suggested_profile"]["business_name"] == "Kopi Pak Budi"
    r = client.get(f"/api/v1/datasets/{ds['dataset_id']}/csv")
    assert "SYN-DEMO-001.csv" in r.headers["content-disposition"]
    assert set(csv_of(ds)["pop_name"]) == {"Kopi Pak Budi"}
    assert ds["advanced"]["merchant"]["business_name"] == "Kopi Pak Budi"


def test_volume_overrides():
    low = create(advanced={"seed": 1, "volume": {"mean_tx_per_day": 5}}).json()
    high = create(advanced={"seed": 1, "volume": {"mean_tx_per_day": 80,
                                                  "base_daily_revenue": 5_000_000}}).json()
    assert high["summary"]["rows"] > 5 * low["summary"]["rows"]
    assert high["summary"]["avg_daily_revenue"] > 3 * low["summary"]["avg_daily_revenue"]


def test_amount_spread_zero_means_equal_amounts_per_day():
    df = csv_of(create(advanced={"seed": 1, "volume": {"amount_spread_sigma": 0}}).json())
    spread = df.groupby("date")["amount"].agg(lambda s: s.max() - s.min())
    assert spread.max() <= 0.02


def test_pattern_trend_and_label():
    ds = create(general={**GENERAL, "location_type": "market"},
                advanced={"seed": 1, "pattern": {"trend_slope": -0.01, "noise_sigma": 0.05}}).json()
    assert ds["expected_decision"] == "unknown"
    daily = csv_of(ds).groupby("date")["amount"].sum()
    half = len(daily) // 2
    assert daily.iloc[half:].mean() < 0.6 * daily.iloc[:half].mean()


def test_seasonal_peak_raises_revenue_near_peak():
    ds = create(general={**GENERAL, "location_type": "market"},
                advanced={"seed": 1, "pattern": {"noise_sigma": 0, "seasonal": {
                    "peak_date": "2025-02-15", "amplitude": 1.0, "width_days": 5}}}).json()
    daily = csv_of(ds).groupby("date")["amount"].sum()
    assert daily["2025-02-15"] > 1.8 * daily["2025-01-10"]


def test_holidays_act_like_weekends():
    # office_district: weekends at 0.4x. 2025-01-08 and 01-09 are a Wednesday and a Thursday.
    ds = create(advanced={"seed": 1, "pattern": {"noise_sigma": 0},
                          "holidays": ["2025-01-08", "2025-01-09"]}).json()
    daily = csv_of(ds).groupby("date")["amount"].sum()
    assert daily["2025-01-08"] == pytest.approx(0.4 * daily["2025-01-07"], rel=0.01)


def test_event_overrides():
    ds = create(general=EVENT_GENERAL, advanced={"seed": 3, "event": {
        "n_events": 6, "event_revenue": 3_000_000, "duration_min": 2, "duration_max": 3}}).json()
    assert ds["summary"]["active_days"] <= 6 * 3
    assert ds["summary"]["active_days"] >= 2 * 2   # placement can give up on some events
    assert 2_000_000 < ds["summary"]["avg_daily_revenue"] < 4_500_000


BAD = [
    (GENERAL, {"event": {"n_events": 2}}),                                    # event on non-event
    (EVENT_GENERAL, {"pattern": {"trend_slope": 0.001}}),                     # pattern on event
    (EVENT_GENERAL, {"holidays": ["2025-01-10"]}),                            # holidays on event
    ({**EVENT_GENERAL, "shock": {"date": "2025-02-01", "duration_days": 5}}, None),
    (EVENT_GENERAL, {"event": {"duration_min": 5, "duration_max": 2}}),
    (EVENT_GENERAL, {"event": {"n_events": 50, "duration_max": 5}}),          # 250 > 120 days
    (GENERAL, {"holidays": ["2026-01-01"]}),
    (GENERAL, {"pattern": {"seasonal": {"peak_date": "2024-12-01", "amplitude": 0.5}}}),
    (GENERAL, {"merchant": {"merchant_id": "../etc/passwd"}}),
    (GENERAL, {"volume": {"base_daily_revenue": 0}}),
    (GENERAL, {"volume": {"mean_tx_per_day": 501}}),
    (GENERAL, {"pattern": {"trend_slope": 0.5}}),
    (GENERAL, {"pattern": {"noise_sigma": -1}}),
    ({**GENERAL, "archetype": "unknown"}, None),
    ({k: v for k, v in GENERAL.items() if k != "archetype"}, None),
]


@pytest.mark.parametrize("general,advanced", BAD)
def test_invalid_requests_are_422(general, advanced):
    assert create(general, advanced).status_code == 422


def test_catalog_exposes_advanced_defaults_and_limits():
    body = client.get("/api/v1/catalog").json()
    ev = body["advanced_defaults"]["event"]
    assert ev == {"n_events": 4, "event_revenue": 1_500_000, "duration_min": 2, "duration_max": 5,
                  "noise_sigma": 0.15}
    assert body["advanced_defaults"]["volume"]["amount_spread_sigma"] == 0.6
    assert body["limits"]["mean_tx_per_day"] == {"min": 1, "max": 500}


def test_closure_without_reopening_expects_manual_review():
    general = {**GENERAL, "days": 365}
    ds = create(general={**general, "shock": {"date": "2025-03-01", "duration_days": 5, "recovery": "none"}}).json()
    assert ds["expected_decision"] == "manual_review"
    ds = create(general={**general, "shock": {"date": "2025-03-01", "duration_days": 5, "recovery": "full"}}).json()
    assert ds["expected_decision"] == "eligible"
