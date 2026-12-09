"""
Loader for the 9 HAM10000 experiment results extracted from results.zip,
plus paper metadata (SOTA comparison & paired lesion-level bootstrap ablation).
"""

from __future__ import annotations

import csv
import json
import re
from pathlib import Path
from typing import Any, Dict, List

RESULTS_DIR = Path(__file__).resolve().parent.parent / "results"
_VALID_RUN_RE = re.compile(r"^s[1-3]_m[1-3]$")

SOTA_COMPARISON: List[Dict[str, Any]] = [
    {
        "model": "EfficientNet-B0 + MC Dropout (Randhawa et al., 2026) — Ref. Utama",
        "split": "Tingkat lesi 70/15/15",
        "accuracy": None,
        "macro_f1": 0.7308,
        "macro_auc": 0.9404,
        "mel_recall": 80.8,
        "is_ours": False,
        "note": "Protokol setara (acuan utama)",
    },
    {
        "model": "EfficientNetB4 + Soft Attention (Khalid et al., 2026) — Ref. Kedua",
        "split": "Tidak dirinci",
        "accuracy": 93.09,
        "macro_f1": 0.8352,
        "macro_auc": 0.9901,
        "mel_recall": 77.1,
        "is_ours": False,
        "note": "Indikatif (split tidak dirinci)",
    },
    {
        "model": "U-Net + EfficientNet-B0 (Fiaz et al., 2025)",
        "split": "60/20/20 (image-level)",
        "accuracy": 85.57,
        "macro_f1": 0.6980,
        "macro_auc": 0.9350,
        "mel_recall": 63.2,
        "is_ours": False,
        "note": "Indikatif (bukan tingkat lesi)",
    },
    {
        "model": "Model 1, S2 — EfficientNet-B0 (Baseline, Kami)",
        "split": "Tingkat lesi 70/15/15",
        "accuracy": 80.69,
        "macro_f1": 0.7119,
        "macro_auc": 0.9570,
        "mel_recall": 66.5,
        "is_ours": True,
        "note": "Baseline augmentasi",
    },
    {
        "model": "Proposed: Model 3, S2 — ConvNeXt-Tiny + Soft Attention (Kami)",
        "split": "Tingkat lesi 70/15/15",
        "accuracy": 82.62,
        "macro_f1": 0.7179,
        "macro_auc": 0.9591,
        "mel_recall": 61.7,
        "is_ours": True,
        "is_proposed": True,
        "note": "Dipilih berdasarkan Val Macro-F1 tertinggi (0.7358)",
    },
    {
        "model": "Model 3, S3 — ConvNeXt-Tiny + Soft Attention + Preproc (Kami)",
        "split": "Tingkat lesi 70/15/15",
        "accuracy": 81.29,
        "macro_f1": 0.7343,
        "macro_auc": 0.9268,
        "mel_recall": 59.9,
        "is_ours": True,
        "note": "Test Macro-F1 tertinggi, namun peringkat 3 di validasi",
    },
]

BOOTSTRAP_ABLATION: List[Dict[str, Any]] = [
    {"factor": "Soft Attention (M2 vs M1)", "context": "Skenario 1", "delta": -0.0257, "ci_low": -0.0646, "ci_high": 0.0130, "significant": False},
    {"factor": "Soft Attention (M2 vs M1)", "context": "Skenario 2", "delta": -0.0042, "ci_low": -0.0500, "ci_high": 0.0405, "significant": False},
    {"factor": "Soft Attention (M2 vs M1)", "context": "Skenario 3", "delta": -0.0235, "ci_low": -0.0736, "ci_high": 0.0195, "significant": False},
    {"factor": "Backbone (M3 vs M2)", "context": "Skenario 1", "delta": 0.0810, "ci_low": 0.0150, "ci_high": 0.1509, "significant": True},
    {"factor": "Backbone (M3 vs M2)", "context": "Skenario 2", "delta": 0.0102, "ci_low": -0.0475, "ci_high": 0.0718, "significant": False},
    {"factor": "Backbone (M3 vs M2)", "context": "Skenario 3", "delta": 0.0932, "ci_low": 0.0329, "ci_high": 0.1608, "significant": True},
    {"factor": "Augmentasi (S2 vs S1)", "context": "Model 1", "delta": 0.0613, "ci_low": 0.0087, "ci_high": 0.1143, "significant": True},
    {"factor": "Augmentasi (S2 vs S1)", "context": "Model 2", "delta": 0.0828, "ci_low": 0.0232, "ci_high": 0.1400, "significant": True},
    {"factor": "Augmentasi (S2 vs S1)", "context": "Model 3", "delta": 0.0120, "ci_low": -0.0539, "ci_high": 0.0759, "significant": False},
    {"factor": "Preprocessing (S3 vs S2)", "context": "Model 1", "delta": -0.0473, "ci_low": -0.1021, "ci_high": 0.0097, "significant": False},
    {"factor": "Preprocessing (S3 vs S2)", "context": "Model 2", "delta": -0.0666, "ci_low": -0.1166, "ci_high": -0.0193, "significant": True},
    {"factor": "Preprocessing (S3 vs S2)", "context": "Model 3", "delta": 0.0164, "ci_low": -0.0346, "ci_high": 0.0726, "significant": False},
]


