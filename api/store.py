"""Dataset storage: one folder per dataset under settings.DATASET_DIR, indexed in memory.

Transaction rows are not reproducible from the seed (see README limitations), so a generated
dataset is kept on disk; preview and download then always show the same rows.
The index is cleared when the server restarts.
"""
import datetime
import uuid
from pathlib import Path
from typing import Any

import pandas as pd

import generator as g
from api import catalog, settings

_INDEX: dict[str, dict[str, Any]] = {}


# A custom sales pattern no longer matches the archetype, so the outcome is not predicted.
CUSTOM_PATTERN_DECISION = "unknown"


def _to_generator_kwargs(params: dict[str, Any], advanced: dict[str, Any] | None) -> dict[str, Any]:
    """API params (+ optional advanced block) -> generate_and_save_merchant kwargs."""
    shock = params.get("shock")
    kwargs: dict[str, Any] = dict(
        archetype_name=params["archetype"],
        business_type=params["business_type"],
        merchant_business_scale=params["scale"],
        location_type=params["location_type"],
        days=params["days"],
        start_date=str(params["start_date"]),
        seed=params.get("seed"),
        shock_date=str(shock["date"]) if shock else None,
        shock_duration_days=shock["duration_days"] if shock else None,
        shock_recovery=shock["recovery"] if shock else "full",
    )
    shift = params.get("app_shift")
    if shift:
        kwargs["app_shift"] = (shift["start_share_b"], shift["end_share_b"])
    if not advanced:
        return kwargs

    merchant = advanced.get("merchant") or {}
    volume = advanced.get("volume") or {}
    pattern = advanced.get("pattern") or {}
    seasonal = pattern.get("seasonal") or {}
    event = advanced.get("event") or {}
    holidays = advanced.get("holidays")
    duration = None
    if event.get("duration_min") is not None or event.get("duration_max") is not None:
        lo, hi = catalog.EVENT_DEFAULTS["event_duration_range"]
        duration = (event.get("duration_min") or lo, event.get("duration_max") or hi)

    overrides = dict(
        merchant_id=merchant.get("merchant_id"),
        business_name=merchant.get("business_name"),
        base_revenue=volume.get("base_daily_revenue"),
        base_count=volume.get("mean_tx_per_day"),
        amount_sigma=volume.get("amount_spread_sigma"),
        trend_slope=pattern.get("trend_slope"),
        noise_sigma=pattern.get("noise_sigma"),
        seasonal_peak_date=str(seasonal["peak_date"]) if seasonal else None,
        seasonal_amplitude=seasonal.get("amplitude"),
        seasonal_width_days=seasonal.get("width_days"),
        holiday_calendar=[str(d) for d in holidays] if holidays else None,
        event_revenue=event.get("event_revenue"),
        n_events=event.get("n_events"),
        event_duration_range=duration,
        event_noise_sigma=event.get("noise_sigma"),
    )
    kwargs.update({k: v for k, v in overrides.items() if v is not None})
    return kwargs


def _summary(df: pd.DataFrame, start: datetime.date, days: int) -> dict[str, Any]:
    """Figures of these transactions over the generated period."""
    dates = pd.to_datetime(df["date"])
    active_days = int(dates.dt.date.nunique())
    total_revenue = float(df["amount"].sum())
    end = start + datetime.timedelta(days=days - 1)
    return {
        "rows": len(df),
        "period_start": start,
        "period_end": end,
        "first_transaction_date": dates.min().date(),
        "last_transaction_date": dates.max().date(),
        "active_days": active_days,
        "total_days": days,
        "total_revenue": round(total_revenue, 2),
        "avg_daily_revenue": round(total_revenue / active_days, 2),
        "suggested_as_of": end,
    }


def create(params: dict[str, Any], preset_id: str | None = None,
           advanced: dict[str, Any] | None = None) -> dict[str, Any]:
    dataset_id = uuid.uuid4().hex
    out_dir = settings.DATASET_DIR / dataset_id
    path = g.generate_and_save_merchant(output_dir=str(out_dir), **_to_generator_kwargs(params, advanced))
    df = pd.read_csv(path)
    if df.empty:
        raise ValueError("The generated merchant has no transactions; adjust the parameters.")

    start = pd.Timestamp(params["start_date"]).date()
    biz = g.BUSINESS_TYPES[params["business_type"]]

    record = {
        "dataset_id": dataset_id,
        "merchant_id": str(df["merchant_id"].iloc[0]),
        "preset_id": preset_id,
        "params": params,
        "expected_decision": (CUSTOM_PATTERN_DECISION if advanced and advanced.get("pattern")
                              else catalog.expected_decision(params)),
        "summary": _summary(df, start, params["days"]),
        "apps": [{"key": key, "name": g.APPS[key], "summary": _summary(part, start, params["days"])}
                 for key, part in df.groupby("app")] if "app" in df.columns else [],
        "suggested_profile": {
            "business_name": str(df["pop_name"].iloc[0]),
            "business_type": params["business_type"],
            "business_type_label": biz["label"],
            "mcc": biz["mcc"],
            "scale": params["scale"],
            "location_type": params["location_type"],
        },
        "advanced": advanced,
        "created_at": datetime.datetime.now(datetime.timezone.utc),
        "_path": Path(path),
    }
    _INDEX[dataset_id] = record
    return record


def get(dataset_id: str) -> dict[str, Any] | None:
    return _INDEX.get(dataset_id)


def read_rows(record: dict[str, Any], limit: int, offset: int) -> tuple[int, list[dict[str, Any]]]:
    df = pd.read_csv(record["_path"], dtype={"rrn": str, "mcc": str})
    page = df.iloc[offset: offset + limit]
    rows = page.astype(object).where(page.notna(), None).to_dict(orient="records")
    return len(df), rows


def app_csv(record: dict[str, Any], app: str) -> str:
    """The export one payment app would give: only its own transactions, without the `app` column."""
    df = pd.read_csv(record["_path"], dtype=str, keep_default_na=False)
    return df[df["app"] == app].drop(columns="app").to_csv(index=False)
