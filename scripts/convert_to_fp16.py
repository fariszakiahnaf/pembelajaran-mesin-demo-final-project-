"""
Convert a trained HAM10000 PyTorch checkpoint (FP32 ~112 MB) into a compact
FP16 inference-only state_dict (~56 MB) without removing a single parameter.

Verifies strict=True compatibility against Net(arch) in app/models.py.

Usage:
    python scripts/convert_to_fp16.py weights/best_model_s2_m3.pt weights/s2_m3.pt m3
"""

from __future__ import annotations

import sys
from pathlib import Path
from typing import Any, Dict

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

try:
    import torch
except ImportError:
    torch = None  # type: ignore[assignment]

from app.models import build_model  # noqa: E402


def convert_checkpoint(src_path: Path, dst_path: Path, arch: str = "m3") -> None:
    if torch is None:
        raise RuntimeError("PyTorch belum terpasang di environment Python ini.")
    if not src_path.exists():
        raise FileNotFoundError(f"Checkpoint tidak ditemukan: {src_path}")

    try:
        ckpt: Any = torch.load(src_path, map_location="cpu", weights_only=True)
    except Exception:
        ckpt = torch.load(src_path, map_location="cpu", weights_only=False)

    state_dict: Dict[str, Any] = (
        ckpt.get("model_state_dict", ckpt.get("state_dict", ckpt)) if isinstance(ckpt, dict) else ckpt
    )

    # Verify exact architecture match before saving
    model = build_model(arch, pretrained=False)
    model.load_state_dict(state_dict, strict=True)
    n_params = sum(p.numel() for p in model.parameters())

    fp16_sd = {
        k: (v.half() if torch.is_tensor(v) and v.is_floating_point() else v)
        for k, v in model.state_dict().items()
    }
    dst_path.parent.mkdir(parents=True, exist_ok=True)
    torch.save(fp16_sd, dst_path)

    # Re-verify loading FP16 state_dict back into float32 model
    verify_model = build_model(arch, pretrained=False)
    verify_model.load_state_dict(torch.load(dst_path, map_location="cpu", weights_only=True), strict=True)
    verify_model.float().eval()

    src_mb = src_path.stat().st_size / (1024 * 1024)
    dst_mb = dst_path.stat().st_size / (1024 * 1024)
    print(f"OK! Parameter utuh: {n_params:,} ({arch})")
    print(f"Ukuran file: {src_mb:.2f} MB -> {dst_mb:.2f} MB (FP16) disimpan ke {dst_path}")


if __name__ == "__main__":
    if len(sys.argv) < 3:
        print("Usage: python scripts/convert_to_fp16.py <input.pt> <output.pt> [m1|m2|m3]")
        sys.exit(1)
    convert_checkpoint(Path(sys.argv[1]), Path(sys.argv[2]), sys.argv[3] if len(sys.argv) > 3 else "m3")
