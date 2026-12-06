"""One-command launcher for DermaScan AI (HAM10000 Web App)."""

import uvicorn
from app.main import app

if __name__ == "__main__":
    print("Menyalakan DermaScan AI di http://127.0.0.1:8000 ...")
    uvicorn.run(app, host="127.0.0.1", port=8000, reload=False)