def _read_csv_dicts(path: Path) -> List[Dict[str, Any]]:
    if not path.exists():
        return []
    rows = []
    with path.open("r", encoding="utf-8", newline="") as f:
        reader = csv.DictReader(f)
        for row in reader:
            parsed: Dict[str, Any] = {}
            for k, v in row.items():
                if v is None:
                    parsed[k] = None
                    continue
                try:
                    if "." in v or "e" in v.lower():
                        parsed[k] = float(v)
                    else:
                        parsed[k] = int(v)
                except ValueError:
                    parsed[k] = v
            rows.append(parsed)
    return rows


def get_overview() -> Dict[str, Any]:
    env = {}
    env_path = RESULTS_DIR / "environment.json"
    if env_path.exists():
        env = json.loads(env_path.read_text(encoding="utf-8"))

    best_run = "s2_m3"
    best_path = RESULTS_DIR / "best_run.json"
    if best_path.exists():
        best_run = json.loads(best_path.read_text(encoding="utf-8")).get("best_run_by_val_macro_f1", "s2_m3")

    split_dist = _read_csv_dicts(RESULTS_DIR / "distribusi_split.csv")
    return {
        "environment": env,
        "best_run": best_run,
        "split_distribution": split_dist,
        "sota_comparison": SOTA_COMPARISON,
        "bootstrap_ablation": BOOTSTRAP_ABLATION,
        "assets": {
            "contoh_dataset": "/results-assets/contoh_dataset.png",
            "gradcam_best": "/results-assets/gradcam_s2_m3.png",
        },
    }


def get_summary() -> List[Dict[str, Any]]:
    return _read_csv_dicts(RESULTS_DIR / "summary.csv")


def get_run_detail(run_id: str) -> Dict[str, Any]:
    if not _VALID_RUN_RE.match(run_id or ""):
        raise FileNotFoundError(f"Experiment run '{run_id}' not found.")
    run_dir = (RESULTS_DIR / run_id).resolve()
    if RESULTS_DIR.resolve() not in run_dir.parents or not run_dir.is_dir():
        raise FileNotFoundError(f"Experiment run '{run_id}' not found.")

    metrics = json.loads((run_dir / "metrics.json").read_text(encoding="utf-8"))
    per_class = _read_csv_dicts(run_dir / "per_class.csv")
    history = _read_csv_dicts(run_dir / "history.csv")

    # Parse confusion matrix CSV
    cm_labels: List[str] = []
    cm_matrix: List[List[int]] = []
    cm_path = run_dir / "confusion_matrix.csv"
    if cm_path.exists():
        with cm_path.open("r", encoding="utf-8", newline="") as f:
            reader = list(csv.reader(f))
            if reader:
                cm_labels = reader[0][1:]
                for row in reader[1:]:
                    cm_matrix.append([int(x) for x in row[1:]])

    return {
        "run_id": run_id,
        "metrics": metrics,
        "per_class": per_class,
        "confusion_matrix": {"labels": cm_labels, "matrix": cm_matrix},
        "history": history,
        "assets": {
            "curves": f"/results-assets/{run_id}/curves.png",
            "confusion_matrix": f"/results-assets/{run_id}/confusion_matrix.png",
            "roc": f"/results-assets/{run_id}/roc.png",
        },
    }
