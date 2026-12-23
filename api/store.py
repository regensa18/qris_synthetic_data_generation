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


def create(params: dict[str, Any], preset_id: str | None = None) -> dict[str, Any]:
    dataset_id = uuid.uuid4().hex
    out_dir = settings.DATASET_DIR / dataset_id
    shock = params.get("shock")
    path = g.generate_and_save_merchant(
        output_dir=str(out_dir),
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
    df = pd.read_csv(path)
    if df.empty:
        raise ValueError("The generated merchant has no transactions; adjust the parameters.")

    start = pd.Timestamp(params["start_date"]).date()
    end = start + datetime.timedelta(days=params["days"] - 1)
    dates = pd.to_datetime(df["date"])
    active_days = int(dates.dt.date.nunique())
    total_revenue = float(df["amount"].sum())
    biz = g.BUSINESS_TYPES[params["business_type"]]

    record = {
        "dataset_id": dataset_id,
        "merchant_id": str(df["merchant_id"].iloc[0]),
        "preset_id": preset_id,
        "params": params,
        "expected_eligible": catalog.expected_eligible(params["archetype"]),
        "summary": {
            "rows": len(df),
            "period_start": start,
            "period_end": end,
            "first_transaction_date": dates.min().date(),
            "last_transaction_date": dates.max().date(),
            "active_days": active_days,
            "total_days": params["days"],
            "total_revenue": round(total_revenue, 2),
            "avg_daily_revenue": round(total_revenue / active_days, 2),
            "suggested_as_of": end,
        },
        "suggested_profile": {
            "business_name": str(df["pop_name"].iloc[0]),
            "business_type": params["business_type"],
            "business_type_label": biz["label"],
            "mcc": biz["mcc"],
            "scale": params["scale"],
            "location_type": params["location_type"],
        },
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
