import datetime
from typing import Any, Literal

from pydantic import BaseModel, Field, model_validator

from api.catalog import EVENT_DEFAULTS, LIMITS as L, LOCATION_TYPES, SHOCK_RECOVERIES, archetype_keys
import generator as g

Archetype = Literal[tuple(archetype_keys())]
BusinessType = Literal[tuple(g.BUSINESS_TYPES)]
Scale = Literal[tuple(g.BUSINESS_SCALE_CONFIGS)]
LocationType = Literal[tuple(LOCATION_TYPES)]
Recovery = Literal[tuple(SHOCK_RECOVERIES)]
# The engine decision a dataset is expected to get; "unknown" when a custom pattern is set.
ExpectedDecision = Literal["eligible", "manual_review", "not_eligible", "not_assessed", "unknown"]


class Health(BaseModel):
    status: Literal["ok"]


class ArchetypeInfo(BaseModel):
    key: str
    kind: Literal["continuous", "event"]
    trend_slope: float | None
    noise_sigma: float | None
    expected_decision: ExpectedDecision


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
    advanced_defaults: dict[str, Any]   # pre-fill values for POST /datasets/custom `advanced`
    limits: dict[str, Any]              # allowed ranges for the `advanced` fields


class Shock(BaseModel):
    date: datetime.date
    duration_days: int = Field(ge=1, le=365)
    recovery: Recovery = "full"


class GeneralParams(BaseModel):
    """The general merchant settings, shared by `params` and `general`."""
    archetype: Archetype
    business_type: BusinessType
    scale: Scale = "UMI"
    location_type: LocationType = "residential"
    days: int = Field(365, ge=30, le=730)
    start_date: datetime.date = datetime.date(2025, 1, 1)
    shock: Shock | None = None

    @property
    def period_end(self) -> datetime.date:
        return self.start_date + datetime.timedelta(days=self.days - 1)

    @model_validator(mode="after")
    def _check_shock(self):
        if self.shock is None:
            return self
        if self.archetype == "event_based":
            raise ValueError("A shock cannot be applied to the event_based archetype.")
        if not self.start_date <= self.shock.date <= self.period_end:
            raise ValueError(f"shock.date must fall within {self.start_date} .. {self.period_end}.")
        return self


class AppShift(BaseModel):
    """Customers move from payment app A to app B: B's share of the transactions on the first and last day."""
    start_share_b: float = Field(gt=0, lt=1)
    end_share_b: float = Field(gt=0, lt=1)


class DatasetParams(GeneralParams):
    seed: int | None = None
    app_shift: AppShift | None = None   # None = one payment app


# --- advanced params for POST /datasets/custom (limits live in catalog.LIMITS) ---

class MerchantIdentity(BaseModel):
    merchant_id: str | None = Field(None, pattern=r"^[A-Za-z0-9_-]{1,40}$",
                                    description="Also the CSV filename.")
    business_name: str | None = Field(None, min_length=1, max_length=60)


class Volume(BaseModel):
    base_daily_revenue: float | None = Field(None, gt=0, le=L["base_daily_revenue"]["max"],
                                             description="Rupiah per normal day; overrides the scale.")
    mean_tx_per_day: int | None = Field(None, ge=L["mean_tx_per_day"]["min"], le=L["mean_tx_per_day"]["max"],
                                        description="Overrides the scale's transaction count.")
    amount_spread_sigma: float | None = Field(None, ge=0, le=L["sigma"]["max"],
                                              description="0 = equal amounts; higher = a few large tickets.")


class Seasonal(BaseModel):
    peak_date: datetime.date
    amplitude: float = Field(ge=0, le=L["seasonal_amplitude"]["max"], description="0.5 = +50% at peak.")
    width_days: int = Field(10, ge=1, le=L["seasonal_width_days"]["max"])


class Pattern(BaseModel):
    trend_slope: float | None = Field(None, ge=L["trend_slope"]["min"], le=L["trend_slope"]["max"],
                                      description="Daily compounding change; 0.001 = +0.1%/day.")
    noise_sigma: float | None = Field(None, ge=0, le=L["sigma"]["max"])
    seasonal: Seasonal | None = None


