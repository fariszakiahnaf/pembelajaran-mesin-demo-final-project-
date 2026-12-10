"""
DermaScan AI — Cloud-Safe Streamlit Entrypoint (Streamlit Community Cloud Ready).

Supports two seamless modes (switchable in the sidebar):
1. Interactive Web Studio + Auto Demo (Default):
   Renders 100% of the custom DermaScan web interface (Hero watercolor, 3D Flip
   transitions, Auto Demo 01:45 with Auto-Zoom Focus Camera, interactive Split-Slider,
   and 9-Experiment Dashboard) completely self-contained on Streamlit's single port
   without requiring a separate FastAPI/Uvicorn port.
2. Native Python Backend Mode:
   Native Streamlit widgets wired directly to Python OpenCV (DullRazor 17x17 + CLAHE)
   and optional PyTorch (.pt) inference in app/inference.py.

Run locally or on Streamlit Community Cloud:
    streamlit run streamlit_app.py
"""

from __future__ import annotations

import base64
import io
import json
import re
import sys
from pathlib import Path
from typing import Any, Dict

import pandas as pd
from PIL import Image, UnidentifiedImageError
import streamlit as st
import streamlit.components.v1 as components

BASE_DIR = Path(__file__).resolve().parent
if str(BASE_DIR) not in sys.path:
    sys.path.insert(0, str(BASE_DIR))

from app.experiments import RESULTS_DIR, get_overview, get_run_detail, get_summary  # noqa: E402
from app.inference import CLASS_METADATA, MODEL_REGISTRY, get_engine_status, run_prediction  # noqa: E402

STATIC_DIR = BASE_DIR / "static"
SAMPLE_PATH = STATIC_DIR / "sample-lesion.jpg"
HERO_PATH = STATIC_DIR / "hero-bg.jpg"
MAX_UPLOAD_MB = 10
RUN_IDS = [f"s{s}_m{m}" for s in (1, 2, 3) for m in (1, 2, 3)]

st.set_page_config(
    page_title="DermaScan AI — Klasifikasi 7 Kelas Lesi Kulit HAM10000",
    page_icon="🩺",
    layout="wide",
    initial_sidebar_state="collapsed",
)


# ---------------------------------------------------------------------------
# Asset Compression & Caching Helpers (Low RAM footprint for Streamlit Cloud)
# ---------------------------------------------------------------------------
def _fast_asset_uri(path: Path, compress_large_png: bool = False) -> str:
    """
    Zero-reencode base64 for small assets (< 350 KB) so cold-start takes < 0.3s;
    fast JPEG downscale only for multi-MB overview figures.
    """
    if not path.exists():
        return ""
    raw = path.read_bytes()
    suffix = path.suffix.lower()
    if not compress_large_png or len(raw) < 350 * 1024:
        mime = "image/png" if suffix == ".png" else "image/jpeg"
        return f"data:{mime};base64," + base64.b64encode(raw).decode("ascii")

    with Image.open(io.BytesIO(raw)) as im:
        rgb = im.convert("RGB")
        rgb.thumbnail((1100, 760), Image.Resampling.BILINEAR)
        buf = io.BytesIO()
        rgb.save(buf, format="JPEG", quality=82)
    return "data:image/jpeg;base64," + base64.b64encode(buf.getvalue()).decode("ascii")


