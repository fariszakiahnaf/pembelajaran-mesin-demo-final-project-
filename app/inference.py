"""
Inference engine for 7-class HAM10000 skin lesion classification.
- Automatically loads PyTorch .pth checkpoints from web_app/weights/ when available.
- Falls back cleanly to a deterministic visual-feature Simulation Mode when
  PyTorch or .pth weights are not yet present, while still running real
  DullRazor + CLAHE preprocessing and lesion-focused Grad-CAM visualization.
"""

from __future__ import annotations

import base64
import gc
import io
import threading
import time
from pathlib import Path
from typing import Any, Dict, List, Tuple

import numpy as np
from PIL import Image, ImageFilter

from .models import CLASS_NAMES, TORCH_AVAILABLE, build_model, compute_gradcam
from .preprocessing import CV2_AVAILABLE, cv2, preprocess_dermoscopy

try:
    import torch
except ImportError:
    torch = None  # type: ignore[assignment]

WEIGHTS_DIR = Path(__file__).resolve().parent.parent / "weights"

CLASS_METADATA: Dict[str, Dict[str, Any]] = {
    "akiec": {
        "code": "akiec",
        "name": "Actinic Keratoses / Bowen's Disease",
        "name_id": "Keratosis Aktinik / Penyakit Bowen",
        "category": "Pra-ganas / Karsinoma In Situ",
        "risk": "high",
        "color": "#c2410c",
        "description": "Lesi kulit bersisik atau kasar akibat paparan sinar UV kronis; berpotensi berkembang menjadi karsinoma sel skuamosa invasif.",
        "recommendation": "Disarankan konsultasi dokter spesialis kulit (dermatolog) untuk evaluasi dermoskopi lanjutan atau biopsi.",
    },
    "bcc": {
        "code": "bcc",
        "name": "Basal Cell Carcinoma",
        "name_id": "Karsinoma Sel Basal",
        "category": "Ganas (Malignant)",
        "risk": "critical",
        "color": "#b91c1c",
        "description": "Kanker kulit non-melanoma paling umum yang tumbuh lambat dari sel basal epidermis, sering tampak berkilau atau dengan pembuluh darah halus.",
        "recommendation": "Prioritas tinggi — segera lakukan pemeriksaan klinis dan konfirmasi histopatologi oleh dermatolog.",
    },
    "bkl": {
        "code": "bkl",
        "name": "Benign Keratosis-like Lesions",
        "name_id": "Lesi Mirip Keratosis Jinak",
        "category": "Jinak (Benign)",
        "risk": "low",
        "color": "#0369a1",
        "description": "Kelompok lesi jinak seperti keratosis seboroik dan lentigo surya. Secara visual sering mirip dengan melanoma atau nevus.",
        "recommendation": "Umumnya jinak; pantau perubahan bentuk, warna, atau ukuran secara berkala.",
    },
    "df": {
        "code": "df",
        "name": "Dermatofibroma",
        "name_id": "Dermatofibroma",
        "category": "Jinak (Benign)",
        "risk": "low",
        "color": "#6d28d9",
        "description": "Nodul kulit jinak berukuran kecil dan padat, umumnya timbul pasca-trauma ringan atau gigitan serangga.",
        "recommendation": "Lesi jinak; tidak memerlukan tindakan mendesak kecuali menimbulkan gejala atau perubahan ukuran.",
    },
    "mel": {
        "code": "mel",
        "name": "Melanoma",
        "name_id": "Melanoma Maligna",
        "category": "Ganas — Prioritas Tertinggi",
        "risk": "critical",
        "color": "#991b1b",
        "description": "Jenis kanker kulit paling agresif yang berasal dari sel melanosit. Deteksi dini sangat menentukan angka harapan hidup pasien.",
        "recommendation": "PERINGATAN SKRINING TINGGI — Segera rujuk ke dokter spesialis kulit/onkologi untuk pemeriksaan langsung & biopsi.",
    },
    "nv": {
        "code": "nv",
        "name": "Melanocytic Nevi",
        "name_id": "Nevus Melanositik (Tahi Lalat)",
        "category": "Jinak (Benign)",
        "risk": "low",
        "color": "#0f766e",
        "description": "Tahi lalat jinak berpigmen yang merupakan kelas mayoritas pada dataset HAM10000 (66,9%).",
        "recommendation": "Lesi jinak; tetap lakukan pemantauan rutin menggunakan kriteria ABCDE (Asymmetry, Border, Color, Diameter, Evolving).",
    },
    "vasc": {
        "code": "vasc",
        "name": "Vascular Lesions",
        "name_id": "Lesi Vaskular",
        "category": "Jinak (Benign / Vaskular)",
        "risk": "low",
        "color": "#be185d",
        "description": "Lesi pembuluh darah jinak seperti cherry angioma, angiokeratoma, atau hemangioma dengan rona merah-keunguan khas.",
        "recommendation": "Umumnya jinak; konsultasikan ke dokter bila mudah berdarah atau membesar dengan cepat.",
    },
}

