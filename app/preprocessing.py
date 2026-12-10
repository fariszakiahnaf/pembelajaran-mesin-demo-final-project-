"""
Dermoscopy image preprocessing pipeline matching Scenario 3 of the paper:
1. Hair Removal (DullRazor-style):
   - Grayscale conversion
   - Morphological black-hat transform with 17x17 structuring element
   - Binary thresholding (threshold = 10)
   - Telea inpainting (radius = 3)
2. CLAHE (Contrast Limited Adaptive Histogram Equalization):
   - Applied on the L channel in CIE LAB color space
   - clipLimit = 2.0, tileGridSize = (8, 8)

Includes a clean NumPy/PIL fallback if OpenCV (cv2) is not installed.
"""

from __future__ import annotations

from typing import Dict, Any
import numpy as np
from PIL import Image, ImageOps, ImageFilter

try:
    import cv2

    CV2_AVAILABLE = True
except ImportError:
    CV2_AVAILABLE = False
    cv2 = None  # type: ignore


def dullrazor_hair_removal(rgb: np.ndarray) -> tuple[np.ndarray, np.ndarray, float]:
    """
    Remove dark hair artifacts using morphological black-hat + Telea inpainting.
    Returns (cleaned_rgb, hair_mask_uint8, hair_coverage_pct).
    """
    if CV2_AVAILABLE and cv2 is not None:
        bgr = cv2.cvtColor(rgb, cv2.COLOR_RGB2BGR)
        gray = cv2.cvtColor(bgr, cv2.COLOR_BGR2GRAY)
        kernel = cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (17, 17))
        blackhat = cv2.morphologyEx(gray, cv2.MORPH_BLACKHAT, kernel)
        _, mask = cv2.threshold(blackhat, 10, 255, cv2.THRESH_BINARY)
        inpainted_bgr = cv2.inpaint(bgr, mask, inpaintRadius=3, flags=cv2.INPAINT_TELEA)
        cleaned_rgb = cv2.cvtColor(inpainted_bgr, cv2.COLOR_BGR2RGB)
        hair_pct = float((mask > 0).mean() * 100.0)
        return cleaned_rgb, mask, hair_pct

    # Pure PIL/NumPy fallback when OpenCV is unavailable
    pil_gray = Image.fromarray(rgb).convert("L")
    blurred = pil_gray.filter(ImageFilter.MedianFilter(size=9))
    diff = np.clip(np.asarray(blurred, dtype=np.int16) - np.asarray(pil_gray, dtype=np.int16), 0, 255)
    mask = ((diff > 18).astype(np.uint8)) * 255
    smoothed = np.asarray(Image.fromarray(rgb).filter(ImageFilter.MedianFilter(size=5)))
    cleaned_rgb = rgb.copy()
    cleaned_rgb[mask > 0] = smoothed[mask > 0]
    hair_pct = float((mask > 0).mean() * 100.0)
    return cleaned_rgb, mask, hair_pct


def apply_clahe_lab(rgb: np.ndarray, clip_limit: float = 2.0, tile_size: int = 8) -> np.ndarray:
    """Apply CLAHE on the L channel of LAB color space to enhance local contrast."""
    if CV2_AVAILABLE and cv2 is not None:
        bgr = cv2.cvtColor(rgb, cv2.COLOR_RGB2BGR)
        lab = cv2.cvtColor(bgr, cv2.COLOR_BGR2LAB)
        l_ch, a_ch, b_ch = cv2.split(lab)
        clahe = cv2.createCLAHE(clipLimit=clip_limit, tileGridSize=(tile_size, tile_size))
        l_eq = clahe.apply(l_ch)
        merged = cv2.merge((l_eq, a_ch, b_ch))
        out_bgr = cv2.cvtColor(merged, cv2.COLOR_LAB2BGR)
        return cv2.cvtColor(out_bgr, cv2.COLOR_BGR2RGB)

    # Pure PIL fallback
    pil_img = Image.fromarray(rgb)
    return np.asarray(ImageOps.autocontrast(pil_img, cutoff=1))


def preprocess_dermoscopy(pil_img: Image.Image) -> Dict[str, Any]:
    """Run full Scenario 3 preprocessing (DullRazor + CLAHE) and return intermediate stages."""
    rgb = np.asarray(pil_img.convert("RGB"))
    hair_removed, hair_mask, hair_pct = dullrazor_hair_removal(rgb)
    clahe_rgb = apply_clahe_lab(hair_removed, clip_limit=2.0, tile_size=8)
    return {
        "original": rgb,
        "hair_mask": hair_mask,
        "hair_removed": hair_removed,
        "preprocessed": clahe_rgb,
        "hair_coverage_pct": round(hair_pct, 2),
        "backend": "OpenCV (DullRazor 17x17 Telea + LAB CLAHE 2.0/8x8)" if CV2_AVAILABLE else "PIL/NumPy Fallback",
    }
