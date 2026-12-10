"""
Exact PyTorch model architectures matching FinalProject_HAM10000_v3.ipynb 1-to-1
so checkpoints saved by the notebook (best_model_s2_m3.pt & weights/*.pt)
load with strict=True and zero state_dict key mismatches.
"""

from __future__ import annotations

from typing import Any, Optional, Tuple
import numpy as np

try:
    import torch
    import torch.nn as nn
    import torch.nn.functional as F
    import timm

    TORCH_AVAILABLE = True
except ImportError:
    TORCH_AVAILABLE = False
    torch = None  # type: ignore[assignment]
    nn = None  # type: ignore[assignment]
    F = None  # type: ignore[assignment]
    timm = None  # type: ignore[assignment]


NUM_CLASSES = 7
CLASS_NAMES = ["akiec", "bcc", "bkl", "df", "mel", "nv", "vasc"]
_NET_CLS: Optional[Any] = None


if TORCH_AVAILABLE and torch is not None and nn is not None and timm is not None:

    class SoftAttention(nn.Module):
        """
        Exact Soft Attention block from FinalProject_HAM10000_v3.ipynb:
        Conv3D -> K attention maps -> spatial softmax -> sum & normalize -> scale by gamma.
        """

        def __init__(self, ch: int, heads: int = 16):
            super().__init__()
            self.heads = heads
            self.conv3d = nn.Conv3d(1, heads, kernel_size=(ch, 3, 3), padding=(0, 1, 1))
            self.gamma = nn.Parameter(torch.ones(1))

        def forward(self, f: Any) -> Tuple[Any, Any]:
            B, C, H, W = f.shape
            a = self.conv3d(f.unsqueeze(1)).squeeze(2)  # B, K, H, W
            a = a.flatten(2).softmax(-1).view(B, self.heads, H, W)
            amap = a.sum(1, keepdim=True) * (H * W / self.heads)
            return self.gamma * f * amap, amap

    class Net(nn.Module):
        """
        Exact Net(kind) architecture from FinalProject_HAM10000_v3.ipynb:
        - m1: EfficientNet-B0 + Dropout(0.3) + Linear(C, 7)
        - m2: EfficientNet-B0 + SoftAttention(C, 16) + Dropout(0.4) + Linear(2C, 256) + ReLU + Linear(256, 7)
        - m3: ConvNeXt-Tiny + SoftAttention(C, 16) + LayerNorm(2C) + Dropout(0.4) + Linear(2C, 7)
        """

        def __init__(self, kind: str, pretrained: bool = False):
            super().__init__()
            self.kind = kind
            name = "convnext_tiny" if kind == "m3" else "efficientnet_b0"
            self.backbone = timm.create_model(name, pretrained=pretrained, num_classes=0)
            C = int(self.backbone.num_features)
            self.att = SoftAttention(C, 16) if kind in ("m2", "m3") else None
            if kind == "m1":
                self.head = nn.Sequential(nn.Dropout(0.3), nn.Linear(C, NUM_CLASSES))
            elif kind == "m2":
                self.head = nn.Sequential(
                    nn.Dropout(0.4),
                    nn.Linear(2 * C, 256),
                    nn.ReLU(inplace=True),
                    nn.Linear(256, NUM_CLASSES),
                )
            else:
                self.head = nn.Sequential(
                    nn.LayerNorm(2 * C),
                    nn.Dropout(0.4),
                    nn.Linear(2 * C, NUM_CLASSES),
                )
            self.fmap: Optional[Any] = None
            self.amap: Optional[Any] = None

        def forward(self, x: Any) -> Any:
            f = self.backbone.forward_features(x)  # B, C, 7, 7
            self.fmap = f
            if self.att is not None:
                fa, self.amap = self.att(f)
                f = torch.cat([f, fa], 1)
            return self.head(f.mean((2, 3)))

    _NET_CLS = Net


def build_model(model_arch: str, pretrained: bool = False) -> Any:
    """Factory for Model 1 (m1), Model 2 (m2), and Model 3 (m3)."""
    if not TORCH_AVAILABLE or _NET_CLS is None:
        raise RuntimeError(
            "PyTorch & timm are not installed. Run: pip install -r requirements-ml.txt"
        )
    arch = model_arch.lower()
    if arch in ("m1", "model1", "efficientnet_b0"):
        return _NET_CLS("m1", pretrained=pretrained)
    if arch in ("m2", "model2", "efficientnet_b0_sa"):
        return _NET_CLS("m2", pretrained=pretrained)
    if arch in ("m3", "model3", "convnext_tiny_sa"):
        return _NET_CLS("m3", pretrained=pretrained)
    raise ValueError(f"Unknown model architecture: {model_arch}")


def compute_gradcam(
    model: Any, input_tensor: Any, target_class: Optional[int] = None
) -> Tuple[np.ndarray, np.ndarray]:
    """
    Exact Grad-CAM implementation matching FinalProject_HAM10000_v3.ipynb,
    optimized for CPU/Cloud RAM: runs backbone under torch.no_grad() and
    differentiates only from feature map `f` (7x7xC) through SoftAttention + head.
    Returns (normalized_cam_2d, softmax_probs_1d).
    """
    if not TORCH_AVAILABLE or torch is None or F is None:
        raise RuntimeError("PyTorch is required for Grad-CAM computation.")
    model.eval()
    with torch.no_grad():
        f_raw = model.backbone.forward_features(input_tensor)

    with torch.enable_grad():
        f = f_raw.detach().requires_grad_(True)
        model.fmap = f
        feat = f
        if getattr(model, "att", None) is not None:
            fa, model.amap = model.att(f)
            feat = torch.cat([f, fa], 1)
        out = model.head(feat.mean((2, 3)))
        probs_tensor = out.softmax(1)[0].detach()
        cls_idx = int(probs_tensor.argmax().item()) if target_class is None else int(target_class)
        grad = torch.autograd.grad(out[0, cls_idx], f, retain_graph=False)[0]
        w = grad.mean((2, 3), keepdim=True)
        cam = F.relu((w * f).sum(1)).squeeze().detach().cpu().numpy()
        cam = cam / (cam.max() + 1e-8)
        probs = probs_tensor.cpu().numpy()
    return cam, probs