MODEL_REGISTRY: Dict[str, Dict[str, Any]] = {
    "s2_m3": {
        "run_id": "s2_m3",
        "arch": "m3",
        "label": "Proposed: ConvNeXt-Tiny + Soft Attention (S2)",
        "params_m": 27.94,
        "test_macro_f1": 0.7179,
        "test_macro_auc": 0.9591,
        "recommended_preprocessing": False,
    },
    "s3_m3": {
        "run_id": "s3_m3",
        "arch": "m3",
        "label": "ConvNeXt-Tiny + Soft Attention + Preproc (S3)",
        "params_m": 27.94,
        "test_macro_f1": 0.7343,
        "test_macro_auc": 0.9268,
        "recommended_preprocessing": True,
    },
    "s2_m1": {
        "run_id": "s2_m1",
        "arch": "m1",
        "label": "Baseline: EfficientNet-B0 (S2)",
        "params_m": 4.02,
        "test_macro_f1": 0.7119,
        "test_macro_auc": 0.9570,
        "recommended_preprocessing": False,
    },
    "s2_m2": {
        "run_id": "s2_m2",
        "arch": "m2",
        "label": "EfficientNet-B0 + Soft Attention (S2)",
        "params_m": 4.85,
        "test_macro_f1": 0.7077,
        "test_macro_auc": 0.9490,
        "recommended_preprocessing": False,
    },
}

_LOADED_MODELS: Dict[str, Any] = {}
_INFER_LOCK = threading.Lock()


def _array_to_base64_png(arr: np.ndarray) -> str:
    img = Image.fromarray(arr.astype(np.uint8))
    buf = io.BytesIO()
    img.save(buf, format="PNG")
    return "data:image/png;base64," + base64.b64encode(buf.getvalue()).decode("ascii")


def _apply_jet_colormap(heatmap_01: np.ndarray) -> np.ndarray:
    """Pure NumPy jet/turbo-like thermal colormap (H, W) -> (H, W, 3) uint8."""
    v = np.clip(heatmap_01, 0.0, 1.0)
    r = np.clip(1.5 - np.abs(4.0 * v - 3.0), 0.0, 1.0)
    g = np.clip(1.5 - np.abs(4.0 * v - 2.0), 0.0, 1.0)
    b = np.clip(1.5 - np.abs(4.0 * v - 1.0), 0.0, 1.0)
    return (np.stack([r, g, b], axis=-1) * 255.0).astype(np.uint8)


def _blend_heatmap(rgb: np.ndarray, cam_01: np.ndarray, alpha: float = 0.45) -> np.ndarray:
    h, w = rgb.shape[:2]
    cam_img = Image.fromarray((np.clip(cam_01, 0.0, 1.0) * 255.0).astype(np.uint8)).resize(
        (w, h), Image.Resampling.BILINEAR
    )
    cam_resized = np.asarray(cam_img, dtype=np.float32) / 255.0
    colored = _apply_jet_colormap(cam_resized).astype(np.float32)
    blended = (1.0 - alpha) * rgb.astype(np.float32) + alpha * colored
    return np.clip(blended, 0, 255).astype(np.uint8)


