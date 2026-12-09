"""
FastAPI backend for HAM10000 Dermoscopy Skin Lesion Classification Web App.
"""

from __future__ import annotations

from pathlib import Path

from fastapi import FastAPI, File, Form, HTTPException, UploadFile
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles
from PIL import UnidentifiedImageError

from .experiments import RESULTS_DIR, get_overview, get_run_detail, get_summary
from .inference import CLASS_METADATA, get_engine_status, run_prediction

BASE_DIR = Path(__file__).resolve().parent.parent
STATIC_DIR = BASE_DIR / "static"
MAX_UPLOAD_BYTES = 10 * 1024 * 1024  # 10 MB safety cap against OOM

app = FastAPI(
    title="DermaScan AI — HAM10000 Skin Lesion Classification",
    description=(
        "Implementasi Web Final Project Pembelajaran Mesin UMM: Klasifikasi 7 Kelas Lesi Kulit "
        "HAM10000 dengan EfficientNet-B0, ConvNeXt-Tiny, Soft Attention, DullRazor + CLAHE, dan Grad-CAM."
    ),
    version="1.0.0",
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_methods=["*"],
    allow_headers=["*"],
)

if STATIC_DIR.exists():
    app.mount("/static", StaticFiles(directory=str(STATIC_DIR)), name="static")

if RESULTS_DIR.exists():
    app.mount("/results-assets", StaticFiles(directory=str(RESULTS_DIR)), name="results-assets")


@app.get("/", include_in_schema=False)
async def root():
    index_path = STATIC_DIR / "index.html"
    if not index_path.exists():
        raise HTTPException(status_code=404, detail="Frontend index.html not found.")
    return FileResponse(str(index_path))


@app.get("/api/status")
async def api_status():
    return get_engine_status()


@app.get("/api/classes")
async def api_classes():
    return {"classes": list(CLASS_METADATA.values())}


@app.get("/api/overview")
async def api_overview():
    return get_overview()


@app.get("/api/experiments")
async def api_experiments():
    return {"runs": get_summary()}


@app.get("/api/experiments/{run_id}")
async def api_experiment_detail(run_id: str):
    try:
        return get_run_detail(run_id)
    except FileNotFoundError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc


@app.post("/api/predict")
async def api_predict(
    file: UploadFile = File(...),
    model_id: str = Form("s2_m3"),
    apply_preprocessing: bool = Form(False),
    melanoma_threshold: float = Form(0.35),
):
    if not file.content_type or not file.content_type.startswith("image/"):
        raise HTTPException(status_code=400, detail="File harus berupa citra (JPG/PNG/WEBP).")
    image_bytes = await file.read(MAX_UPLOAD_BYTES + 1)
    if not image_bytes:
        raise HTTPException(status_code=400, detail="File gambar kosong.")
    if len(image_bytes) > MAX_UPLOAD_BYTES:
        raise HTTPException(status_code=413, detail="Ukuran file melebihi batas maksimal 10 MB.")
    try:
        return run_prediction(
            image_bytes=image_bytes,
            model_id=model_id,
            apply_preprocessing=apply_preprocessing,
            melanoma_threshold=max(0.05, min(0.95, float(melanoma_threshold))),
        )
    except UnidentifiedImageError as exc:
        raise HTTPException(status_code=400, detail="Format file gambar tidak valid atau rusak.") from exc
    except Exception as exc:
        raise HTTPException(status_code=500, detail=f"Gagal memproses citra: {exc}") from exc
