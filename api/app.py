"""HTTP API over the synthetic merchant generator.

Run from the repository root:  uvicorn api.app:app --reload --port 8001
"""
from fastapi import FastAPI, HTTPException, Query
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse

from api import catalog, settings, store
from api.schemas import Catalog, CreateDataset, Dataset, Health, Preset, TransactionPage

app = FastAPI(
    title="QRIS Synthetic Data Generator API",
    version="1.0.0",
    description="Generates synthetic QRIS merchant transaction histories. All data is synthetic.",
)
app.add_middleware(
    CORSMiddleware, allow_origins=settings.CORS_ORIGINS, allow_methods=["*"], allow_headers=["*"],
    expose_headers=["Content-Disposition"],
)


def _get_or_404(dataset_id: str):
    record = store.get(dataset_id)
    if record is None:
        raise HTTPException(404, f"Dataset '{dataset_id}' not found (datasets are cleared on restart).")
    return record


@app.get("/api/v1/health", response_model=Health, tags=["meta"])
def health():
    return {"status": "ok"}


@app.get("/api/v1/catalog", response_model=Catalog, tags=["catalog"])
def get_catalog():
    """Every option a custom merchant can be built from."""
    return catalog.build_catalog()


@app.get("/api/v1/presets", response_model=list[Preset], tags=["catalog"])
def get_presets():
    """The ready-made merchants (the same ones `python generator.py` writes)."""
    return catalog.PRESETS


@app.post("/api/v1/datasets", response_model=Dataset, status_code=201, tags=["datasets"])
def create_dataset(body: CreateDataset):
    if body.preset_id is not None:
        preset = catalog.PRESETS_BY_ID.get(body.preset_id)
        if preset is None:
            raise HTTPException(404, f"Unknown preset_id '{body.preset_id}'.")
        params = preset["params"]
    else:
        params = body.params.model_dump()
    try:
        return store.create(params, preset_id=body.preset_id)
    except ValueError as e:
        raise HTTPException(422, str(e))


@app.get("/api/v1/datasets/{dataset_id}", response_model=Dataset, tags=["datasets"])
def get_dataset(dataset_id: str):
    return _get_or_404(dataset_id)


@app.get("/api/v1/datasets/{dataset_id}/transactions", response_model=TransactionPage, tags=["datasets"])
def get_transactions(dataset_id: str, limit: int = Query(20, ge=1, le=500), offset: int = Query(0, ge=0)):
    total, rows = store.read_rows(_get_or_404(dataset_id), limit, offset)
    return {"total": total, "limit": limit, "offset": offset, "rows": rows}


@app.get("/api/v1/datasets/{dataset_id}/csv", tags=["datasets"],
         response_class=FileResponse, responses={200: {"content": {"text/csv": {}}}})
def download_csv(dataset_id: str):
    record = _get_or_404(dataset_id)
    return FileResponse(record["_path"], media_type="text/csv",
                        filename=f"{record['merchant_id']}.csv")
