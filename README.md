# QRIS Synthetic Data Generation

[![CI](https://github.com/regensa18/qris_synthetic_data_generation/actions/workflows/ci.yml/badge.svg)](https://github.com/regensa18/qris_synthetic_data_generation/actions/workflows/ci.yml)

A generator of synthetic, QRIS-style transaction histories for Indonesian MSME merchants. Each
merchant follows a defined behavioural archetype (steady, growing, declining, volatile,
seasonal, event-based), optionally with a temporary closure, and is written to its own CSV file
of individual transactions together with a ground-truth label.

It is the data source for the companion project `qris-credit-scoring-engine`. **All data is
synthetic**; no real merchants, transactions or proprietary schemas are used or included.

## Why this exists

The credit scoring engine needs merchant transaction histories to be tested against, and real
QRIS data is private and cannot be shared. This project produces stand-in data whose behaviour
is known in advance, so the engine can be checked against cases where the expected outcome is
understood: a steady warung should pass, a declining shop should be flagged, a bazaar vendor
with long idle periods is a deliberately hard case.

The generator is designed separately from the engine. Each archetype's behaviour and parameters
are written down in [`archetypes.md`](archetypes.md) from domain reasoning first, before any
scoring threshold exists, so the engine's thresholds are not tuned to fit the generator
(avoiding circular validation).

## Quick start

Requires Python 3.10 or newer (developed on 3.14).

```bash
git clone https://github.com/regensa18/qris_synthetic_data_generation.git
cd qris_synthetic_data_generation

python -m venv .venv
source .venv/bin/activate         # Windows: .venv\Scripts\activate
pip install -r requirements-dev.txt

python generator.py
```

This writes twelve merchant files, one year each (2025-01-01 to 2025-12-31) except one:

```
synthetic_merchants/               7 merchants, one per archetype/business combination
synthetic_merchants_with_shock/    3 merchants with a temporary or permanent closure
synthetic_merchants_data_coverage/ 1 merchant with only 4 months of history (too short to score),
                                  1 merchant whose customers move from payment app A to app B
```

These folders are git-ignored; run the generator to recreate them.

Dependencies are split into three files, each including the one before it:

| File | Contents | Used by |
|---|---|---|
| `requirements.txt` | Runtime only: `numpy`, `pandas`, FastAPI, uvicorn, pydantic | The generator, the API and the Docker image |
| `requirements-dev.txt` | + `pytest`, `httpx` | Local development and CI (`make install`) |
| `requirements-notebooks.txt` | + Jupyter, matplotlib and the rest of the notebook environment | The exploration notebooks (`make notebooks`) |

## Usage

To generate a single merchant from Python:

```python
from generator import generate_and_save_merchant

path = generate_and_save_merchant(
    output_dir="synthetic_merchants",
    archetype_name="steady",           # steady | growing | declining | volatile | seasonal | event_based
    business_type="warung_sembako",    # see "Business types" below
    merchant_business_scale="UMI",     # UMI | UKE | UME
    location_type="residential",       # residential | office_district | attraction | market
    days=365,
    start_date="2025-01-01",
    seed=1,
    # optional temporary closure (continuous archetypes only)
    shock_date="2025-04-10",
    shock_duration_days=18,
    shock_recovery="full",             # full | partial | none
)
```

The merchant ID, and so the filename, defaults to
`SYN-<archetype>-<business_type>-<scale>-<seed>`, for example
`SYN-steady-warung_sembako-UMI-1.csv`.

To change the set of merchants produced by `python generator.py`, edit the
`DEFAULT_MERCHANTS`, `DEFAULT_MERCHANTS_WITH_SHOCK` and `DEFAULT_MERCHANTS_DATA_COVERAGE` lists near the bottom of
`generator.py`. The HTTP API serves the same lists as its presets, so a change shows up in
both.

### Output format

One CSV per merchant, one row per transaction:

| Column | Notes |
|---|---|
| `merchant_id` | Same value on every row of the file |
| `date` | `YYYY-MM-DD`; daily granularity, no time of day |
| `amount` | Transaction amount in IDR, greater than 0 |
| `type` | Always `credit` |
| `pop_name` | Display name, such as `Toko Sembako MI-1` |
| `rrn` | Random 12-digit reference number |
| `mcc` | Merchant Category Code (ISO 18245) for the business type |
| `merchant_business_scale` | `UMI`, `UKE` or `UME` |
| `business_type` | Generator business type key |
| `archetype` | Ground-truth archetype |
| `expected_decision` | The engine decision the merchant is expected to get: `eligible`, `manual_review`, `not_eligible` or `not_assessed` (see [Expected decision](#expected-decision)) |
| `shock_date`, `shock_duration_days`, `shock_recovery` | Only present when a closure was applied |
| `app` | `A` or `B`, the payment app; only present for a merchant with two apps |

```csv
merchant_id,date,amount,type,pop_name,rrn,mcc,merchant_business_scale,business_type,archetype,expected_decision
SYN-steady-warung_sembako-UMI-1,2025-01-01,56880.82,credit,Toko Sembako MI-1,299177239673,5411,UMI,warung_sembako,steady,eligible
SYN-steady-warung_sembako-UMI-1,2025-01-01,8601.74,credit,Toko Sembako MI-1,232701153122,5411,UMI,warung_sembako,steady,eligible
```

A day with no sales (a closure, or a non-event day for a bazaar vendor) has no rows at all,
which is how it would appear in a real QRIS history.

The schema uses only fields from the public EMVCo Merchant-Presented QR specification and
Indonesia's public QRIS implementation, never any company's internal schema. The reasoning is
in `archetypes.md`.

## HTTP API

The generator is also available over HTTP, for the demo front end (`fe_credit_scoring_engine`)
of the credit scoring engine.

```bash
make install        # once: creates .venv/ and installs requirements-dev.txt
make api            # http://localhost:8001, interactive docs at http://localhost:8001/docs
make test
```

Without `make`, from the repository root (Windows: `.venv\Scripts\...`):

```bash
python -m venv .venv && .venv/bin/pip install -r requirements-dev.txt
.venv/bin/uvicorn api.app:app --reload --port 8001
```

Use `VENV=<dir> make ...` to point the Makefile at a different virtual environment.

| Method & path | Purpose |
|---|---|
| `GET /api/v1/health` | Liveness |
| `GET /api/v1/catalog` | Every option for a custom merchant: archetypes, business types, scales, location types (with weekday/weekend multipliers), closure recoveries, defaults, plus `advanced_defaults` and `limits` for the advanced params |
| `GET /api/v1/glossary?lang=id\|en` | What every request param means, in plain language (Indonesian by default), grouped into sections for a static help page: label, description, unit, default, min/max and the meaning of each choice |
| `GET /api/v1/presets` | The 12 default merchants (the three `DEFAULT_MERCHANTS` lists), with stable ids such as `steady-warung_sembako-UMI-1` and `seasonal-fried_chicken_stall-UMI-3-shock` |
| `POST /api/v1/datasets` | Generate a merchant: `{"preset_id": "..."}` or `{"params": {archetype, business_type, scale, location_type, days, start_date, seed, shock: {date, duration_days, recovery}, app_shift: {start_share_b, end_share_b}}}`. Returns 201 with the dataset |
| `POST /api/v1/datasets/custom` | Generate a merchant from `{"general": {...}, "advanced": {...}}`: the general params above (without seed) plus optional advanced overrides. Returns 201 with the same dataset shape |
| `GET /api/v1/datasets/{id}` | The dataset: `merchant_id`, `params`, `expected_decision`, `summary`, `apps` (what each payment app sees, empty for one app), `suggested_profile`, `advanced` (null unless created through `/datasets/custom`) |
| `GET /api/v1/datasets/{id}/transactions?limit=20&offset=0` | A page of transaction rows, for a preview table |
| `GET /api/v1/datasets/{id}/csv` | The CSV file (`<merchant_id>.csv`). With `?app=A` or `?app=B`, the export of one payment app |

```bash
curl -X POST http://localhost:8001/api/v1/datasets -H 'content-type: application/json' \
     -d '{"preset_id": "steady-warung_sembako-UMI-1"}'
```

### Custom datasets with advanced params

`general` is required; `advanced` and every field inside it are optional. Anything left out
uses the archetype's or scale's default (see `GET /api/v1/catalog`).

```jsonc
POST /api/v1/datasets/custom
{
  "general": {"archetype": "steady", "business_type": "coffee_shop", "scale": "UKE",
              "location_type": "office_district", "days": 365, "start_date": "2025-01-01",
              "shock": {"date": "2025-07-11", "duration_days": 7, "recovery": "partial"}},
  "advanced": {
    "seed": 42,                                          // same seed + same request = identical CSV
    "merchant": {"merchant_id": "SYN-DEMO-001", "business_name": "Kopi Pak Budi"},
    "volume":   {"base_daily_revenue": 1200000, "mean_tx_per_day": 35, "amount_spread_sigma": 0.6},
    "pattern":  {"trend_slope": 0.001, "noise_sigma": 0.12,
                 "seasonal": {"peak_date": "2025-03-31", "amplitude": 0.5, "width_days": 10}},
    "holidays": ["2025-03-31", "2025-04-01"],            // treated like weekend days
    "event":    {"n_events": 6, "event_revenue": 2000000, "duration_min": 2, "duration_max": 5,
                 "noise_sigma": 0.15}                    // event_based only
  }
}
```

Rules (422 otherwise):
- `event` only with `event_based`; `pattern`, `holidays` and `shock` never with `event_based`.
- `duration_min <= duration_max`, and `n_events * duration_max <= days`.
- Holidays and the seasonal peak fall inside the period.
- `merchant_id` matches `^[A-Za-z0-9_-]{1,40}$` (it becomes the filename).
- Numeric ranges are listed in `GET /catalog` → `limits`.

When `pattern` is set, `expected_decision` becomes `"unknown"`,
because the archetype's expected decision no longer describes the data.

Notes:
- `summary.suggested_as_of` is the last day of the generated **period**, not the last
  transaction. Pass it to the engine as `as_of`; for a merchant that never reopened
  (`recovery: none`) the data ends early, and the engine has to see that gap.
- Invalid input returns 422, for example a closure on `event_based`, a closure date outside
  the period, or an unknown archetype or scale. An unknown preset or dataset returns 404.
- Generated files are kept on disk, one folder per dataset under `DATASET_DIR`, so preview
  and download always show the same rows, including datasets created without a seed. The index is held in memory and cleared
  when the server restarts.
- Display text (titles, descriptions, translations) belongs to the front end; the API returns
  structured data only. The exception is `GET /glossary`: its text lives in `api/glossary.py`,
  next to the params it explains. Its defaults and min/max are read from the schemas, and
  `tests/test_glossary.py` fails when a request field has no explanation.

| Environment variable | Default |
|---|---|
| `PORT` (Makefile only) | `8001` |
| `CORS_ORIGINS` | `http://localhost:5173` (comma-separated) |
| `DATASET_DIR` | a new OS temp directory per server start |

## Docker

The image runs the HTTP API only (`generator.py` + `api/`), on `python:3.14-slim` as a non-root
user, with a health check on `/api/v1/health`. Notebooks, tests and generated CSVs are left out
by `.dockerignore`.

```bash
docker build -t qris-generator .
docker run --rm -p 8001:8001 qris-generator
# open http://localhost:8001/docs
```

Environment variables are passed with `-e`, for example to allow another front-end origin:

```bash
docker run --rm -p 8001:8001 -e CORS_ORIGINS=http://localhost:8080 qris-generator
```

Generated datasets are written under `/tmp` inside the container and, like the in-memory index,
are lost when the container stops. No volume is needed: a dataset is only meant to live for one
demo session, and the same preset or seed regenerates identical data.

## Continuous integration

GitHub Actions ([`.github/workflows/ci.yml`](.github/workflows/ci.yml)) runs on every push to
`main` and on every pull request:

| Job | What it checks |
|---|---|
| `test` | Installs `requirements-dev.txt` on Python 3.14 and runs `pytest tests` |
| `docker` | Runs after `test` passes: builds the image, starts it, waits for `/api/v1/health`, generates the `steady-warung_sembako-UMI-1` preset and downloads its CSV, failing if the file has 30 lines or fewer |

## How a merchant is generated

Generation happens in two steps: a daily revenue series, then the split of each day into
individual transactions.

```
archetype + scale + location  ->  daily revenue  ->  (optional) closure  ->  transactions  ->  CSV
```

**1. Daily revenue.** For the continuous archetypes:

```
revenue(t) = base_revenue × trend(t) × weekly(t) × annual(t) × noise(t)
```

- `trend(t)`: compounding daily change, `(1 + trend_slope) ^ t`.
- `weekly(t)`: the day-of-week shape set by `location_type`.
- `annual(t)`: a smooth Gaussian bump around a seasonal peak (used by `seasonal`).
- `noise(t)`: log-normal daily noise with the archetype's `noise_sigma`.

Event-based merchants use a different mechanism: zero revenue every day, except inside a few
randomly placed, non-overlapping event windows.

**2. Transactions.** Each trading day gets a Poisson-distributed number of transactions (mean
set by the business scale), and the day's revenue is split between them with log-normal weights,
so most transactions are small with an occasional large one. The amounts in a day sum to that
day's revenue.

## Archetypes

| Archetype | Mechanism | Default parameters | `expected_decision` |
|---|---|---|---|
| `steady` | Flat trend, low noise | slope 0, sigma 0.08 | `eligible` |
| `growing` | Positive trend | +0.25% per day, sigma 0.10 | `eligible` |
| `declining` | Negative trend | −0.25% per day, sigma 0.10 | `manual_review` |
| `volatile` | Flat trend, high noise | slope 0, sigma 0.45 | `manual_review` |
| `seasonal` | Flat trend, annual bump | +50% at peak (2025-03-31, Lebaran), width 10 days, sigma 0.10 | `eligible` |
| `event_based` | Zero baseline, revenue only in event windows | 4 events of 2 to 5 days, about Rp1.5M per event day | `manual_review` |

`volatile` and `event_based` are intentionally ambiguous. They are the cases where a naive
"consistent daily revenue" rule gives the wrong answer, and where the scoring engine's judgment
is actually tested. With today's engine (`rule_based_v1`) both land in manual review.
An event-based merchant's volatility is structured (predictable given the
event dates), not noise, so it is kept as its own archetype rather than folded into `volatile`.

### Location type

Location changes the weekly shape and applies to every archetype except `event_based`:

| `location_type` | Weekend (Sat–Sun) | Weekday |
|---|---|---|
| `residential` | ×1.15 | ×1.0 |
| `office_district` | ×0.4 | ×1.0 |
| `attraction` | ×1.7 | ×0.6 |
| `market` | ×1.0 | ×1.0 |

### Business scale

Scales follow the UMKM categories. Usaha besar (`UBE`) is deliberately excluded because it is
not part of UMKM.

| Scale | Base daily revenue | Mean transactions per day | Average transaction |
|---|---|---|---|
| `UMI` (mikro) | Rp350,000 | 12 | about Rp29,000 |
| `UKE` (kecil) | Rp900,000 | 28 | about Rp32,000 |
| `UME` (menengah) | Rp2,800,000 | 75 | about Rp37,000 |

These represent a typical merchant in each category, well below the legal ceilings in PP 7/2021
(for example, up to about Rp5.5 million per day for usaha mikro).

### Business types

| Key | Label | MCC | Typical archetypes |
|---|---|---|---|
| `warung_sembako` | Toko Sembako | 5411 | steady, declining, growing |
| `fried_chicken_stall` | Warung Ayam Goreng | 5814 | steady, seasonal, growing |
| `coffee_shop` | Kedai Kopi | 5812 | steady, growing, volatile |
| `photocopy_shop` | Fotokopi & Percetakan | 7338 | steady, declining |
| `bazaar_vendor` | Pedagang Bazaar | 5399 | event_based |

The typical archetypes are documentation only; the generator does not enforce them.

### Temporary closures (shocks)

A shock models an abrupt closure such as a fire, renovation or illness. From `shock_date`, the
merchant has zero transactions for `shock_duration_days`. Afterwards:

| `shock_recovery` | After the closure |
|---|---|
| `full` | Sales return to their earlier level |
| `partial` | Sales settle at 60% of their earlier level |
| `none` | The merchant never reopens; the data simply ends at the shock date |

Shocks apply to continuous archetypes only, not to `event_based`. The default run produces:

| File | Closure | Recovery |
|---|---|---|
| `SYN-steady-warung_sembako-UMI-1` | 18 days from 2025-04-10 | full |
| `SYN-steady-coffee_shop-UKE-2` | 7 days from 2025-07-11 | partial |
| `SYN-seasonal-fried_chicken_stall-UMI-3` | 5 days from 2025-10-11 | none |

## Project layout

```
generator.py           archetype, scale and business configs; all generation functions; default merchants and run
archetypes.md          design document: archetype reasoning, schema sources, open questions
exploration.ipynb      notebooks used to develop and visually check the generator
exploration_new.ipynb
requirements.txt       runtime dependencies (generator + API)
requirements-dev.txt   + test tools
requirements-notebooks.txt  + notebook environment
Makefile               install, api, test, generate, notebooks
Dockerfile             image for the HTTP API
.dockerignore
.editorconfig          indentation: 4 spaces, 2 for YAML/JSON/Markdown, tabs in Makefile
.github/workflows/     CI: tests, then a Docker build and smoke test
api/                   HTTP API: app, catalog and presets, schemas, dataset store
tests/                 API tests
```

More detail on the reasoning behind each archetype and schema field:
[`archetypes.md`](archetypes.md).

## Use with the credit scoring engine

The fixtures in `qris-credit-scoring-engine/tests/fixtures/` come from this generator. The
engine reads the required columns (`merchant_id`, `date`, `amount`, `rrn`) and ignores the
label columns. Because the files cover 2025, assess them with the end of that period as the
assessment date:

```bash
python main.py path/to/SYN-steady-warung_sembako-UMI-1.csv --as-of 2025-12-31
```

The `expected_decision` label is a sanity check of the engine's behaviour, not a measure of its
accuracy.

### Expected decision

`expected_decision` is the decision the scoring engine is expected to give: `eligible`,
`manual_review`, `not_eligible` or `not_assessed`, the same four values the engine returns. The FE shows it on
the preset cards as a prediction.

- It starts from the archetype (table above). `declining` is `manual_review`, not
  `not_eligible`: the engine fails only its trend rule (−30) and still passes stability, so it
  scores 55, inside the manual-review band (50 to 79).
- A closure with recovery `none` turns `eligible` into `manual_review`. The merchant has no
  recent transactions: the engine's continuity rule fails, and its `recent_activity` rule keeps
  the merchant out of the eligible category whatever the score.
- Fewer than 180 days of data makes it `not_assessed`: the engine needs 6 months of history.
- A custom `pattern` makes it `unknown` (API only).

`tests/test_api.py` fixes the expected decision of all 12 presets, checked by hand against the
engine. If the presets or the engine's rules change, re-score the presets and update that table.

## Limitations

- Parameters come from domain reasoning, not calibration against real QRIS data or Bank
  Indonesia aggregate figures. That refinement is still open (see `archetypes.md`).
- `rrn` values are seeded random 12-digit placeholders, not real reference numbers. With a
  seed the whole CSV is reproducible; without one, every run differs.
- `expected_decision` is a rule of thumb (archetype + closure recovery + length of history), checked against the
  engine for the presets only. Custom parameters, such as a long closure with partial recovery,
  can land in another band than predicted.
- The `seasonal` archetype's default peak date is fixed at 2025-03-31. Override it per request
  with `advanced.pattern.seasonal.peak_date`.
- Holidays are only applied when passed (`advanced.holidays`, or `holiday_calendar` in
  `generate_and_save_merchant`); there is no built-in Indonesian holiday calendar.
- Event-based merchants ignore business scale for revenue (Rp1.5M per event day by default,
  overridable with `advanced.event.event_revenue`) and ignore location type.
- Zero QRIS activity means no income visible through QRIS, not no income. A bazaar vendor may
  sell online or by bank transfer between events; the generator does not model other channels.
- The schema fields listed as cosmetic in `archetypes.md` (`nmid`, `mpan`, `terminal_id`,
  `merchant_city`, and others) are not generated yet.
- Daily granularity only; there are no transaction timestamps.

## Disclaimer

This is a research and portfolio project. The data it produces is synthetic, does not describe
any real merchant, and is not derived from any company's internal systems or data.