@st.cache_data(show_spinner=False)
def build_standalone_studio_html() -> str:
    """
    Bundles static/index.html + styles.css + app.js + all 9 experiment datasets +
    real OpenCV DullRazor/CLAHE sample outputs into a single self-contained HTML
    document in < 0.4s so zero /api/* network calls are needed on Streamlit Cloud.
    """
    html_raw = (STATIC_DIR / "index.html").read_text(encoding="utf-8")
    css_raw = (STATIC_DIR / "styles.css").read_text(encoding="utf-8")
    js_raw = (STATIC_DIR / "app.js").read_text(encoding="utf-8")

    hero_uri = _fast_asset_uri(HERO_PATH, compress_large_png=False)
    sample_uri = _fast_asset_uri(SAMPLE_PATH, compress_large_png=False)

    asset_uris: Dict[str, str] = {
        "/results-assets/contoh_dataset.png": _fast_asset_uri(
            RESULTS_DIR / "contoh_dataset.png", compress_large_png=True
        ),
        "/results-assets/gradcam_s2_m3.png": _fast_asset_uri(
            RESULTS_DIR / "gradcam_s2_m3.png", compress_large_png=True
        ),
    }

    status_data = get_engine_status()
    overview_data = get_overview()
    overview_data["assets"] = {
        "contoh_dataset": asset_uris["/results-assets/contoh_dataset.png"],
        "gradcam_best": asset_uris["/results-assets/gradcam_s2_m3.png"],
    }
    summary_runs = get_summary()

    run_details: Dict[str, Any] = {}
    for rid in RUN_IDS:
        rdir = RESULTS_DIR / rid
        if not rdir.is_dir():
            continue
        det = get_run_detail(rid)
        det["assets"] = {
            "curves": _fast_asset_uri(rdir / "curves.png"),
            "confusion_matrix": _fast_asset_uri(rdir / "confusion_matrix.png"),
            "roc": _fast_asset_uri(rdir / "roc.png"),
        }
        det.pop("history", None)
        run_details[rid] = det

    # Precompute genuine Python OpenCV (DullRazor 17x17 + CLAHE LAB) predictions for all 4 selectable models
    sample_predictions: Dict[str, Any] = {}
    if SAMPLE_PATH.exists():
        s_bytes = SAMPLE_PATH.read_bytes()
        for mid in MODEL_REGISTRY:
            for pre in (False, True):
                key = f"{mid}_{'1' if pre else '0'}"
                sample_predictions[key] = run_prediction(
                    s_bytes, model_id=mid, apply_preprocessing=pre, melanoma_threshold=0.35
                )

    bundle = {
        "status": status_data,
        "overview": overview_data,
        "experiments": {"runs": summary_runs},
        "runDetails": run_details,
        "sampleUri": sample_uri,
        "samplePredictions": sample_predictions,
        "classMeta": CLASS_METADATA,
        "modelRegistry": MODEL_REGISTRY,
    }

    # Replace external asset URLs in CSS and HTML
    if hero_uri:
        css_raw = css_raw.replace('url("/static/hero-bg.jpg")', f'url("{hero_uri}")')
    for rel_url, d_uri in asset_uris.items():
        if d_uri:
            html_raw = html_raw.replace(f'src="{rel_url}"', f'src="{d_uri}"')

    bundle_json = json.dumps(bundle, ensure_ascii=False).replace("</", "<\\/")

    fetch_shim_js = f"""
    <script>
    (function() {{
      const BUNDLE = {bundle_json};
      const origFetch = window.fetch ? window.fetch.bind(window) : null;

      function jsonResponse(obj, status = 200) {{
        return Promise.resolve(new Response(JSON.stringify(obj), {{
          status: status,
          headers: {{ "Content-Type": "application/json" }}
        }}));
      }}

      function dataUriToBlob(uri) {{
        const parts = uri.split(",");
        const mime = (parts[0].match(/:(.*?);/) || [,"image/jpeg"])[1];
        const bin = atob(parts[1]);
        const arr = new Uint8Array(bin.length);
        for (let i = 0; i < bin.length; i++) arr[i] = bin.charCodeAt(i);
        return new Blob([arr], {{ type: mime }});
      }}

      function jetColor(v) {{
        const x = Math.max(0, Math.min(1, v));
        const r = Math.max(0, Math.min(1, 1.5 - Math.abs(4 * x - 3)));
        const g = Math.max(0, Math.min(1, 1.5 - Math.abs(4 * x - 2)));
        const b = Math.max(0, Math.min(1, 1.5 - Math.abs(4 * x - 1)));
        return [Math.round(r * 255), Math.round(g * 255), Math.round(b * 255)];
      }}

      async function clientPredictFallback(file, modelId, applyPre, threshold) {{
        const t0 = performance.now();
        // Use exact precomputed Python OpenCV result when running on the bundled sample lesion
        if (file && file.name === "contoh_lesi_berpigmen.jpg") {{
          const key = (BUNDLE.modelRegistry[modelId] ? modelId : "s2_m3") + "_" + (applyPre ? "1" : "0");
          if (BUNDLE.samplePredictions[key]) {{
            const cloned = JSON.parse(JSON.stringify(BUNDLE.samplePredictions[key]));
            const melP = cloned.melanoma_screening.melanoma_probability;
            cloned.melanoma_screening.threshold = threshold;
            cloned.melanoma_screening.alert = melP >= threshold;
            return cloned;
          }}
        }}

        // Pure in-browser Canvas DullRazor-style + CLAHE + Grad-CAM fallback for arbitrary uploads
        const bmpUrl = URL.createObjectURL(file);
        const img = await new Promise((res, rej) => {{
          const im = new Image();
          im.onload = () => res(im);
          im.onerror = () => rej(new Error("Format gambar tidak didukung."));
          im.src = bmpUrl;
        }});
        URL.revokeObjectURL(bmpUrl);

        const maxSide = 420;
        const scale = Math.min(1, maxSide / Math.max(img.width, img.height));
        const W = Math.max(64, Math.round(img.width * scale));
        const H = Math.max(64, Math.round(img.height * scale));

        const cOrig = document.createElement("canvas");
        cOrig.width = W; cOrig.height = H;
        const ctxO = cOrig.getContext("2d");
        ctxO.drawImage(img, 0, 0, W, H);
        const origUrl = cOrig.toDataURL("image/png");
        const srcData = ctxO.getImageData(0, 0, W, H);
        const px = srcData.data;

        // Detect dark hair-like thin strokes + contrast stretch (DullRazor + CLAHE approximation)
        const cMask = document.createElement("canvas");
        cMask.width = W; cMask.height = H;
        const ctxM = cMask.getContext("2d");
        const maskImg = ctxM.createImageData(W, H);

        const cPre = document.createElement("canvas");
        cPre.width = W; cPre.height = H;
        const ctxP = cPre.getContext("2d");
        const preImg = ctxP.createImageData(W, H);

        let hairCount = 0;
        let lumMin = 255, lumMax = 0;
        const gray = new Float32Array(W * H);
        for (let i = 0, j = 0; i < px.length; i += 4, j++) {{
          const l = 0.299 * px[i] + 0.587 * px[i + 1] + 0.114 * px[i + 2];
          gray[j] = l;
          if (l < lumMin) lumMin = l;
          if (l > lumMax) lumMax = l;
        }}
        const lumSpan = Math.max(25, lumMax - lumMin);

        for (let y = 0; y < H; y++) {{
          for (let x = 0; x < W; x++) {{
            const idx = y * W + x;
            const x0 = Math.max(0, x - 4), x1 = Math.min(W - 1, x + 4);
            const y0 = Math.max(0, y - 4), y1 = Math.min(H - 1, y + 4);
            const neigh = (gray[y * W + x0] + gray[y * W + x1] + gray[y0 * W + x] + gray[y1 * W + x]) * 0.25;
            const isHair = (neigh - gray[idx]) > 20;
            const mVal = isHair ? 255 : 0;
            if (isHair) hairCount++;
            const p4 = idx * 4;
            maskImg.data[p4] = mVal; maskImg.data[p4 + 1] = mVal; maskImg.data[p4 + 2] = mVal; maskImg.data[p4 + 3] = 255;

            let r = px[p4], g = px[p4 + 1], b = px[p4 + 2];
            if (isHair) {{
              const nIdx = (y0 * W + x1) * 4;
              r = px[nIdx]; g = px[nIdx + 1]; b = px[nIdx + 2];
            }}
            const gain = ((gray[idx] - lumMin) / lumSpan * 245 + 5) / Math.max(1, gray[idx]);
            preImg.data[p4] = Math.min(255, Math.max(0, Math.round(r * (0.35 + 0.65 * gain))));
            preImg.data[p4 + 1] = Math.min(255, Math.max(0, Math.round(g * (0.35 + 0.65 * gain))));
            preImg.data[p4 + 2] = Math.min(255, Math.max(0, Math.round(b * (0.35 + 0.65 * gain))));
            preImg.data[p4 + 3] = 255;
          }}
        }}
        ctxM.putImageData(maskImg, 0, 0);
        ctxP.putImageData(preImg, 0, 0);
        const maskUrl = cMask.toDataURL("image/png");
        const preUrl = cPre.toDataURL("image/png");

        // Compute saliency & 7-class probabilities on 112x112 grid
        const S = 112;
        const cSal = document.createElement("canvas");
        cSal.width = S; cSal.height = S;
        const ctxS = cSal.getContext("2d");
        ctxS.drawImage(applyPre ? cPre : cOrig, 0, 0, S, S);
        const sPx = ctxS.getImageData(0, 0, S, S).data;

        let bR = 0, bG = 0, bB = 0, bN = 0;
        for (let y = 0; y < S; y++) {{
          for (let x = 0; x < S; x++) {{
            if (x < 10 || x >= S - 10 || y < 10 || y >= S - 10) {{
              const k = (y * S + x) * 4;
              bR += sPx[k]; bG += sPx[k + 1]; bB += sPx[k + 2]; bN++;
            }}
          }}
        }}
        bR /= (bN * 255); bG /= (bN * 255); bB /= (bN * 255);

        const cam = new Float32Array(S * S);
        let camMax = 1e-6;
        for (let y = 0; y < S; y++) {{
          for (let x = 0; x < S; x++) {{
            const k = (y * S + x) * 4;
            const dr = sPx[k] / 255 - bR, dg = sPx[k + 1] / 255 - bG, db = sPx[k + 2] / 255 - bB;
            const dist = Math.sqrt(dr * dr + dg * dg + db * db);
            const prior = Math.exp(-(Math.pow((y - S / 2) / (0.36 * S), 2) + Math.pow((x - S / 2) / (0.36 * S), 2)));
            const v = dist * (0.35 + 0.65 * prior);
            cam[y * S + x] = v;
            if (v > camMax) camMax = v;
          }}
        }}

        // Smooth cam
        const smooth = new Float32Array(S * S);
        let sMin = 1e9, sMax = 0;
        for (let y = 0; y < S; y++) {{
          for (let x = 0; x < S; x++) {{
            let sum = 0, cnt = 0;
            for (let dy = -4; dy <= 4; dy += 2) {{
              for (let dx = -4; dx <= 4; dx += 2) {{
                const ny = Math.min(S - 1, Math.max(0, y + dy));
                const nx = Math.min(S - 1, Math.max(0, x + dx));
                sum += cam[ny * S + nx] / camMax; cnt++;
              }}
            }}
            const val = sum / cnt;
            smooth[y * S + x] = val;
            if (val < sMin) sMin = val;
            if (val > sMax) sMax = val;
          }}
        }}

        let mR = 0, mG = 0, mB = 0, mCnt = 0, asym = 0;
        for (let y = 0; y < S; y++) {{
          for (let x = 0; x < S; x++) {{
            const idx = y * S + x;
            smooth[idx] = (smooth[idx] - sMin) / (sMax - sMin + 1e-6);
            asym += Math.abs(smooth[idx] - smooth[y * S + (S - 1 - x)]) + Math.abs(smooth[idx] - smooth[(S - 1 - y) * S + x]);
            if (smooth[idx] > 0.45) {{
              const k = idx * 4;
              mR += sPx[k] / 255; mG += sPx[k + 1] / 255; mB += sPx[k + 2] / 255; mCnt++;
            }}
          }}
        }}
        asym /= (S * S);
        if (mCnt < 20) {{ mR = 0.5; mG = 0.35; mB = 0.3; mCnt = 1; }} else {{ mR /= mCnt; mG /= mCnt; mB /= mCnt; }}

        let varSum = 0;
        for (let i = 0; i < S * S; i++) {{
          if (smooth[i] > 0.45) {{
            const k = i * 4;
            varSum += Math.pow(sPx[k] / 255 - mR, 2) + Math.pow(sPx[k + 1] / 255 - mG, 2) + Math.pow(sPx[k + 2] / 255 - mB, 2);
          }}
        }}
        const stdRgb = Math.sqrt(varSum / Math.max(3, mCnt * 3));
        const darkness = 1.0 - (0.299 * mR + 0.587 * mG + 0.114 * mB);
        const redness = mR - 0.5 * (mG + mB);
        const brownness = Math.max(0, mR - mB) * (1.0 - mG);
        const bias = ({{ s2_m3: 0.12, s3_m3: 0.08, s2_m1: -0.05, s2_m2: -0.08 }})[modelId] || 0;

        const codes = ["akiec", "bcc", "bkl", "df", "mel", "nv", "vasc"];
        const logits = [
          0.4 + 2.2 * redness + 1.4 * stdRgb - 0.8 * darkness,
          0.5 + 1.8 * redness + 1.9 * stdRgb + 0.5 * asym,
          0.8 + 1.6 * brownness + 1.3 * darkness + 0.6 * stdRgb,
          0.2 + 1.1 * brownness + 0.9 * (1.0 - asym),
          0.9 + 2.8 * darkness + 2.5 * asym + 2.2 * stdRgb + bias,
          1.6 + 2.0 * brownness + 1.5 * (1.0 - asym) - 1.2 * redness,
          0.3 + 4.8 * Math.max(0, redness - 0.08) - 1.2 * darkness
        ];
        const maxL = Math.max(...logits);
        const exps = logits.map((l) => Math.exp((l - maxL) * 1.35));
        const sumE = exps.reduce((a, b) => a + b, 0);
        const probs = exps.map((e) => e / sumE);

        // Render Grad-CAM heatmap & overlay at WxH
        const cHeatSmall = document.createElement("canvas");
        cHeatSmall.width = S; cHeatSmall.height = S;
        const ctxHS = cHeatSmall.getContext("2d");
        const hsData = ctxHS.createImageData(S, S);
        for (let i = 0; i < S * S; i++) {{
          const [jr, jg, jb] = jetColor(smooth[i]);
          hsData.data[i * 4] = jr; hsData.data[i * 4 + 1] = jg; hsData.data[i * 4 + 2] = jb; hsData.data[i * 4 + 3] = 255;
        }}
        ctxHS.putImageData(hsData, 0, 0);

        const cHeat = document.createElement("canvas");
        cHeat.width = W; cHeat.height = H;
        cHeat.getContext("2d").drawImage(cHeatSmall, 0, 0, W, H);
        const heatUrl = cHeat.toDataURL("image/png");

        const cOver = document.createElement("canvas");
        cOver.width = W; cOver.height = H;
        const ctxOv = cOver.getContext("2d");
        ctxOv.drawImage(applyPre ? cPre : cOrig, 0, 0, W, H);
        ctxOv.globalAlpha = 0.45;
        ctxOv.drawImage(cHeat, 0, 0, W, H);
        ctxOv.globalAlpha = 1.0;
        const overUrl = cOver.toDataURL("image/png");

        const preds = codes.map((code, i) => ({{
          ...BUNDLE.classMeta[code],
          probability: Number(probs[i].toFixed(4)),
          percentage: Number((probs[i] * 100).toFixed(2))
        }})).sort((a, b) => b.probability - a.probability);

        const top = preds[0];
        const melProb = probs[4];
        const melAlert = melProb >= threshold;

        return {{
          mode: "simulation",
          model: BUNDLE.modelRegistry[modelId] || BUNDLE.modelRegistry.s2_m3,
          preprocessing_applied: applyPre,
          preprocessing_backend: "Browser Canvas (DullRazor + CLAHE Sim)",
          hair_coverage_pct: Number(((hairCount / (W * H)) * 100).toFixed(2)),
          inference_ms: Number((performance.now() - t0).toFixed(1)),
          top_prediction: top,
          melanoma_screening: {{
            melanoma_probability: Number(melProb.toFixed(4)),
            melanoma_percentage: Number((melProb * 100).toFixed(2)),
            threshold: threshold,
            alert: melAlert,
            message: melAlert
              ? "Probabilitas melanoma melewati ambang skrining. Disarankan evaluasi dermatolog segera."
              : "Probabilitas melanoma di bawah ambang skrining."
          }},
          predictions: preds,
          images: {{
            original: origUrl,
            hair_mask: maskUrl,
            hair_removed: preUrl,
            preprocessed: preUrl,
            gradcam_overlay: overUrl,
            gradcam_heatmap: heatUrl
          }}
        }};
      }}

      window.fetch = async function(input, init) {{
        const url = typeof input === "string" ? input : (input && input.url) || "";
        if (url.includes("/api/status")) return jsonResponse(BUNDLE.status);
        if (url.includes("/api/overview")) return jsonResponse(BUNDLE.overview);
        if (url.match(/\\/api\\/experiments\\/([a-z0-9_]+)/)) {{
          const rid = url.match(/\\/api\\/experiments\\/([a-z0-9_]+)/)[1];
          return BUNDLE.runDetails[rid]
            ? jsonResponse(BUNDLE.runDetails[rid])
            : jsonResponse({{ detail: "Not found" }}, 404);
        }}
        if (url.includes("/api/experiments")) return jsonResponse(BUNDLE.experiments);
        if (url.includes("/static/sample-lesion.jpg") && BUNDLE.sampleUri) {{
          return new Response(dataUriToBlob(BUNDLE.sampleUri), {{ status: 200, headers: {{ "Content-Type": "image/jpeg" }} }});
        }}
        if (url.includes("/api/predict") && init && init.body) {{
          try {{
            const fd = init.body;
            const file = fd.get("file");
            const modelId = fd.get("model_id") || "s2_m3";
            const applyPre = fd.get("apply_preprocessing") === "true";
            const thresh = parseFloat(fd.get("melanoma_threshold") || "0.35");
            const out = await clientPredictFallback(file, modelId, applyPre, thresh);
            return jsonResponse(out);
          }} catch (err) {{
            return jsonResponse({{ detail: err.message || "Gagal memproses citra" }}, 400);
          }}
        }}
        if (origFetch) return origFetch(input, init);
        return jsonResponse({{ detail: "Offline bundle" }}, 404);
      }};
    }})();
    </script>
    """

    html_bundled = re.sub(
        r'<link\s+rel="stylesheet"\s+href="/static/styles\.css"\s*/?>',
        lambda _: f"<style>\n{css_raw}\n</style>",
        html_raw,
    )
    html_bundled = re.sub(
        r'<script\s+src="/static/app\.js"\s*>\s*</script>',
        lambda _: f"{fetch_shim_js}\n<script>\n{js_raw}\n</script>",
        html_bundled,
    )
    return html_bundled