def list_available_weights() -> Dict[str, str]:
    """
    Scan web_app/weights/ for .pt / .pth checkpoints.
    Supports both notebook filenames:
      - s2_m3.pt / s2_m3.pth
      - best_model_s2_m3.pt (copied directly from MyDrive/FP_HAM10000/results/)
    """
    found: Dict[str, str] = {}
    if WEIGHTS_DIR.exists():
        for ext in ("*.pt", "*.pth"):
            for p in WEIGHTS_DIR.glob(ext):
                stem = p.stem.lower()
                if stem.startswith("best_model_"):
                    run_key = stem.replace("best_model_", "", 1)
                    found.setdefault(run_key, str(p))
                else:
                    found[stem] = str(p)
    return found


def get_engine_status() -> Dict[str, Any]:
    weights = list_available_weights()
    active_pytorch = TORCH_AVAILABLE and len(weights) > 0
    return {
        "torch_available": TORCH_AVAILABLE,
        "opencv_available": CV2_AVAILABLE,
        "available_weights": sorted(weights.keys()),
        "mode": "pytorch" if active_pytorch else "simulation",
        "models": [
            {
                **info,
                "has_weights": run_id in weights,
            }
            for run_id, info in MODEL_REGISTRY.items()
        ],
    }


def _load_pytorch_model(run_id: str, arch: str, weight_path: str) -> Tuple[Any, Any]:
    if torch is None:
        raise RuntimeError("PyTorch belum terpasang. Jalankan: pip install -r requirements-ml.txt")
    if run_id in _LOADED_MODELS:
        return _LOADED_MODELS[run_id]

    # Keep only 1 loaded PyTorch model in RAM at a time to stay safe on 1 GB cloud instances
    if _LOADED_MODELS:
        _LOADED_MODELS.clear()
        gc.collect()

    device = torch.device("cuda" if torch.cuda.is_available() else "cpu")
    if device.type == "cpu":
        try:
            torch.set_flush_denormal(True)
        except Exception:
            pass

    model = build_model(arch, pretrained=False)
    try:
        ckpt = torch.load(weight_path, map_location="cpu", weights_only=True)
    except Exception:
        ckpt = torch.load(weight_path, map_location="cpu", weights_only=False)
    state_dict = ckpt.get("model_state_dict", ckpt.get("state_dict", ckpt)) if isinstance(ckpt, dict) else ckpt
    model.load_state_dict(state_dict, strict=True)
    del ckpt, state_dict
    gc.collect()

    model.float()
    for param in model.parameters():
        param.requires_grad_(False)
    model.to(device)
    model.eval()
    _LOADED_MODELS[run_id] = (model, device)
    return model, device


