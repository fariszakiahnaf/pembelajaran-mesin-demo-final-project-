"""
Exact PyTorch model architectures matching FinalProject_HAM10000_v3.ipynb 1-to-1
so checkpoints saved by the notebook (best_model_s2_m3.pt & weights/*.pt)
load with strict=True and zero state_dict key mismatches.
"""

from __future__ import annotations

from typing import Optional, Tuple
import numpy as np

try:
    import torch
    import torch.nn as nn
    import torch.nn.functional as F
    import timm

    TORCH_AVAILABLE = True
except ImportError:
    TORCH_AVAILABLE = False
    torch = None  # type: ignore
    nn = None  # type: ignore
    F = None  # type: ignore
    timm = None  # type: ignore


NUM_CLASSES = 7
CLASS_NAMES = ["akiec", "bcc", "bkl", "df", "mel", "nv", "vasc"]


if TORCH_AVAILABLE:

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

        def forward(self, f: torch.Tensor) -> Tuple[torch.Tensor, torch.Tensor]:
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
            C = self.backbone.num_features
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
            self.fmap: Optional[torch.Tensor] = None
            self.amap: Optional[torch.Tensor] = None

        def forward(self, x: torch.Tensor) -> torch.Tensor:
            f = self.backbone.forward_features(x)  # B, C, 7, 7
            self.fmap = f
            if self.att is not None:
                fa, self.amap = self.att(f)
                f = torch.cat([f, fa], 1)
            return self.head(f.mean((2, 3)))

    def build_model(model_arch: str, pretrained: bool = False) -> nn.Module:
        """Factory for Model 1 (m1), Model 2 (m2), and Model 3 (m3)."""
        arch = model_arch.lower()
        if arch in ("m1", "model1", "efficientnet_b0"):
            return Net("m1", pretrained=pretrained)
        if arch in ("m2", "model2", "efficientnet_b0_sa"):
            return Net("m2", pretrained=pretrained)
        if arch in ("m3", "model3", "convnext_tiny_sa"):
            return Net("m3", pretrained=pretrained)
        raise ValueError(f"Unknown model architecture: {model_arch}")

    def compute_gradcam(
        model: Net, input_tensor: torch.Tensor, target_class: int
    ) -> Tuple[np.ndarray, np.ndarray]:
        """
        Exact Grad-CAM implementation matching FinalProject_HAM10000_v3.ipynb:
        uses model.fmap.retain_grad() and returns (normalized_cam_2d, softmax_probs_1d).
        """
        model.eval()
        x = input_tensor.detach().clone().requires_grad_(True)
        out = model(x)
        f = model.fmap
        assert f is not None
        f.retain_grad()
        model.zero_grad(set_to_none=True)
        out[0, target_class].backward()
        w = f.grad.mean((2, 3), keepdim=True)
        cam = F.relu((w * f).sum(1)).squeeze().detach().cpu().numpy()
        cam = cam / (cam.max() + 1e-8)
        probs = out.softmax(1)[0].detach().cpu().numpy()
        return cam, probs

else:

    def build_model(model_arch: str, pretrained: bool = False):  # type: ignore
        raise RuntimeError(
            "PyTorch & timm are not installed. Run: pip install -r requirements-ml.txt"
        )

    def compute_gradcam(model, input_tensor, target_class: int):  # type: ignore
        raise RuntimeError("PyTorch is required for Grad-CAM computation.")