# ---------------------------------------------------------------------------
# Cached Data Loaders for Native Streamlit Mode
# ---------------------------------------------------------------------------
@st.cache_data(show_spinner=False)
def load_summary_df() -> pd.DataFrame:
    return pd.DataFrame(get_summary())


@st.cache_data(show_spinner=False)
def load_overview_dict() -> Dict[str, Any]:
    return get_overview()


@st.cache_data(show_spinner=False)
def load_run_dict(run_id: str) -> Dict[str, Any]:
    return get_run_detail(run_id)


@st.cache_data(show_spinner=False, max_entries=16)
def cached_python_predict(image_bytes: bytes, model_id: str, apply_pre: bool) -> Dict[str, Any]:
    return run_prediction(
        image_bytes=image_bytes,
        model_id=model_id,
        apply_preprocessing=apply_pre,
        melanoma_threshold=0.35,
    )


def _data_uri_bytes(uri: str) -> bytes:
    return base64.b64decode(uri.split(",", 1)[1])


def _embed_html(html_content: str, height: int) -> None:
    if hasattr(st, "iframe"):
        st.iframe(html_content, height=height)
    else:
        components.html(html_content, height=height, scrolling=True)


def render_native_split_slider(left_uri: str, right_uri: str, left_lbl: str, right_lbl: str, height: int = 420) -> None:
    html = """
    <style>
      body{margin:0;font-family:Inter,system-ui,sans-serif}
      .wrap{position:relative;width:100%;height:__H__px;background:#18181b;border-radius:10px;overflow:hidden;user-select:none}
      .wrap img{position:absolute;inset:0;width:100%;height:100%;object-fit:contain}
      .top{position:absolute;inset:0;clip-path:inset(0 0 0 50%)}
      .bar{position:absolute;top:0;bottom:0;left:50%;width:2px;background:#fff;box-shadow:0 0 8px rgba(0,0,0,.45);pointer-events:none}
      .knob{position:absolute;top:50%;left:50%;transform:translate(-50%,-50%);width:30px;height:30px;border-radius:50%;
            background:#fff;display:grid;place-items:center;font-weight:700;font-size:13px;color:#18181b}
      .lbl{position:absolute;top:8px;font-size:11px;font-weight:600;padding:3px 9px;border-radius:999px;background:rgba(24,24,27,.72);color:#fff}
      .l{left:8px}.r{right:8px}
      input{position:absolute;inset:0;width:100%;height:100%;margin:0;opacity:0;cursor:ew-resize}
    </style>
    <div class="wrap">
      <img src="__LEFT__"/>
      <div class="top" id="top"><img src="__RIGHT__"/></div>
      <div class="bar" id="bar"><div class="knob">&harr;</div></div>
      <span class="lbl l">__LL__</span><span class="lbl r">__RL__</span>
      <input type="range" min="0" max="100" value="50" id="rng"/>
    </div>
    <script>
      const r=document.getElementById('rng');
      function u(){const v=r.value;document.getElementById('top').style.clipPath='inset(0 0 0 '+v+'%)';document.getElementById('bar').style.left=v+'%';}
      r.addEventListener('input',u);u();
    </script>
    """
    _embed_html(
        html.replace("__H__", str(height - 10))
        .replace("__LEFT__", left_uri)
        .replace("__RIGHT__", right_uri)
        .replace("__LL__", left_lbl)
        .replace("__RL__", right_lbl),
        height=height,
    )


