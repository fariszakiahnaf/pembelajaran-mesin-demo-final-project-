"""One-command launcher for DermaScan AI (HAM10000 Web App)."""

from __future__ import annotations

import copy
import os
import sys
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent
if str(BASE_DIR) not in sys.path:
    sys.path.insert(0, str(BASE_DIR))

import uvicorn  # noqa: E402
from uvicorn.config import LOGGING_CONFIG  # noqa: E402
from app.main import app  # noqa: E402

if __name__ == "__main__":
    # Route normal INFO logs to stdout so PowerShell does not mark stderr as NativeCommandError
    log_cfg = copy.deepcopy(LOGGING_CONFIG)
    for handler in ("default", "access"):
        if handler in log_cfg.get("handlers", {}):
            log_cfg["handlers"][handler]["stream"] = "ext://sys.stdout"

    host = os.getenv("HOST", "127.0.0.1")
    port = int(os.getenv("PORT", "8000"))
    if os.getenv("PORT") and "HOST" not in os.environ:
        host = "0.0.0.0"

    print(f"Menyalakan DermaScan AI di http://{host}:{port} ...")
    uvicorn.run(app, host=host, port=port, reload=False, log_config=log_cfg)
