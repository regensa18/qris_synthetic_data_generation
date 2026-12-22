import datetime
from typing import Any, Literal

from pydantic import BaseModel, Field, model_validator

from api.catalog import LOCATION_TYPES, SHOCK_RECOVERIES, archetype_keys
import generator as g

Archetype = Literal[tuple(archetype_keys())]
BusinessType = Literal[tuple(g.BUSINESS_TYPES)]
Scale = Literal[tuple(g.BUSINESS_SCALE_CONFIGS)]
LocationType = Literal[tuple(LOCATION_TYPES)]
Recovery = Literal[tuple(SHOCK_RECOVERIES)]
ExpectedEligible = bool | str


class Health(BaseModel):
    status: Literal["ok"]


class ArchetypeInfo(BaseModel):
    key: str
    kind: Literal["continuous", "event"]
    trend_slope: float | None
    noise_sigma: float | None
    expected_eligible: ExpectedEligible


class BusinessTypeInfo(BaseModel):
    key: str
    label: str
    mcc: str
    typical_archetypes: list[str]


class ScaleInfo(BaseModel):
    key: str
    base_daily_revenue: float
    mean_tx_per_day: int


class LocationInfo(BaseModel):
    key: str
    weekday_mult: float
    weekend_mult: float


class Catalog(BaseModel):
    archetypes: list[ArchetypeInfo]
    business_types: list[BusinessTypeInfo]
    scales: list[ScaleInfo]
    location_types: list[LocationInfo]
    shock_recoveries: list[str]
    defaults: dict[str, Any]


class Shock(BaseModel):
    date: datetime.date
    duration_days: int = Field(ge=1, le=365)
    recovery: Recovery = "full"


class DatasetParams(BaseModel):
    archetype: Archetype
    business_type: BusinessType
    scale: Scale = "UMI"
    location_type: LocationType = "residential"
    days: int = Field(365, ge=30, le=730)
    start_date: datetime.date = datetime.date(2025, 1, 1)
    seed: int | None = None
    shock: Shock | None = None

    @model_validator(mode="after")
    def _check_shock(self):
        if self.shock is None:
            return self
        if self.archetype == "event_based":
            raise ValueError("A shock cannot be applied to the event_based archetype.")
        end = self.start_date + datetime.timedelta(days=self.days - 1)
        if not self.start_date <= self.shock.date <= end:
            raise ValueError(f"shock.date must fall within {self.start_date} .. {end}.")
        return self


class Preset(BaseModel):
    id: str
    group: Literal["standard", "with_shock"]
    params: DatasetParams
    expected_eligible: ExpectedEligible


class CreateDataset(BaseModel):
    """Either `preset_id`, or `params` for a custom merchant."""
    preset_id: str | None = None
    params: DatasetParams | None = None

    @model_validator(mode="after")
    def _exactly_one(self):
        if (self.preset_id is None) == (self.params is None):
            raise ValueError("Provide exactly one of `preset_id` or `params`.")
        return self


class Summary(BaseModel):
    rows: int
    period_start: datetime.date
    period_end: datetime.date
    first_transaction_date: datetime.date | None
    last_transaction_date: datetime.date | None
    active_days: int
    total_days: int
    total_revenue: float
    avg_daily_revenue: float          # over active days
    suggested_as_of: datetime.date    # = period_end; pass to the engine as `as_of`


class SuggestedProfile(BaseModel):
    business_name: str
    business_type: str
    business_type_label: str
    mcc: str
    scale: str
    location_type: str


class Dataset(BaseModel):
    dataset_id: str
    merchant_id: str
    preset_id: str | None
    params: DatasetParams
    expected_eligible: ExpectedEligible
    summary: Summary
    suggested_profile: SuggestedProfile
    created_at: datetime.datetime


class TransactionPage(BaseModel):
    total: int
    limit: int
    offset: int
    rows: list[dict[str, Any]]