# ---------------------------------------------------------------------------
# Sidebar Mode Selector
# ---------------------------------------------------------------------------
with st.sidebar:
    st.markdown("### 🩺 DermaScan Studio")
    ui_mode = st.radio(
        "Mode Antarmuka",
        options=["✨ Interactive Web + Auto Demo", "🧪 Native Python Backend"],
        index=0,
        help=(
            "Interactive Web + Auto Demo menampilkan desain penuh lengkap dengan Auto Demo (01:45), "
            "kamera Auto-Zoom, dan animasi 3D Flip. Native Python Backend menggunakan widget Streamlit "
            "yang terhubung langsung ke OpenCV/PyTorch Python."
        ),
    )
    engine_info = get_engine_status()
    st.caption(
        f"Backend Python: **{'PyTorch Active' if engine_info['mode'] == 'pytorch' else 'Mode Simulasi'}** • "
        f"OpenCV: **{'Aktif' if engine_info['opencv_available'] else 'PIL Fallback'}**"
    )
    st.info(
        "**Disclaimer:** Prototipe riset akademik Pembelajaran Mesin (Informatika UMM), "
        "bukan alat diagnosis medis atau pengganti evaluasi dermatolog."
    )


# ---------------------------------------------------------------------------
# MODE 1: Embedded Full Interactive Web Studio + Auto Demo (Default)
# ---------------------------------------------------------------------------
if (ui_mode or "").startswith("✨"):
    st.markdown(
        """
        <style>
          html, body, [data-testid="stAppViewContainer"], [data-testid="stMain"] {
            overflow: hidden !important;
            height: 100vh !important;
            height: 100dvh !important;
          }
          [data-testid="stMain"] .block-container,
          [data-testid="stMainBlockContainer"] {
            padding: 0 !important;
            margin: 0 !important;
            max-width: 100% !important;
            width: 100% !important;
            height: 100vh !important;
            height: 100dvh !important;
          }
          [data-testid="stMain"] [data-testid="stVerticalBlock"] {
            gap: 0 !important;
          }
          [data-testid="stMain"] [data-testid="stElementContainer"]:not(:has(iframe)) {
            display: none !important;
            height: 0 !important;
            margin: 0 !important;
            padding: 0 !important;
          }
          [data-testid="stMain"] [data-testid="stElementContainer"]:has(iframe),
          [data-testid="stMain"] [data-testid="stCustomComponentV1"],
          [data-testid="stMain"] .stIframe {
            margin: 0 !important;
            padding: 0 !important;
            width: 100% !important;
            height: 100vh !important;
            height: 100dvh !important;
          }
          header[data-testid="stHeader"] {
            background: transparent !important;
            height: 0 !important;
            min-height: 0 !important;
            pointer-events: none !important;
          }
          header[data-testid="stHeader"] button,
          [data-testid="stSidebarCollapsedControl"],
          [data-testid="collapsedControl"] {
            pointer-events: auto !important;
          }
          footer { display: none !important; }
          [data-testid="stMain"] iframe {
            width: 100% !important;
            height: 100vh !important;
            height: 100dvh !important;
            border: none !important;
            display: block !important;
          }
        </style>
        """,
        unsafe_allow_html=True,
    )
    studio_html = build_standalone_studio_html()
    _embed_html(studio_html, height=960)

