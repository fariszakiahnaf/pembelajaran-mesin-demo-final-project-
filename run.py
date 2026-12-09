"""One-command launcher for DermaScan AI (HAM10000 Web App)."""

import copy
import uvicorn
from uvicorn.config import LOGGING_CONFIG
from app.main import app

if __name__ == "__main__":
    # Route normal INFO logs to stdout so PowerShell does not mark stderr as NativeCommandError
    log_cfg = copy.deepcopy(LOGGING_CONFIG)
    for handler in ("default", "access"):
        if handler in log_cfg.get("handlers", {}):
            log_cfg["handlers"][handler]["stream"] = "ext://sys.stdout"

    print("Menyalakan DermaScan AI di http://127.0.0.1:8000 ...")
    uvicorn.run(app, host="127.0.0.1", port=8000, reload=False, log_config=log_cfg)