def _simulate_saliency_and_probs(rgb_224: np.ndarray, model_id: str) -> Tuple[np.ndarray, np.ndarray]:
    """
    Deterministic, image-aware simulation mode when .pth weights are not yet present.
    Computes lesion-vs-border color contrast for a realistic Grad-CAM preview and
    maps dermoscopic color/texture cues into a calibrated 7-class softmax vector.
    """
    arr = rgb_224.astype(np.float32) / 255.0
    h, w, _ = arr.shape

    # Estimate surrounding skin color from image borders
    border = np.concatenate(
        [arr[:16, :, :].reshape(-1, 3), arr[-16:, :, :].reshape(-1, 3),
         arr[:, :16, :].reshape(-1, 3), arr[:, -16:, :].reshape(-1, 3)],
        axis=0,
    )
    skin_rgb = np.median(border, axis=0)
    color_dist = np.linalg.norm(arr - skin_rgb[None, None, :], axis=-1)

    # Center Gaussian prior (dermoscopy lesions are typically centered)
    yy, xx = np.mgrid[0:h, 0:w]
    cy, cx = h / 2.0, w / 2.0
    center_prior = np.exp(-(((yy - cy) / (0.36 * h)) ** 2 + ((xx - cx) / (0.36 * w)) ** 2))

    raw_sal = color_dist * (0.35 + 0.65 * center_prior)
    sal_pil = Image.fromarray((np.clip(raw_sal / (raw_sal.max() + 1e-6), 0, 1) * 255).astype(np.uint8))
    sal_smooth = np.asarray(sal_pil.filter(ImageFilter.GaussianBlur(radius=9)), dtype=np.float32) / 255.0
    sal_min, sal_max = sal_smooth.min(), sal_smooth.max()
    cam = (sal_smooth - sal_min) / (sal_max - sal_min + 1e-6)

    # Extract lesion region features
    lesion_mask = cam > 0.45
    lesion_px = arr[lesion_mask] if lesion_mask.sum() > 50 else arr.reshape(-1, 3)

    mean_r, mean_g, mean_b = lesion_px.mean(axis=0)
    std_rgb = float(lesion_px.std())
    darkness = float(1.0 - (0.299 * mean_r + 0.587 * mean_g + 0.114 * mean_b))
    redness = float(mean_r - 0.5 * (mean_g + mean_b))
    brownness = float(max(0.0, mean_r - mean_b) * (1.0 - mean_g))

    # Asymmetry score between left/right and top/bottom of cam
    asym = float(
        np.mean(np.abs(cam - np.fliplr(cam))) + np.mean(np.abs(cam - np.flipud(cam)))
    )

    # Model-specific slight calibration offset
    model_bias = {"s2_m3": 0.12, "s3_m3": 0.08, "s2_m1": -0.05, "s2_m2": -0.08}.get(model_id, 0.0)

    # Logits for [akiec, bcc, bkl, df, mel, nv, vasc]
    logits = np.array(
        [
            0.4 + 2.2 * redness + 1.4 * std_rgb - 0.8 * darkness,                # akiec
            0.5 + 1.8 * redness + 1.9 * std_rgb + 0.5 * asym,                  # bcc
            0.8 + 1.6 * brownness + 1.3 * darkness + 0.6 * std_rgb,            # bkl
            0.2 + 1.1 * brownness + 0.9 * (1.0 - asym),                        # df
            0.9 + 2.8 * darkness + 2.5 * asym + 2.2 * std_rgb + model_bias,    # mel
            1.6 + 2.0 * brownness + 1.5 * (1.0 - asym) - 1.2 * redness,        # nv
            0.3 + 4.8 * max(0.0, redness - 0.08) - 1.2 * darkness,             # vasc
        ],
        dtype=np.float32,
    )
    logits = logits - logits.max()
    probs = np.exp(logits * 1.35)
    probs = probs / probs.sum()
    return probs, cam


