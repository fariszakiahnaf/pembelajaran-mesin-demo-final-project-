"""One-command launcher for DermaScan AI (HAM10000 Web App)."""

import copy
import os
import uvicorn
from uvicorn.config import LOGGING_CONFIG
from app.main import app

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
