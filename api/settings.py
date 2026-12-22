"""HTTP API settings, read from environment variables with local-dev defaults."""
import os
import tempfile
from pathlib import Path

CORS_ORIGINS = [
    o.strip() for o in os.environ.get("CORS_ORIGINS", "http://localhost:5173").split(",") if o.strip()
]
# Where generated datasets are written. Default: a fresh OS temp dir per server start.
DATASET_DIR = Path(os.environ.get("DATASET_DIR") or tempfile.mkdtemp(prefix="qris_datasets_"))