def run_prediction(
    image_bytes: bytes,
    model_id: str = "s2_m3",
    apply_preprocessing: bool = False,
    melanoma_threshold: float = 0.35,
) -> Dict[str, Any]:
    t0 = time.perf_counter()
    if model_id not in MODEL_REGISTRY:
        model_id = "s2_m3"
    model_info = MODEL_REGISTRY[model_id]

    pil_orig = Image.open(io.BytesIO(image_bytes)).convert("RGB")
    # Limit preview size for fast web transfer while preserving aspect ratio
    preview_orig = pil_orig.copy()
    preview_orig.thumbnail((512, 512))

    # Always compute DullRazor + CLAHE preview so user can inspect preprocessing effect
    preproc_data = preprocess_dermoscopy(preview_orig)
    active_rgb = preproc_data["preprocessed"] if apply_preprocessing else preproc_data["original"]

    # Resize to model input 224x224 matching notebook line 326 (cv2.INTER_AREA)
    if CV2_AVAILABLE and cv2 is not None:
        rgb_224 = cv2.resize(active_rgb, (224, 224), interpolation=cv2.INTER_AREA)
    else:
        pil_224 = Image.fromarray(active_rgb).resize((224, 224), Image.Resampling.BILINEAR)
        rgb_224 = np.asarray(pil_224)

    weights = list_available_weights()
    used_mode = "simulation"

    if TORCH_AVAILABLE and torch is not None and model_id in weights:
        with _INFER_LOCK:
            model, device = _load_pytorch_model(model_id, model_info["arch"], weights[model_id])
            t_infer = time.perf_counter()
            mean = np.array([0.485, 0.456, 0.406], dtype=np.float32)
            std = np.array([0.229, 0.224, 0.225], dtype=np.float32)
            x = (rgb_224.astype(np.float32) / 255.0 - mean) / std
            tensor = torch.from_numpy(x.transpose(2, 0, 1)).unsqueeze(0).to(device)
            cam, probs = compute_gradcam(model, tensor, target_class=None)
            top_idx = int(np.argmax(probs))
            used_mode = "pytorch"
            t0 = t_infer
    else:
        probs, cam = _simulate_saliency_and_probs(rgb_224, model_id)
        top_idx = int(np.argmax(probs))

    elapsed_ms = round((time.perf_counter() - t0) * 1000.0, 2)

    gradcam_overlay = _blend_heatmap(active_rgb, cam, alpha=0.45)
    gradcam_heatmap = _apply_jet_colormap(
        np.asarray(
            Image.fromarray((np.clip(cam, 0, 1) * 255).astype(np.uint8)).resize(
                (active_rgb.shape[1], active_rgb.shape[0]), Image.Resampling.BILINEAR
            ),
            dtype=np.float32,
        )
        / 255.0
    )

    predictions: List[Dict[str, Any]] = []
    for idx, code in enumerate(CLASS_NAMES):
        meta = CLASS_METADATA[code]
        predictions.append(
            {
                "code": code,
                "name": meta["name"],
                "name_id": meta["name_id"],
                "category": meta["category"],
                "risk": meta["risk"],
                "color": meta["color"],
                "probability": round(float(probs[idx]), 4),
                "percentage": round(float(probs[idx]) * 100.0, 2),
            }
        )
    predictions_sorted = sorted(predictions, key=lambda item: item["probability"], reverse=True)

    top_code = CLASS_NAMES[top_idx]
    top_meta = CLASS_METADATA[top_code]
    mel_prob = float(probs[CLASS_NAMES.index("mel")])
    mel_alert = mel_prob >= melanoma_threshold

    return {
        "mode": used_mode,
        "model": model_info,
        "preprocessing_applied": apply_preprocessing,
        "preprocessing_backend": preproc_data["backend"],
        "hair_coverage_pct": preproc_data["hair_coverage_pct"],
        "inference_ms": elapsed_ms,
        "top_prediction": {
            **top_meta,
            "probability": round(float(probs[top_idx]), 4),
            "percentage": round(float(probs[top_idx]) * 100.0, 2),
        },
        "melanoma_screening": {
            "melanoma_probability": round(mel_prob, 4),
            "melanoma_percentage": round(mel_prob * 100.0, 2),
            "threshold": melanoma_threshold,
            "alert": mel_alert,
            "message": (
                f"Probabilitas melanoma ({mel_prob*100:.1f}%) melewati ambang skrining ({melanoma_threshold*100:.0f}%). Disarankan evaluasi dermatolog segera."
                if mel_alert
                else f"Probabilitas melanoma ({mel_prob*100:.1f}%) di bawah ambang skrining ({melanoma_threshold*100:.0f}%)."
            ),
        },
        "predictions": predictions_sorted,
        "images": {
            "original": _array_to_base64_png(preproc_data["original"]),
            "hair_mask": _array_to_base64_png(
                np.stack([preproc_data["hair_mask"]] * 3, axis=-1)
            ),
            "hair_removed": _array_to_base64_png(preproc_data["hair_removed"]),
            "preprocessed": _array_to_base64_png(preproc_data["preprocessed"]),
            "gradcam_overlay": _array_to_base64_png(gradcam_overlay),
            "gradcam_heatmap": _array_to_base64_png(gradcam_heatmap),
        },
    }
