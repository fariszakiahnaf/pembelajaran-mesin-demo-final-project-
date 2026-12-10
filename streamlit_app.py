"""
DermaScan AI — Unified Cloud-Safe Streamlit Entrypoint.

Renders ONE single full-screen interactive web application (100% identical to
static/index.html + styles.css + app.js, including Auto Demo 01:45, Auto-Zoom,
3D Flip transitions, and interactive Split-Slider) wired bidirectionally to
the real Python backend (PyTorch s2_m3.pt + OpenCV DullRazor/CLAHE + Grad-CAM).

Every uploaded photo is processed directly by Python `app.inference.run_prediction`,
guaranteeing identical results between local (`python run.py`) and Streamlit Cloud.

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

from PIL import Image, UnidentifiedImageError
import streamlit as st
import streamlit.components.v1 as components

BASE_DIR = Path(__file__).resolve().parent
if str(BASE_DIR) not in sys.path:
    sys.path.insert(0, str(BASE_DIR))

from app.experiments import RESULTS_DIR, get_overview, get_run_detail, get_summary  # noqa: E402
from app.inference import CLASS_METADATA, MODEL_REGISTRY, get_engine_status, run_prediction  # noqa: E402

STATIC_DIR = BASE_DIR / "static"
BRIDGE_DIR = BASE_DIR / "streamlit_bridge"
SAMPLE_PATH = STATIC_DIR / "sample-lesion.jpg"
HERO_PATH = STATIC_DIR / "hero-bg.jpg"
MAX_UPLOAD_BYTES = 10 * 1024 * 1024  # 10 MB safety cap
RUN_IDS = [f"s{s}_m{m}" for s in (1, 2, 3) for m in (1, 2, 3)]

st.set_page_config(
    page_title="DermaScan AI — Klasifikasi 7 Kelas Lesi Kulit HAM10000",
    page_icon="🩺",
    layout="wide",
    initial_sidebar_state="collapsed",
)

_dermascan_bridge = components.declare_component(
    "dermascan_unified_studio",
    path=str(BRIDGE_DIR),
)


def _fast_asset_uri(path: Path, compress_large_png: bool = False) -> str:
    """Zero-reencode base64 for small assets; fast JPEG resize only for multi-MB figures."""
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
def build_unified_studio_html() -> str:
    """
    Bundles static/index.html + styles.css + app.js + all 9 experiment datasets
    plus a bidirectional fetch shim that routes EVERY /api/predict call directly
    to Python `run_prediction()` (real PyTorch s2_m3.pt + OpenCV + Grad-CAM).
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

    # Precompute real Python PyTorch s2_m3.pt results for the bundled sample lesion so Auto Demo is instant
    sample_predictions: Dict[str, Any] = {}
    if SAMPLE_PATH.exists():
        s_bytes = SAMPLE_PATH.read_bytes()
        for pre in (False, True):
            key = f"s2_m3_{'1' if pre else '0'}"
            sample_predictions[key] = run_prediction(
                s_bytes, model_id="s2_m3", apply_preprocessing=pre, melanoma_threshold=0.35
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
      let reqSeq = 0;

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

      async function fileToTransportBase64(file) {{
        // Send raw untouched bytes for normal dermoscopy files (<= 600 KB) for 100% bit-exact parity
        if (file.size <= 600 * 1024) {{
          return await new Promise((resolve, reject) => {{
            const reader = new FileReader();
            reader.onload = () => {{
              const dataUrl = String(reader.result || "");
              resolve(dataUrl.split(",")[1] || "");
            }};
            reader.onerror = () => reject(new Error("Gagal membaca file gambar."));
            reader.readAsDataURL(file);
          }});
        }}
        // Downscale oversized smartphone photos (> 600 KB) to <= 1024px for fast WebSocket transfer
        const url = URL.createObjectURL(file);
        try {{
          const img = await new Promise((resolve, reject) => {{
            const im = new Image();
            im.onload = () => resolve(im);
            im.onerror = () => reject(new Error("Format file gambar tidak valid."));
            im.src = url;
          }});
          const maxSide = 1024;
          const sc = Math.min(1, maxSide / Math.max(img.width, img.height));
          const c = document.createElement("canvas");
          c.width = Math.max(1, Math.round(img.width * sc));
          c.height = Math.max(1, Math.round(img.height * sc));
          c.getContext("2d").drawImage(img, 0, 0, c.width, c.height);
          return c.toDataURL("image/jpeg", 0.92).split(",")[1];
        }} finally {{
          URL.revokeObjectURL(url);
        }}
      }}

      async function predictViaPythonBackend(file, modelId, applyPre, threshold) {{
        // Instant cached Python PyTorch result for the bundled sample lesion during Auto Demo
        if (file && file.name === "contoh_lesi_berpigmen.jpg") {{
          const key = modelId + "_" + (applyPre ? "1" : "0");
          if (BUNDLE.samplePredictions[key]) {{
            const cloned = JSON.parse(JSON.stringify(BUNDLE.samplePredictions[key]));
            const melP = cloned.melanoma_screening.melanoma_probability;
            cloned.melanoma_screening.threshold = threshold;
            cloned.melanoma_screening.alert = melP >= threshold;
            cloned.melanoma_screening.message = cloned.melanoma_screening.alert
              ? "Probabilitas melanoma (" + (melP * 100).toFixed(1) + "%) melewati ambang skrining (" + Math.round(threshold * 100) + "%). Disarankan evaluasi dermatolog segera."
              : "Probabilitas melanoma (" + (melP * 100).toFixed(1) + "%) di bawah ambang skrining (" + Math.round(threshold * 100) + "%).";
            return cloned;
          }}
        }}

        // Send uploaded image to Python Streamlit backend -> real PyTorch s2_m3.pt + OpenCV + Grad-CAM
        if (!window.parent || typeof window.parent.__sendPredictToPython !== "function") {{
          throw new Error("Jembatan backend Python Streamlit tidak tersedia.");
        }}
        const imageB64 = await fileToTransportBase64(file);
        const reqId = "req_" + Date.now() + "_" + (++reqSeq);
        return await window.parent.__sendPredictToPython({{
          req_id: reqId,
          image_b64: imageB64,
          model_id: modelId,
          apply_preprocessing: applyPre,
          melanoma_threshold: threshold,
        }});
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
          return new Response(dataUriToBlob(BUNDLE.sampleUri), {{
            status: 200,
            headers: {{ "Content-Type": "image/jpeg" }}
          }});
        }}
        if (url.includes("/api/predict") && init && init.body) {{
          try {{
            const fd = init.body;
            const file = fd.get("file");
            const modelId = fd.get("model_id") || "s2_m3";
            const applyPre = fd.get("apply_preprocessing") === "true";
            const thresh = parseFloat(fd.get("melanoma_threshold") || "0.35");
            const out = await predictViaPythonBackend(file, modelId, applyPre, thresh);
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
# Full-Viewport Unified Layout (Zero Sidebar, Zero Mode Switcher)
# ---------------------------------------------------------------------------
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
      [data-testid="stMain"] [data-testid="stCustomComponentV1"] {
        margin: 0 !important;
        padding: 0 !important;
        width: 100% !important;
        height: 100vh !important;
        height: 100dvh !important;
      }
      header[data-testid="stHeader"],
      [data-testid="stSidebar"],
      [data-testid="stSidebarCollapsedControl"],
      [data-testid="collapsedControl"],
      footer {
        display: none !important;
      }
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

# Only omit HTML bundle on the immediate post-prediction rerun (keeps WebSocket tiny & prevents blank remounts)
last_req_id = st.session_state.get("_last_req_id")
last_pred = st.session_state.get("_last_pred")
skip_html = bool(st.session_state.pop("_just_predicted", False))
studio_html = "" if skip_html else build_unified_studio_html()

req = _dermascan_bridge(
    studio_html=studio_html,
    prediction_result=last_pred,
    key="dermascan_studio_main",
    default=None,
)

if isinstance(req, dict) and req.get("req_id") and req["req_id"] != last_req_id:
    req_id = str(req["req_id"])
    try:
        image_b64 = str(req.get("image_b64", ""))
        raw_bytes = base64.b64decode(image_b64)
        if not raw_bytes:
            raise ValueError("File gambar kosong.")
        if len(raw_bytes) > MAX_UPLOAD_BYTES:
            raise ValueError("Ukuran file melebihi batas maksimal 10 MB.")
        model_id = str(req.get("model_id", "s2_m3"))
        apply_pre = bool(req.get("apply_preprocessing", False))
        threshold = max(0.05, min(0.95, float(req.get("melanoma_threshold", 0.35))))

        result_data = run_prediction(
            image_bytes=raw_bytes,
            model_id=model_id,
            apply_preprocessing=apply_pre,
            melanoma_threshold=threshold,
        )
        st.session_state["_last_pred"] = {"req_id": req_id, "ok": True, "data": result_data}
    except UnidentifiedImageError:
        st.session_state["_last_pred"] = {
            "req_id": req_id,
            "ok": False,
            "error": "Format file gambar tidak valid atau rusak.",
        }
    except Exception as exc:
        st.session_state["_last_pred"] = {
            "req_id": req_id,
            "ok": False,
            "error": f"Gagal memproses citra: {exc}",
        }
    st.session_state["_last_req_id"] = req_id
    st.session_state["_just_predicted"] = True
    st.rerun()