# ---------------------------------------------------------------------------
# MODE 2: Native Streamlit Python Backend Mode
# ---------------------------------------------------------------------------
else:
    st.markdown(
        """
        <style>
          .block-container { padding-top: 1.4rem; max-width: 1220px; }
          .disclaimer { display:flex; gap:12px; padding:12px 16px; border-radius:12px; margin:6px 0 16px;
                         background:linear-gradient(180deg,#fffcf5,#fef8ec); border:1px solid #f3e0b5; color:#78350f; font-size:.84rem; }
          .card { border-radius:12px; padding:14px 16px; border:1px solid #cde2d3; background:linear-gradient(145deg,#f1f8f3,#f9fcfa); }
          .card.sky { border-color:#cedfed; background:linear-gradient(180deg,#f1f6fb,#e9f1f9); }
          .card.lav { border-color:#ded5eb; background:linear-gradient(180deg,#f6f3fa,#efeaf6); }
          .card.alert-on { border-color:#fecaca; background:#fef2f2; color:#b91c1c; }
          .eyebrow { font-size:.7rem; text-transform:uppercase; letter-spacing:.06em; font-weight:700; color:#71717a; }
          .pred-title { font-size:1.12rem; font-weight:700; margin:4px 0; color:#18181b; }
          .code { font-family:monospace; background:#dcfce7; color:#166534; padding:2px 7px; border-radius:5px; font-size:.8rem; text-transform:uppercase; }
          .prob-item { padding:6px 9px; border-radius:8px; background:#f8fafd; border:1px solid #d5e2ef; margin-bottom:7px; }
          .prob-top { display:flex; justify-content:space-between; font-size:.82rem; color:#3f3f46; margin-bottom:4px; }
          .prob-track { height:7px; border-radius:999px; background:#e6eae8; overflow:hidden; }
          .prob-fill { height:100%; border-radius:999px; }
        </style>
        """,
        unsafe_allow_html=True,
    )

    st.markdown("## 🩺 DermaScan — Mode Native Python Backend")
    st.caption("Paulus Leo Martin (202310370311189) & Faris Zaki Ahnaf (202310370311174) — Informatika UMM")
    st.markdown(
        """<div class="disclaimer"><div>&#9888;</div><div>
        <b>Disclaimer Penting — Bukan Pengganti Analisis Dokter:</b> Model ini merupakan <b>prototipe akademik</b>
        (Test Accuracy 82,62%, Macro-F1 0,7179 pada HAM10000) dan <b>tidak setara pemeriksaan dermatolog</b>.
        Hasil di halaman ini bukan diagnosis medis.</div></div>""",
        unsafe_allow_html=True,
    )

    t_screen, t_dash, t_run, t_method = st.tabs(
        ["🔬 Skrining & Grad-CAM", "📊 9 Eksperimen", "🧩 Detail Run", "📘 Metodologi"]
    )

    with t_screen:
        left, right = st.columns([0.36, 0.64], gap="large")
        with left:
            uploaded = st.file_uploader(
                f"Unggah citra dermoskopi (maks {MAX_UPLOAD_MB} MB)",
                type=["jpg", "jpeg", "png", "webp"],
            )
            if uploaded is not None:
                raw = uploaded.getvalue()
                if len(raw) > MAX_UPLOAD_MB * 1024 * 1024:
                    st.error(f"Ukuran file melebihi {MAX_UPLOAD_MB} MB.")
                else:
                    st.session_state["img_bytes"] = raw
                    st.session_state["img_name"] = uploaded.name

            if st.button("Gunakan Citra Lesi Contoh", width="stretch", disabled=not SAMPLE_PATH.exists()):
                st.session_state["img_bytes"] = SAMPLE_PATH.read_bytes()
                st.session_state["img_name"] = "contoh_lesi_berpigmen.jpg"
                st.session_state["auto_run"] = True

            img_bytes = st.session_state.get("img_bytes")
            if img_bytes:
                st.image(img_bytes, caption=st.session_state.get("img_name", "citra"), width="stretch")

            model_id = (
                st.selectbox(
                    "Arsitektur Model",
                    options=list(MODEL_REGISTRY.keys()),
                    format_func=lambda k: MODEL_REGISTRY[k]["label"],
                )
                or "s2_m3"
            )
            apply_pre = st.toggle("DullRazor + CLAHE (OpenCV Python)", value=False)
            threshold = st.slider("Ambang Skrining Melanoma (%)", 10, 80, 35, 5) / 100.0
            run_clicked = st.button(
                "Jalankan Klasifikasi & Grad-CAM", type="primary", width="stretch", disabled=not img_bytes
            )

        with right:
            if img_bytes and (run_clicked or st.session_state.pop("auto_run", False)):
                with st.spinner("Memproses citra di backend Python..."):
                    try:
                        st.session_state["result"] = cached_python_predict(img_bytes, model_id, apply_pre)
                    except UnidentifiedImageError:
                        st.session_state.pop("result", None)
                        st.error("File gambar tidak valid atau rusak.")
                    except Exception as exc:
                        st.session_state.pop("result", None)
                        st.error(f"Gagal memproses citra: {exc}")

            result = st.session_state.get("result")
            if not result:
                st.info("Unggah citra atau klik **Gunakan Citra Lesi Contoh**, lalu jalankan klasifikasi.")
            else:
                top = result["top_prediction"]
                mel_prob = result["melanoma_screening"]["melanoma_probability"]
                alert_on = mel_prob >= threshold
                c1, c2 = st.columns([0.6, 0.4])
                c1.markdown(
                    f"""<div class="card"><div class="eyebrow">Estimasi Kelas Tertinggi (Output Model)</div>
                    <div class="pred-title"><span class="code">{top['code']}</span> {top['name_id']} — {top['percentage']:.1f}%</div>
                    <div style="font-size:.82rem;color:#52525b">{top['description']}</div></div>""",
                    unsafe_allow_html=True,
                )
                c2.markdown(
                    f"""<div class="card {'alert-on' if alert_on else 'sky'}">
                    <div class="eyebrow">{'⚠ Peringatan Skrining Melanoma' if alert_on else '✓ Di Bawah Ambang'}</div>
                    <div class="pred-title">{mel_prob*100:.2f}%</div>
                    <div style="font-size:.8rem">Ambang aktif: {threshold*100:.0f}%</div></div>""",
                    unsafe_allow_html=True,
                )

                imgs = result["images"]
                view = st.radio(
                    "Mode tampilan", ["Asli vs Grad-CAM", "Asli vs DullRazor+CLAHE", "Mask Rambut"], horizontal=True
                )
                v1, v2 = st.columns([0.58, 0.42])
                with v1:
                    if view == "Asli vs Grad-CAM":
                        render_native_split_slider(imgs["original"], imgs["gradcam_overlay"], "Original", "Grad-CAM")
                    elif view == "Asli vs DullRazor+CLAHE":
                        render_native_split_slider(imgs["original"], imgs["preprocessed"], "Original", "DullRazor+CLAHE")
                    else:
                        st.image(_data_uri_bytes(imgs["hair_mask"]), width="stretch")
                with v2:
                    bars = "".join(
                        f"""<div class="prob-item"><div class="prob-top"><span><b>{p['code'].upper()}</b> — {p['name_id']}</span>
                        <span>{p['percentage']:.2f}%</span></div>
                        <div class="prob-track"><div class="prob-fill" style="width:{max(p['percentage'],1.4)}%;background:{p['color']}"></div></div></div>"""
                        for p in result["predictions"]
                    )
                    st.markdown(bars, unsafe_allow_html=True)

    with t_dash:
        df = load_summary_df()
        overview = load_overview_dict()
        st.dataframe(df, hide_index=True, width="stretch")
        c1, c2 = st.columns(2)
        c1.dataframe(pd.DataFrame(overview["bootstrap_ablation"]), hide_index=True, width="stretch")
        c2.dataframe(pd.DataFrame(overview["sota_comparison"]), hide_index=True, width="stretch")

    with t_run:
        avail = [r for r in RUN_IDS if (RESULTS_DIR / r).is_dir()]
        rid = st.selectbox("Pilih Run", avail, index=avail.index("s2_m3") if "s2_m3" in avail else 0) or "s2_m3"
        det = load_run_dict(rid)
        cm = det["confusion_matrix"]
        c1, c2 = st.columns(2)
        if cm["labels"]:
            c1.dataframe(pd.DataFrame(cm["matrix"], index=cm["labels"], columns=cm["labels"]), width="stretch")
        c2.dataframe(pd.DataFrame(det["per_class"]), hide_index=True, width="stretch")

    with t_method:
        overview = load_overview_dict()
        st.dataframe(pd.DataFrame(overview["split_distribution"]), hide_index=True, width="stretch")