class EventParams(BaseModel):
    n_events: int | None = Field(None, ge=1, le=L["n_events"]["max"])
    event_revenue: float | None = Field(None, gt=0, le=L["base_daily_revenue"]["max"])
    duration_min: int | None = Field(None, ge=1, le=L["event_duration"]["max"])
    duration_max: int | None = Field(None, ge=1, le=L["event_duration"]["max"])
    noise_sigma: float | None = Field(None, ge=0, le=L["sigma"]["max"])

    def duration_range(self) -> tuple[int, int]:
        lo, hi = EVENT_DEFAULTS["event_duration_range"]
        return (self.duration_min or lo, self.duration_max or hi)

    @model_validator(mode="after")
    def _check_range(self):
        lo, hi = self.duration_range()
        if lo > hi:
            raise ValueError("event.duration_min must be <= event.duration_max.")
        return self


class AdvancedParams(BaseModel):
    seed: int | None = Field(None, description="Same seed + same request = identical CSV.")
    merchant: MerchantIdentity | None = None
    volume: Volume | None = None
    pattern: Pattern | None = None
    holidays: list[datetime.date] | None = Field(None, max_length=L["holidays"]["max"],
                                                 description="Dates treated like weekend days.")
    event: EventParams | None = None


class CreateCustomDataset(BaseModel):
    general: GeneralParams
    advanced: AdvancedParams | None = None

    @model_validator(mode="after")
    def _check_combination(self):
        g_, a = self.general, self.advanced
        if a is None:
            return self
        is_event = g_.archetype == "event_based"
        if is_event:
            for name in ("pattern", "holidays"):
                if getattr(a, name):
                    raise ValueError(f"advanced.{name} cannot be used with the event_based archetype.")
            if a.event:
                lo, hi = a.event.duration_range()
                n = a.event.n_events or EVENT_DEFAULTS["n_events"]
                if n * hi > g_.days:
                    raise ValueError(f"{n} events of up to {hi} days do not fit in {g_.days} days.")
        elif a.event:
            raise ValueError("advanced.event is only allowed with the event_based archetype.")

        def in_period(d: datetime.date, label: str):
            if not g_.start_date <= d <= g_.period_end:
                raise ValueError(f"{label} must fall within {g_.start_date} .. {g_.period_end}.")

        for d in a.holidays or []:
            in_period(d, "advanced.holidays")
        if a.pattern and a.pattern.seasonal:
            in_period(a.pattern.seasonal.peak_date, "advanced.pattern.seasonal.peak_date")
        return self


class Preset(BaseModel):
    id: str
    group: Literal["standard", "with_shock", "data_coverage"]
    params: DatasetParams
    expected_decision: ExpectedDecision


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


class AppPart(BaseModel):
    """What one payment app sees of the merchant; `key` goes in `GET /datasets/{id}/csv?app=`."""
    key: str
    name: str
    summary: Summary


class Dataset(BaseModel):
    dataset_id: str
    merchant_id: str
    preset_id: str | None
    params: DatasetParams
    expected_decision: ExpectedDecision
    summary: Summary
    apps: list[AppPart]   # empty for a merchant with one payment app
    suggested_profile: SuggestedProfile
    advanced: AdvancedParams | None = None   # set only for POST /datasets/custom
    created_at: datetime.datetime


class TransactionPage(BaseModel):
    total: int
    limit: int
    offset: int
    rows: list[dict[str, Any]]


# --- GET /glossary: plain-language help for every request param ---

class GlossaryValue(BaseModel):
    key: str
    label: str
    description: str


class GlossaryField(BaseModel):
    path: str                         # where it sits in the request body, e.g. "advanced.volume.mean_tx_per_day"
    label: str
    description: str
    unit: str | None = None
    default: Any = None
    default_note: str | None = None   # when the default depends on another choice
    example: Any = None
    required: bool
    min: int | float | None = None
    min_exclusive: bool = False
    max: int | float | None = None
    max_exclusive: bool = False
    values: list[GlossaryValue] | None = None   # meaning of each allowed value (enum fields)


class GlossarySection(BaseModel):
    key: str
    title: str
    description: str
    fields: list[GlossaryField]


class Glossary(BaseModel):
    lang: Literal["id", "en"]
    sections: list[GlossarySection]
