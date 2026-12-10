/* DermaScan AI — Interactive & Adaptive Frontend Controller */

const TAB_ORDER = ["screening", "dashboard", "explorer", "research"];

const state = {
  activeTab: "screening",
  selectedFile: null,
  selectedPreviewUrl: null,
  lastPrediction: null,
  activeView: "compare_cam",
  zoomLevel: 1,
  comparePct: 50,
  history: [],
  activeHistoryId: null,
  experiments: [],
  overview: null,
  activeMetric: "test_macro_f1",
  currentRunId: "s2_m3",
};

const $ = (sel) => document.querySelector(sel);
const $$ = (sel) => Array.from(document.querySelectorAll(sel));

/* ---------- Navigation & Choreographed Interface Transitions ---------- */
function updateNavGlidePills() {
  const configs = [
    { nav: $("#topLinksNav"), pill: $("#topGlidePill"), itemSel: ".top-link.active" },
    { nav: $("#windowTabsNav"), pill: $("#windowGlidePill"), itemSel: ".nav-tab.active" },
  ];
  configs.forEach(({ nav, pill, itemSel }) => {
    if (!nav || !pill) return;
    const activeBtn = nav.querySelector(itemSel);
    if (!activeBtn || activeBtn.offsetWidth === 0) {
      pill.style.opacity = "0";
      nav.classList.remove("has-glide");
      return;
    }
    nav.classList.add("has-glide");
    pill.style.width = `${activeBtn.offsetWidth}px`;
    pill.style.transform = `translateX(${activeBtn.offsetLeft}px)`;
    pill.style.opacity = "1";
  });
}

function animatePanelChildren(panel) {
  if (!panel) return;
  const targets = Array.from(
    panel.querySelectorAll(".pane-sidebar, .pane-main, .kpi-card, .subcard, .arch-card")
  );
  targets.forEach((el, idx) => {
    el.classList.remove("stagger-reveal");
    el.style.setProperty("--stagger-delay", `${Math.min(idx * 45, 270)}ms`);
  });
  void panel.offsetWidth;
  targets.forEach((el) => el.classList.add("stagger-reveal"));
}

function triggerCardFlip(el, axis = "y") {
  if (!el) return;
  const cls = axis === "x" ? "card-flip-x" : "card-flip-y";
  el.classList.remove("card-flip-x", "card-flip-y");
  void el.offsetWidth;
  el.classList.add(cls);
}

let tabFlipTimer = null;
let tabCleanupTimer = null;

function switchTab(tabName) {
  if (!tabName) return Promise.resolve();
  const prevTab = state.activeTab;
  const prevIdx = TAB_ORDER.indexOf(prevTab);
  const nextIdx = TAB_ORDER.indexOf(tabName);

  $$(".nav-tab, .top-link").forEach((b) => b.classList.toggle("active", b.dataset.tab === tabName));
  updateNavGlidePills();

  if (prevTab === tabName) {
    const curPanel = $(`#tab-${tabName}`);
    if (curPanel && !curPanel.classList.contains("active")) {
      curPanel.classList.add("active");
    }
    return Promise.resolve();
  }

  if (tabFlipTimer) clearTimeout(tabFlipTimer);
  if (tabCleanupTimer) clearTimeout(tabCleanupTimer);

  const goingRight = nextIdx >= prevIdx;
  state.activeTab = tabName;

  const outgoing = $(`#tab-${prevTab}`);
  const incoming = $(`#tab-${tabName}`);

  $$(".tab-panel").forEach((p) => {
    if (p !== outgoing && p !== incoming) {
      p.classList.remove("active", "flip-out-left", "flip-out-right", "flip-in-left", "flip-in-right");
    }
  });

  if (!outgoing || !incoming) {
    $$(".tab-panel").forEach((p) => p.classList.toggle("active", p.id === `tab-${tabName}`));
    return Promise.resolve();
  }

  outgoing.classList.remove("active", "flip-in-left", "flip-in-right", "flip-out-left", "flip-out-right");
  void outgoing.offsetWidth;
  outgoing.classList.add(goingRight ? "flip-out-left" : "flip-out-right");

  return new Promise((resolve) => {
    tabFlipTimer = setTimeout(() => {
      outgoing.classList.remove("flip-out-left", "flip-out-right", "active");

      incoming.classList.remove("flip-out-left", "flip-out-right", "flip-in-left", "flip-in-right");
      void incoming.offsetWidth;
      incoming.classList.add("active", goingRight ? "flip-in-right" : "flip-in-left");
      animatePanelChildren(incoming);

      if (tabName === "dashboard" && state.experiments.length) {
        renderExperimentsChart();
      }

      tabCleanupTimer = setTimeout(() => {
        incoming.classList.remove("flip-in-left", "flip-in-right");
      }, 440);

      resolve();
    }, 180);
  });
}

window.addEventListener("resize", () => requestAnimationFrame(updateNavGlidePills));

$$(".nav-tab, .top-link").forEach((btn) => {
  btn.addEventListener("click", () => switchTab(btn.dataset.tab));
});

$("#heroStartBtn")?.addEventListener("click", () => {
  switchTab("screening");
  $("#workspace").scrollIntoView({ behavior: "smooth" });
});

$("#heroQuickUploadBtn")?.addEventListener("click", () => {
  switchTab("screening");
  $("#workspace").scrollIntoView({ behavior: "smooth" });
  setTimeout(() => imageInput.click(), 220);
});

$("#heroSampleBtn")?.addEventListener("click", async () => {
  await switchTab("screening");
  $("#workspace").scrollIntoView({ behavior: "smooth" });
  const file = await loadSampleImage("mel");
  setSelectedFile(file);
  await runPrediction();
});

/* ---------- Lightbox ---------- */
function openLightbox(src, caption = "") {
  $("#lightboxImg").src = src;
  $("#lightboxCaption").textContent = caption;
  $("#lightbox").classList.remove("hidden");
}

$("#lightboxClose").addEventListener("click", () => $("#lightbox").classList.add("hidden"));
$("#lightbox").addEventListener("click", (e) => {
  if (e.target.id === "lightbox") $("#lightbox").classList.add("hidden");
});
document.addEventListener("keydown", (e) => {
  if (e.key === "Escape") {
    const lb = $("#lightbox");
    if (lb && !lb.classList.contains("hidden")) {
      lb.classList.add("hidden");
    } else if (typeof demoState !== "undefined" && (demoState.running || demoState.finished)) {
      stopAutoDemo();
    }
  }
});

document.addEventListener("click", (e) => {
  if (e.target.matches("img.zoomable")) {
    const fig = e.target.closest("figure");
    const cap = fig ? fig.querySelector("figcaption")?.textContent || "" : e.target.alt || "";
    openLightbox(e.target.src, cap);
  }
});

/* ---------- Synthetic Dermoscopy Sample Generator ---------- */
function generateSyntheticSample(kind) {
  const canvas = document.createElement("canvas");
  canvas.width = 480;
  canvas.height = 360;
  const ctx = canvas.getContext("2d");

  const bgGrad = ctx.createRadialGradient(240, 180, 36, 240, 180, 265);
  bgGrad.addColorStop(0, "#e9bfa7");
  bgGrad.addColorStop(0.75, "#d8a48c");
  bgGrad.addColorStop(1, "#2a1e1c");
  ctx.fillStyle = bgGrad;
  ctx.fillRect(0, 0, 480, 360);

  if (kind === "mel") {
    ctx.save();
    ctx.translate(245, 182);
    ctx.rotate(0.28);
    const g = ctx.createRadialGradient(-14, -10, 12, 0, 0, 88);
    g.addColorStop(0, "#1d110e");
    g.addColorStop(0.45, "#4a2518");
    g.addColorStop(0.78, "#7c4732");
    g.addColorStop(1, "rgba(180,120,96,0)");
    ctx.fillStyle = g;
    ctx.beginPath();
    ctx.ellipse(0, 0, 92, 62, 0.2, 0, Math.PI * 2);
    ctx.fill();
    ctx.fillStyle = "rgba(15, 12, 20, 0.68)";
    ctx.beginPath();
    ctx.ellipse(22, -12, 32, 22, -0.4, 0, Math.PI * 2);
    ctx.fill();
    ctx.restore();

    ctx.strokeStyle = "rgba(24, 16, 12, 0.85)";
    ctx.lineWidth = 2.4;
    for (let i = 0; i < 9; i++) {
      ctx.beginPath();
      ctx.moveTo(45 + i * 44, 10);
      ctx.quadraticCurveTo(165 + i * 26, 175, 85 + i * 48, 350);
      ctx.stroke();
    }
  } else if (kind === "nv") {
    const g = ctx.createRadialGradient(240, 180, 10, 240, 180, 68);
    g.addColorStop(0, "#7c4a2d");
    g.addColorStop(0.65, "#a36b49");
    g.addColorStop(1, "rgba(216,164,140,0)");
    ctx.fillStyle = g;
    ctx.beginPath();
    ctx.arc(240, 180, 68, 0, Math.PI * 2);
    ctx.fill();
  } else {
    const g = ctx.createRadialGradient(240, 180, 8, 240, 180, 58);
    g.addColorStop(0, "#991b1b");
    g.addColorStop(0.55, "#dc2626");
    g.addColorStop(0.85, "#e11d48");
    g.addColorStop(1, "rgba(216,164,140,0)");
    ctx.fillStyle = g;
    ctx.beginPath();
    ctx.arc(240, 180, 58, 0, Math.PI * 2);
    ctx.fill();
  }

  return new Promise((resolve) => {
    canvas.toBlob((blob) => {
      resolve(new File([blob], `sample_${kind}.png`, { type: "image/png" }));
    }, "image/png");
  });
}

async function loadSampleImage(kind = "mel") {
  if (kind === "mel") {
    try {
      const res = await fetch("/static/sample-lesion.jpg", { cache: "no-cache" });
      if (res.ok) {
        const blob = await res.blob();
        return new File([blob], "contoh_lesi_berpigmen.jpg", { type: blob.type || "image/jpeg" });
      }
    } catch (_) {
      // Fallback to synthetic generator if fetch fails
    }
  }
  return generateSyntheticSample(kind);
}

/* ---------- Live Input Image Preview ---------- */
const dropzone = $("#dropzone");
const imageInput = $("#imageInput");
const predictBtn = $("#predictBtn");
const inputPreviewCard = $("#inputPreviewCard");
const inputPreviewImg = $("#inputPreviewImg");

function setSelectedFile(file) {
  if (state.selectedPreviewUrl) URL.revokeObjectURL(state.selectedPreviewUrl);
  state.selectedFile = file;
  state.selectedPreviewUrl = URL.createObjectURL(file);

  inputPreviewImg.src = state.selectedPreviewUrl;
  inputPreviewImg.onload = () => {
    $("#inputResBadge").textContent = `${inputPreviewImg.naturalWidth}×${inputPreviewImg.naturalHeight} px`;
  };
  $("#inputFileName").textContent = file.name;
  $("#inputFileMeta").textContent = `${(file.size / 1024).toFixed(1)} KB • Siap diklasifikasi`;

  dropzone.classList.add("hidden");
  inputPreviewCard.classList.remove("hidden");
  triggerCardFlip(inputPreviewCard, "y");
  predictBtn.disabled = false;

  if (!state.lastPrediction) {
    $("#emptyStateTitle").textContent = `Citra "${file.name}" Siap Dianalisis`;
    $("#emptyStateDesc").innerHTML =
      'Klik tombol <strong>Jalankan Klasifikasi &amp; Grad-CAM</strong> di sebelah kiri untuk melihat hasil 7 kelas dan perbandingan citra interaktif.';
  }
}

function clearSelectedFile() {
  if (state.selectedPreviewUrl) URL.revokeObjectURL(state.selectedPreviewUrl);
  state.selectedFile = null;
  state.selectedPreviewUrl = null;
  imageInput.value = "";
  inputPreviewCard.classList.add("hidden");
  dropzone.classList.remove("hidden");
  predictBtn.disabled = true;
}

dropzone.addEventListener("click", () => imageInput.click());
$("#replaceImgBtn").addEventListener("click", () => imageInput.click());
$("#clearImgBtn").addEventListener("click", clearSelectedFile);

imageInput.addEventListener("change", (e) => {
  if (e.target.files?.[0]) setSelectedFile(e.target.files[0]);
});
dropzone.addEventListener("dragover", (e) => {
  e.preventDefault();
  dropzone.classList.add("dragover");
});
dropzone.addEventListener("dragleave", () => dropzone.classList.remove("dragover"));
dropzone.addEventListener("drop", (e) => {
  e.preventDefault();
  dropzone.classList.remove("dragover");
  if (e.dataTransfer.files?.[0]) setSelectedFile(e.dataTransfer.files[0]);
});

$$("[data-sample]").forEach((btn) => {
  btn.addEventListener("click", async () => {
    const file = await loadSampleImage(btn.dataset.sample);
    setSelectedFile(file);
    await runPrediction();
  });
});

/* ---------- Melanoma Threshold ---------- */
$("#melThreshold").addEventListener("input", (e) => {
  $("#melThresholdVal").textContent = `${e.target.value}%`;
  if (state.lastPrediction) {
    updateMelanomaAlert(state.lastPrediction.melanoma_screening.melanoma_probability, Number(e.target.value) / 100);
  }
});

function updateMelanomaAlert(melProb, threshold) {
  const alertOn = melProb >= threshold;
  const box = $("#melAlertBox");
  box.classList.toggle("alert-on", alertOn);
  box.classList.toggle("alert-off", !alertOn);
  $("#melAlertTitle").textContent = alertOn ? "⚠ Peringatan Skrining Melanoma" : "✓ Skrining Melanoma di Bawah Ambang";
  $("#melAlertVal").textContent = `${(melProb * 100).toFixed(2)}%`;
  $("#melAlertMsg").textContent = alertOn
    ? `Probabilitas melanoma (${(melProb * 100).toFixed(1)}%) ≥ ambang ${(threshold * 100).toFixed(0)}%. Disarankan evaluasi dermatolog segera.`
    : `Probabilitas melanoma (${(melProb * 100).toFixed(1)}%) di bawah ambang ${(threshold * 100).toFixed(0)}%.`;
}

/* ---------- Prediction Execution & History ---------- */
async function runPrediction() {
  if (!state.selectedFile) return;
  predictBtn.disabled = true;
  predictBtn.querySelector(".btn-label").textContent = "Memproses citra & Grad-CAM...";
  $("#loadingBar").classList.remove("hidden");

  const formData = new FormData();
  formData.append("file", state.selectedFile);
  formData.append("model_id", $("#modelSelect").value);
  formData.append("apply_preprocessing", $("#preprocToggle").checked ? "true" : "false");
  formData.append("melanoma_threshold", (Number($("#melThreshold").value) / 100).toString());

  try {
    const res = await fetch("/api/predict", { method: "POST", body: formData });
    if (!res.ok) {
      const err = await res.json().catch(() => ({ detail: res.statusText }));
      throw new Error(err.detail || "Gagal melakukan prediksi");
    }
    const data = await res.json();
    const entry = {
      id: Date.now().toString(),
      filename: state.selectedFile.name,
      data,
    };
    state.history.unshift(entry);
    if (state.history.length > 6) state.history.pop();
    state.activeHistoryId = entry.id;
    state.lastPrediction = data;

    renderHistory();
    renderPrediction(data);
  } catch (err) {
    alert(`Error: ${err.message}`);
  } finally {
    $("#loadingBar").classList.add("hidden");
    predictBtn.disabled = false;
    predictBtn.querySelector(".btn-label").textContent = "Jalankan Klasifikasi & Grad-CAM";
  }
}

predictBtn.addEventListener("click", runPrediction);

function renderHistory() {
  const section = $("#historySection");
  const strip = $("#historyStrip");
  if (!state.history.length) {
    section.classList.add("hidden");
    return;
  }
  section.classList.remove("hidden");
  $("#historyCount").textContent = String(state.history.length);

  strip.innerHTML = state.history
    .map(
      (item) => `
      <button type="button" class="history-item ${item.id === state.activeHistoryId ? "active" : ""}" data-hid="${item.id}" title="${item.filename} — ${item.data.top_prediction.code.toUpperCase()} (${item.data.top_prediction.percentage}%)">
        <img src="${item.data.images.original}" alt="${item.filename}" />
        <span>${item.data.top_prediction.code}</span>
      </button>`
    )
    .join("");

  strip.querySelectorAll(".history-item").forEach((btn) => {
    btn.addEventListener("click", () => {
      const found = state.history.find((h) => h.id === btn.dataset.hid);
      if (!found) return;
      state.activeHistoryId = found.id;
      state.lastPrediction = found.data;
      renderHistory();
      renderPrediction(found.data);
    });
  });
}

$("#clearHistoryBtn").addEventListener("click", () => {
  state.history = [];
  state.activeHistoryId = null;
  renderHistory();
});

/* ---------- Render Prediction & Interactive Stage ---------- */
function renderPrediction(data) {
  $("#emptyResultState").classList.add("hidden");
  const resEl = $("#resultContent");
  resEl.classList.remove("hidden", "result-animate-in");
  void resEl.offsetWidth;
  resEl.classList.add("result-animate-in");

  const modeLabel = data.mode === "pytorch" ? "PyTorch Real-Time" : "Mode Simulasi";
  $("#inferMeta").textContent = `${modeLabel} • ${data.inference_ms} ms • ${data.preprocessing_backend}`;

  const top = data.top_prediction;
  $("#topCode").textContent = top.code;
  $("#topName").textContent = `${top.name_id} (${top.name})`;
  $("#topConf").textContent = `${top.percentage.toFixed(1)}%`;
  $("#topDesc").textContent = top.description;
  $("#topRec").textContent = top.recommendation;

  // Animate SVG confidence ring (circumference = 2 * pi * 35 = 219.9)
  const ring = $("#confRingFg");
  const pct = Math.max(0, Math.min(100, top.percentage));
  ring.style.strokeDashoffset = String(219.9 * (1 - pct / 100));
  ring.style.stroke = top.risk === "critical" ? "#b91c1c" : top.risk === "high" ? "#b45309" : "#0f766e";

  const badge = $("#topRiskBadge");
  badge.textContent = top.category;
  badge.className = `risk-badge risk-${top.risk}`;

  updateMelanomaAlert(data.melanoma_screening.melanoma_probability, data.melanoma_screening.threshold);
  $("#hairCoverageText").textContent = `Estimasi artefak rambut (DullRazor): ${data.hair_coverage_pct}%`;

  // Populate 4-stage filmstrip thumbnails
  $("#thumbOriginal").src = data.images.original;
  $("#thumbPreproc").src = data.images.preprocessed;
  $("#thumbMask").src = data.images.hair_mask;
  $("#thumbGradcam").src = data.images.gradcam_overlay;

  // Render 7-class probability bars with smooth animated fill
  $("#probBars").innerHTML = data.predictions
    .map(
      (p) => `
      <div class="prob-item">
        <div class="prob-row-top">
          <span><strong>${p.code.toUpperCase()}</strong> &mdash; ${p.name_id}</span>
          <span class="mono-val">${p.percentage.toFixed(2)}%</span>
        </div>
        <div class="prob-track">
          <div class="prob-fill" data-target-w="${Math.max(p.percentage, 1.4)}" style="width:0%; background:${p.color};"></div>
        </div>
      </div>`
    )
    .join("");

  requestAnimationFrame(() => {
    $$("#probBars .prob-fill").forEach((bar) => {
      bar.style.width = `${bar.dataset.targetW}%`;
    });
  });

  updateVisualStage();
}

function setComparePosition(pct) {
  state.comparePct = pct;
  $("#compareCurtain").style.clipPath = `inset(0 0 0 ${pct}%)`;
  $("#compareDivider").style.left = `${pct}%`;
  $("#compareRange").value = String(pct);
}

function setZoom(level) {
  state.zoomLevel = level;
  $("#stageZoomLayer").style.transform = `scale(${level})`;
  $$(".zoom-btn[data-zoom]").forEach((b) => b.classList.toggle("active", Number(b.dataset.zoom) === level));
}

let stageFlipSwapTimer = null;

function setActiveView(view) {
  const changed = state.activeView !== view;
  state.activeView = view;
  $$(".vtab").forEach((b) => b.classList.toggle("active", b.dataset.view === view));
  $$(".film-item").forEach((f) => f.classList.toggle("active", f.dataset.view === view));

  if (changed && state.lastPrediction) {
    const stage = $("#imageStage");
    if (stageFlipSwapTimer) clearTimeout(stageFlipSwapTimer);
    if (stage) {
      stage.classList.remove("stage-switching");
      void stage.offsetWidth;
      stage.classList.add("stage-switching");
      stageFlipSwapTimer = setTimeout(() => {
        updateVisualStage();
      }, 135);
      return;
    }
  }
  updateVisualStage();
}

function updateVisualStage() {
  if (!state.lastPrediction) return;
  const imgs = state.lastPrediction.images;
  const baseImg = $("#stageBaseImg");
  const overlayImg = $("#stageOverlayImg");
  const opacityCtrl = $("#opacityCtrl");
  const curtain = $("#compareCurtain");
  const topImg = $("#compareTopImg");
  const divider = $("#compareDivider");
  const range = $("#compareRange");
  const lblLeft = $("#compareLabelLeft");
  const lblRight = $("#compareLabelRight");

  const isCompare = state.activeView === "compare_cam" || state.activeView === "compare_preproc";

  curtain.classList.toggle("hidden", !isCompare);
  divider.classList.toggle("hidden", !isCompare);
  range.classList.toggle("hidden", !isCompare);
  lblLeft.classList.toggle("hidden", !isCompare);
  lblRight.classList.toggle("hidden", !isCompare);

  if (isCompare) {
    baseImg.src = imgs.original;
    topImg.src = state.activeView === "compare_cam" ? imgs.gradcam_overlay : imgs.preprocessed;
    lblLeft.textContent = "Original";
    lblRight.textContent = state.activeView === "compare_cam" ? "Grad-CAM Overlay" : "DullRazor + CLAHE";
    overlayImg.classList.add("hidden");
    opacityCtrl.classList.add("hidden");
    setComparePosition(state.comparePct);
  } else if (state.activeView === "gradcam_overlay") {
    baseImg.src = state.lastPrediction.preprocessing_applied ? imgs.preprocessed : imgs.original;
    overlayImg.src = imgs.gradcam_heatmap;
    overlayImg.style.opacity = (Number($("#camOpacity").value) / 100).toString();
    overlayImg.classList.remove("hidden");
    opacityCtrl.classList.remove("hidden");
  } else {
    baseImg.src = imgs[state.activeView] || imgs.original;
    overlayImg.classList.add("hidden");
    opacityCtrl.classList.add("hidden");
  }
}

$$(".vtab").forEach((btn) => btn.addEventListener("click", () => setActiveView(btn.dataset.view)));
$$(".film-item").forEach((btn) => btn.addEventListener("click", () => setActiveView(btn.dataset.view)));

$("#compareRange").addEventListener("input", (e) => setComparePosition(Number(e.target.value)));

$("#camOpacity").addEventListener("input", (e) => {
  $("#camOpacityVal").textContent = `${e.target.value}%`;
  if (state.activeView === "gradcam_overlay") {
    $("#stageOverlayImg").style.opacity = (Number(e.target.value) / 100).toString();
  }
});

$$(".zoom-btn[data-zoom]").forEach((btn) => {
  btn.addEventListener("click", () => setZoom(Number(btn.dataset.zoom)));
});

$("#expandStageBtn").addEventListener("click", () => {
  if (!state.lastPrediction) return;
  const imgs = state.lastPrediction.images;
  const map = {
    compare_cam: [imgs.gradcam_overlay, "Grad-CAM Overlay"],
    compare_preproc: [imgs.preprocessed, "DullRazor Hair Removal + CLAHE"],
    gradcam_overlay: [imgs.gradcam_overlay, "Grad-CAM Overlay"],
    original: [imgs.original, "Citra Dermoskopi Original"],
    preprocessed: [imgs.preprocessed, "Hasil DullRazor + CLAHE"],
    hair_mask: [imgs.hair_mask, "Mask Deteksi Rambut (Black-Hat 17×17)"],
  };
  const [src, cap] = map[state.activeView] || [imgs.original, "Citra Dermoskopi"];
  openLightbox(src, cap);
});

/* ---------- Dashboard & Experiments ---------- */
function renderDashboard() {
  const runs = state.experiments;
  const best = runs.find((r) => r.run === "s2_m3") || runs[0];
  if (best) {
    $("#kpiGrid").innerHTML = `
      <div class="kpi-card">
        <div class="kpi-label">Proposed Model (Val Best)</div>
        <div class="kpi-value">${(best.val_macro_f1 * 100).toFixed(2)}%</div>
        <div class="kpi-sub">s2_m3 &bull; ConvNeXt-Tiny + Soft Attention</div>
      </div>
      <div class="kpi-card">
        <div class="kpi-label">Test Macro-F1</div>
        <div class="kpi-value">${(best.test_macro_f1 * 100).toFixed(2)}%</div>
        <div class="kpi-sub">95% CI: 65.5% – 76.6% (n = 1.502)</div>
      </div>
      <div class="kpi-card">
        <div class="kpi-label">Test Macro-AUC</div>
        <div class="kpi-value">${best.test_macro_auc.toFixed(4)}</div>
        <div class="kpi-sub">+0.0187 di atas Ref. Utama (0.9404)</div>
      </div>
      <div class="kpi-card">
        <div class="kpi-label">Test Accuracy / Infer</div>
        <div class="kpi-value">${(best.test_accuracy * 100).toFixed(2)}%</div>
        <div class="kpi-sub">${best.infer_ms} ms/citra &bull; ${best.params_M}M params</div>
      </div>
    `;
  }

  renderExperimentsChart();

  const tbody = $("#summaryTable tbody");
  tbody.innerHTML = runs
    .map((r) => {
      const isBest = r.run === "s2_m3";
      return `
        <tr class="clickable ${isBest ? "highlight-row" : ""}" data-run="${r.run}">
          <td><strong>${r.run}</strong> ${isBest ? '<span class="badge badge-success">Proposed</span>' : ""}</td>
          <td>${r.skenario}</td>
          <td>${r.model}</td>
          <td class="mono-val">${(r.val_macro_f1 * 100).toFixed(2)}%</td>
          <td class="mono-val">${(r.test_accuracy * 100).toFixed(2)}</td>
          <td class="mono-val">${(r.test_macro_precision * 100).toFixed(2)}</td>
          <td class="mono-val">${(r.test_macro_recall * 100).toFixed(2)}</td>
          <td class="mono-val"><strong>${(r.test_macro_f1 * 100).toFixed(2)}</strong></td>
          <td class="mono-val">${r.test_macro_auc.toFixed(4)}</td>
          <td class="mono-val">${r.params_M}</td>
          <td class="mono-val">${r.infer_ms}</td>
        </tr>`;
    })
    .join("");

  tbody.querySelectorAll("tr[data-run]").forEach((tr) => {
    tr.addEventListener("click", () => openRunInExplorer(tr.dataset.run));
  });

  if (state.overview) {
    $("#ablationTable tbody").innerHTML = state.overview.bootstrap_ablation
      .map((row) => {
        const sign = row.delta >= 0 ? "+" : "";
        const color = row.delta >= 0 ? "#047857" : "#b91c1c";
        return `
          <tr>
            <td>${row.factor}</td>
            <td>${row.context}</td>
            <td class="mono-val" style="color:${color}; font-weight:700">${sign}${row.delta.toFixed(4)}</td>
            <td class="mono-val">[${row.ci_low.toFixed(4)}, ${row.ci_high.toFixed(4)}]</td>
            <td>${row.significant ? '<span class="badge badge-success">Ya</span>' : '<span class="badge">Tidak</span>'}</td>
          </tr>`;
      })
      .join("");

    $("#sotaTable tbody").innerHTML = state.overview.sota_comparison
      .map((row) => `
        <tr class="${row.is_proposed ? "highlight-row" : ""}">
          <td><strong>${row.model}</strong></td>
          <td>${row.split}</td>
          <td class="mono-val">${row.accuracy !== null ? row.accuracy.toFixed(2) : "–"}</td>
          <td class="mono-val">${row.macro_f1.toFixed(4)}</td>
          <td class="mono-val">${row.macro_auc.toFixed(4)}</td>
          <td class="mono-val">${row.mel_recall !== null ? row.mel_recall.toFixed(1) + "%" : "–"}</td>
        </tr>`)
      .join("");

    $("#splitTable tbody").innerHTML = state.overview.split_distribution
      .map((row) => `
        <tr class="${row.dx === "TOTAL" ? "highlight-row" : ""}">
          <td><strong>${row.dx}</strong></td>
          <td class="mono-val">${row.train}</td>
          <td class="mono-val">${row.val}</td>
          <td class="mono-val">${row.test}</td>
          <td class="mono-val">${row.lesi_unik}</td>
        </tr>`)
      .join("");
  }
}

function renderExperimentsChart() {
  const runs = state.experiments;
  if (!runs.length) return;
  const metric = state.activeMetric;
  const scenarios = ["s1", "s2", "s3"];
  const scenLabels = { s1: "Skenario 1 (Original)", s2: "Skenario 2 (Augmentasi)", s3: "Skenario 3 (Preproc + Aug)" };
  const models = ["m1", "m2", "m3"];
  const modelColors = { m1: "#a1a1aa", m2: "#3b82f6", m3: "#15803d" };
  const modelNames = { m1: "M1: EfficientNet-B0", m2: "M2: EffNet-B0 + Soft Attn", m3: "M3: ConvNeXt-Tiny + Soft Attn" };

  const W = 860, H = 290, padL = 54, padR = 20, padT = 36, padB = 48;
  const plotW = W - padL - padR;
  const plotH = H - padT - padB;
  const minY = metric === "test_macro_auc" ? 0.88 : 0.55;
  const maxY = metric === "test_macro_auc" ? 1.0 : 0.90;

  const yPos = (v) => padT + plotH * (1 - (Math.max(minY, Math.min(maxY, v)) - minY) / (maxY - minY));

  let svg = `<svg viewBox="0 0 ${W} ${H}" style="width:100%; max-width:960px; display:block; margin:0 auto;">`;

  for (let i = 0; i <= 4; i++) {
    const val = minY + ((maxY - minY) * i) / 4;
    const y = yPos(val);
    svg += `<line x1="${padL}" y1="${y}" x2="${W - padR}" y2="${y}" stroke="#e2e8f0" stroke-dasharray="3,3" />`;
    svg += `<text x="${padL - 8}" y="${y + 4}" text-anchor="end" fill="#64748b" font-size="11" font-family="JetBrains Mono">${(val * 100).toFixed(0)}%</text>`;
  }

  const groupW = plotW / scenarios.length;
  const barW = 46;
  const gap = 12;

  scenarios.forEach((sc, si) => {
    const gx = padL + si * groupW + groupW / 2;
    svg += `<text x="${gx}" y="${H - 16}" text-anchor="middle" fill="#334155" font-size="12" font-weight="600">${scenLabels[sc]}</text>`;

    models.forEach((m, mi) => {
      const runId = `${sc}_${m}`;
      const r = runs.find((x) => x.run === runId);
      if (!r) return;
      const val = r[metric];
      const bx = gx - (models.length * barW + (models.length - 1) * gap) / 2 + mi * (barW + gap);
      const by = yPos(val);
      const bh = padT + plotH - by;
      const isProposed = runId === "s2_m3";

      const barDelay = (si * 3 + mi) * 36;
      svg += `
        <g class="bar-group" data-run="${runId}" style="cursor:pointer;">
          <rect class="svg-bar-anim" style="--bar-delay:${barDelay}ms" x="${bx}" y="${by}" width="${barW}" height="${bh}" rx="6" fill="${modelColors[m]}" opacity="${isProposed ? "1" : "0.88"}"
                stroke="${isProposed ? "#0f172a" : "none"}" stroke-width="${isProposed ? "1.5" : "0"}">
            <title>${runId}: ${(val * 100).toFixed(2)}% (klik untuk detail)</title>
          </rect>
          <text x="${bx + barW / 2}" y="${by - 6}" text-anchor="middle" fill="#0f172a" font-size="11" font-weight="700" font-family="JetBrains Mono">
            ${(val * 100).toFixed(1)}
          </text>
        </g>`;
    });
  });

  models.forEach((m, idx) => {
    const lx = padL + idx * 220;
    svg += `<rect x="${lx}" y="8" width="12" height="12" rx="3" fill="${modelColors[m]}" />`;
    svg += `<text x="${lx + 18}" y="18" fill="#334155" font-size="11.5" font-weight="500">${modelNames[m]}</text>`;
  });

  svg += `</svg>`;
  const container = $("#experimentsChart");
  container.innerHTML = svg;
  container.querySelectorAll(".bar-group").forEach((g) => {
    g.addEventListener("click", () => openRunInExplorer(g.dataset.run));
  });
}

$$("#metricSwitcher .btn-chip").forEach((btn) => {
  btn.addEventListener("click", () => {
    const changed = state.activeMetric !== btn.dataset.metric;
    $$("#metricSwitcher .btn-chip").forEach((b) => b.classList.remove("active"));
    btn.classList.add("active");
    state.activeMetric = btn.dataset.metric;
    renderExperimentsChart();
    if (changed) {
      triggerCardFlip($("#experimentsChart"), "x");
    }
  });
});

/* ---------- Run Explorer ---------- */
async function openRunInExplorer(runId) {
  $("#runSelect").value = runId;
  await switchTab("explorer");
  await loadRunDetail(runId, true);
}

async function loadRunDetail(runId, animateFlip = false) {
  const changed = state.currentRunId !== runId || animateFlip;
  state.currentRunId = runId;
  const res = await fetch(`/api/experiments/${runId}`);
  if (!res.ok) return;
  const data = await res.json();
  const m = data.metrics;

  $("#runKpiGrid").innerHTML = `
    <div class="kpi-card">
      <div class="kpi-label">Test Macro-F1</div>
      <div class="kpi-value">${(m.test.macro_f1 * 100).toFixed(2)}%</div>
      <div class="kpi-sub">Val Macro-F1: ${(m.val.macro_f1 * 100).toFixed(2)}% (Epoch ${m.best_epoch}/${m.epochs_run})</div>
    </div>
    <div class="kpi-card">
      <div class="kpi-label">Test Macro-AUC</div>
      <div class="kpi-value">${m.test.macro_auc.toFixed(4)}</div>
      <div class="kpi-sub">Specificity: ${(m.test.macro_specificity * 100).toFixed(2)}%</div>
    </div>
    <div class="kpi-card">
      <div class="kpi-label">Test Accuracy</div>
      <div class="kpi-value">${(m.test.accuracy * 100).toFixed(2)}%</div>
      <div class="kpi-sub">Weighted F1: ${(m.test.weighted_f1 * 100).toFixed(2)}%</div>
    </div>
    <div class="kpi-card">
      <div class="kpi-label">Biaya Komputasi</div>
      <div class="kpi-value">${m.params_M.toFixed(2)}M</div>
      <div class="kpi-sub">Train: ${m.train_time_min.toFixed(1)} mnt &bull; Infer: ${m.infer_ms_per_img.toFixed(2)} ms</div>
    </div>
  `;

  const { labels, matrix } = data.confusion_matrix;
  let cmHtml = `<table class="cm-table"><thead><tr><th>Aktual \\ Pred</th>${labels.map((l) => `<th>${l}</th>`).join("")}</tr></thead><tbody>`;
  matrix.forEach((row, ri) => {
    const rowSum = row.reduce((a, b) => a + b, 0) || 1;
    cmHtml += `<tr><th>${labels[ri]}</th>`;
    row.forEach((val, ci) => {
      const ratio = val / rowSum;
      const bg = ri === ci
        ? `rgba(21, 128, 61, ${0.14 + 0.78 * ratio})`
        : val > 0
        ? `rgba(185, 28, 28, ${0.08 + 0.65 * ratio})`
        : `#f8faf9`;
      const textCol = ratio > 0.45 ? "#ffffff" : "#1e293b";
      const cellDelay = (ri + ci) * 16;
      cmHtml += `<td class="cm-cell-anim" style="background:${bg}; color:${textCol}; --cell-delay:${cellDelay}ms;" title="Aktual ${labels[ri]} → Prediksi ${labels[ci]}: ${val} (${(ratio * 100).toFixed(1)}%)">${val}</td>`;
    });
    cmHtml += `</tr>`;
  });
  cmHtml += `</tbody></table>`;
  $("#cmHeatmap").innerHTML = cmHtml;

  $("#perClassTable tbody").innerHTML = data.per_class
    .map(
      (c) => `
      <tr>
        <td><strong>${c.cls}</strong></td>
        <td class="mono-val">${c.TP}</td>
        <td class="mono-val">${c.FP}</td>
        <td class="mono-val">${c.FN}</td>
        <td class="mono-val">${(c.precision * 100).toFixed(1)}</td>
        <td class="mono-val">${(c.recall * 100).toFixed(1)}</td>
        <td class="mono-val"><strong>${(c.f1 * 100).toFixed(1)}</strong></td>
        <td class="mono-val">${(c.specificity * 100).toFixed(1)}</td>
        <td class="mono-val">${c.auc.toFixed(3)}</td>
        <td class="mono-val">${c.support}</td>
      </tr>`
    )
    .join("");

  $("#runGallery").innerHTML = `
    <figure class="artifact-fig">
      <img src="${data.assets.curves}" alt="Kurva Training ${runId}" class="zoomable" />
      <figcaption>Kurva Training &amp; Validasi (${runId}) — Best Epoch ${m.best_epoch}</figcaption>
    </figure>
    <figure class="artifact-fig">
      <img src="${data.assets.confusion_matrix}" alt="Confusion Matrix ${runId}" class="zoomable" />
      <figcaption>Confusion Matrix Data Uji (${runId})</figcaption>
    </figure>
    <figure class="artifact-fig">
      <img src="${data.assets.roc}" alt="Kurva ROC ${runId}" class="zoomable" />
      <figcaption>Kurva ROC One-vs-Rest 7 Kelas (${runId})</figcaption>
    </figure>
  `;

  if (changed) {
    triggerCardFlip($("#cmHeatmap")?.closest(".subcard"), "y");
    triggerCardFlip($("#perClassTable")?.closest(".subcard"), "y");
  }
}

$("#runSelect").addEventListener("change", (e) => loadRunDetail(e.target.value, true));

/* ---------- Bootstrap App ---------- */
async function init() {
  const [statusRes, overviewRes, expRes] = await Promise.all([
    fetch("/api/status"),
    fetch("/api/overview"),
    fetch("/api/experiments"),
  ]);

  const status = await statusRes.json();
  state.overview = await overviewRes.json();
  const expData = await expRes.json();
  state.experiments = expData.runs || [];

  const pill = $("#engineStatusPill");
  const isPytorch = status.mode === "pytorch";
  pill.classList.toggle("pytorch", isPytorch);
  $("#engineStatusText").textContent = isPytorch
    ? `PyTorch Active (${status.available_weights.length} bobot)`
    : "Mode Simulasi (Siap .pt)";
  $("#modeChip").textContent = isPytorch ? "PyTorch Real-Time" : "Mode Simulasi";
  $("#setupModeBadge").textContent = isPytorch ? "PyTorch Active" : "Mode Simulasi";

  $("#envStatusList").innerHTML = `
    <span class="pastel-pill pill-lavender">PyTorch: ${status.torch_available ? "Terpasang ✓" : "Belum terpasang"}</span>
    <span class="pastel-pill pill-mint">OpenCV: ${status.opencv_available ? "Terpasang ✓" : "Fallback PIL"}</span>
    <span class="pastel-pill pill-sky">Bobot .pt: ${status.available_weights.length ? status.available_weights.join(", ") : "Belum ada"}</span>
  `;

  if (Array.isArray(status.models) && status.models.length) {
    const modelSel = $("#modelSelect");
    if (modelSel) {
      const prevVal = modelSel.value || "s2_m3";
      modelSel.innerHTML = status.models
        .map(
          (m) =>
            `<option value="${m.run_id}">${m.label}${m.has_weights && status.torch_available ? " • [PyTorch Asli .pt]" : " • [Simulasi]"}</option>`
        )
        .join("");
      modelSel.value = prevVal;
    }
  }

  const runSelect = $("#runSelect");
  runSelect.innerHTML = state.experiments
    .map((r) => `<option value="${r.run}">${r.run} — ${r.skenario} | ${r.model}</option>`)
    .join("");
  runSelect.value = state.overview.best_run || "s2_m3";

  renderDashboard();
  await loadRunDetail(runSelect.value);
  requestAnimationFrame(updateNavGlidePills);

  initAutoDemo();
  if (new URLSearchParams(window.location.search).get("autodemo") === "1") {
    setTimeout(() => startAutoDemo(0), 500);
  }
}

/* =========================================================================
   AUTO DEMO ORCHESTRATOR — 4-Bab Structured Demo (105s / 01:45 < 01:50 Max)
   Includes Smooth Camera Focus Zoom-In & 3D Interface Flip Choreography
   ========================================================================= */
const DEMO_ABORT = Symbol("DEMO_ABORT");

const demoState = {
  running: false,
  paused: false,
  finished: false,
  token: 0,
  stepIndex: 0,
  stepElapsedMs: 0,
};

const cameraState = {
  enabled: true,
  scale: 1,
  tx: 0,
  ty: 0,
};

function formatMMSS(ms) {
  const totalSec = Math.max(0, Math.round(ms / 1000));
  const m = Math.floor(totalSec / 60);
  const s = totalSec % 60;
  return `${String(m).padStart(2, "0")}:${String(s).padStart(2, "0")}`;
}

function clearDemoSpotlights() {
  $$(".demo-spotlight").forEach((el) => el.classList.remove("demo-spotlight"));
}

function resolveElements(items) {
  const out = [];
  items.flat().forEach((item) => {
    if (!item) return;
    const el = typeof item === "string" ? $(item) : item;
    if (el) out.push(el);
  });
  return out;
}

function setDemoSpotlight(...elementsOrSelectors) {
  clearDemoSpotlights();
  resolveElements(elementsOrSelectors).forEach((el) => el.classList.add("demo-spotlight"));
}

function getUsableViewport() {
  const top = 72;
  const bottom = Math.max(top + 240, window.innerHeight - 122);
  const h = bottom - top;
  const w = Math.max(300, window.innerWidth - 48);
  return {
    top,
    bottom,
    w,
    h,
    cx: window.innerWidth / 2,
    cy: top + h / 2,
  };
}

function getElementsDocUnionBox(els) {
  const S = cameraState.scale || 1;
  const tx = cameraState.tx || 0;
  const ty = cameraState.ty || 0;
  const sy = window.scrollY;

  let minX = Infinity;
  let minY = Infinity;
  let maxX = -Infinity;
  let maxY = -Infinity;

  els.forEach((el) => {
    const r = el.getBoundingClientRect();
    if (r.width === 0 && r.height === 0) return;
    const x = (r.left - tx) / S;
    const y = (r.top + sy - ty) / S;
    const w = r.width / S;
    const h = r.height / S;
    minX = Math.min(minX, x);
    minY = Math.min(minY, y);
    maxX = Math.max(maxX, x + w);
    maxY = Math.max(maxY, y + h);
  });

  if (!Number.isFinite(minX)) return null;
  const w = Math.max(1, maxX - minX);
  const h = Math.max(1, maxY - minY);
  return { x: minX, y: minY, w, h, cx: minX + w / 2, cy: minY + h / 2 };
}

function applyCameraTransform(scale, tx, ty) {
  const stage = $("#demoCameraStage");
  cameraState.scale = scale;
  cameraState.tx = tx;
  cameraState.ty = ty;
  if (!stage) return;

  if (Math.abs(scale - 1) < 0.002 && Math.abs(tx) < 0.5 && Math.abs(ty) < 0.5) {
    cameraState.scale = 1;
    cameraState.tx = 0;
    cameraState.ty = 0;
    stage.style.transform = "";
    document.body.classList.remove("autodemo-zooming");
  } else {
    document.body.classList.add("autodemo-zooming");
    stage.style.transform = `translate3d(${tx.toFixed(2)}px, ${ty.toFixed(2)}px, 0) scale(${scale.toFixed(4)})`;
  }
}

function resetDemoCameraInstant() {
  applyCameraTransform(1, 0, 0);
}

function animateCameraToTarget(targets, { zoom = 1.24, durationMs = 620, token, countTime = true } = {}) {
  const els = resolveElements([targets]);
  const box = els.length ? getElementsDocUnionBox(els) : null;
  const vp = getUsableViewport();
  const stageEl = $("#demoCameraStage");
  const unzoomedDocH = stageEl ? stageEl.offsetHeight : document.documentElement.scrollHeight;
  const maxScroll = Math.max(0, unzoomedDocH - window.innerHeight);

  const startScale = cameraState.scale;
  const startTx = cameraState.tx;
  const startTy = cameraState.ty;
  const startScroll = window.scrollY;

  const startCx = (vp.cx - startTx) / startScale;
  const startCy = (vp.cy + startScroll - startTy) / startScale;

  let targetScale = 1;
  let targetScroll = startScroll;
  let targetCx = window.innerWidth / 2;
  let targetCy = startScroll + vp.cy;

  if (box) {
    targetScroll = Math.max(0, Math.min(maxScroll, box.cy - vp.cy));
    if (cameraState.enabled && zoom > 1.01) {
      const isWide = box.w > vp.w * 0.76;
      const fitW = (vp.w * (isWide ? 1.05 : 0.90)) / box.w;
      const fitH = (vp.h * 0.88) / box.h;
      const minDesired = isWide ? 1.13 : 1.16;
      targetScale = Math.max(1.0, Math.min(zoom, Math.max(minDesired, Math.min(zoom, fitW)), fitH));
      if (targetScale > 1.02) {
        targetCx = box.cx;
        targetCy = box.cy;
      } else {
        targetScale = 1;
        targetCx = window.innerWidth / 2;
        targetCy = targetScroll + vp.cy;
      }
    } else {
      targetScale = 1;
      targetCx = window.innerWidth / 2;
      targetCy = targetScroll + vp.cy;
    }
  } else {
    targetScale = 1;
    targetCx = window.innerWidth / 2;
    targetCy = targetScroll + vp.cy;
  }

  if (durationMs <= 0) {
    window.scrollTo(0, targetScroll);
    const tx = targetScale === 1 ? 0 : vp.cx - targetCx * targetScale;
    const ty = targetScale === 1 ? 0 : vp.cy + targetScroll - targetCy * targetScale;
    applyCameraTransform(targetScale, tx, ty);
    return Promise.resolve();
  }

  return new Promise((resolve, reject) => {
    let elapsed = 0;
    let lastTick = performance.now();

    function frame(now) {
      if (token !== undefined && demoState.token !== token) {
        reject(DEMO_ABORT);
        return;
      }
      const dt = now - lastTick;
      lastTick = now;

      if (!demoState.paused || !countTime) {
        const consumed = Math.min(durationMs - elapsed, dt);
        elapsed += consumed;
        if (countTime) {
          demoState.stepElapsedMs += consumed;
          updateDemoHudProgress();
        }

        const t = Math.min(1, elapsed / durationMs);
        const eased = t < 0.5 ? 4 * t * t * t : 1 - Math.pow(-2 * t + 2, 3) / 2;

        const curScale = startScale + (targetScale - startScale) * eased;
        const curScroll = startScroll + (targetScroll - startScroll) * eased;
        const curCx = startCx + (targetCx - startCx) * eased;
        const curCy = startCy + (targetCy - startCy) * eased;

        window.scrollTo(0, curScroll);
        if (t >= 1 && Math.abs(targetScale - 1) < 0.002) {
          applyCameraTransform(1, 0, 0);
        } else {
          const curTx = vp.cx - curCx * curScale;
          const curTy = vp.cy + curScroll - curCy * curScale;
          applyCameraTransform(curScale, curTx, curTy);
        }
      }

      if (elapsed >= durationMs) {
        resolve();
      } else {
        requestAnimationFrame(frame);
      }
    }

    requestAnimationFrame(frame);
  });
}

function hideDemoCursor() {
  const cur = $("#demoCursor");
  if (cur) cur.classList.add("hidden");
}

async function demoPointAt(selectorOrEl, { click = true, waitMs = 420, token } = {}) {
  const el = typeof selectorOrEl === "string" ? $(selectorOrEl) : selectorOrEl;
  const cur = $("#demoCursor");
  if (!el || !cur) return;

  const rect = el.getBoundingClientRect();
  if (rect.width === 0 && rect.height === 0) return;

  const cx = Math.min(window.innerWidth - 28, Math.max(16, rect.left + rect.width * 0.52));
  const cy = Math.min(window.innerHeight - 122, Math.max(16, rect.top + rect.height * 0.54));

  cur.classList.remove("hidden", "clicking");
  cur.style.transform = `translate3d(${cx.toFixed(1)}px, ${cy.toFixed(1)}px, 0)`;

  if (waitMs > 0) {
    await demoWait(waitMs, token);
  }
  if (click) {
    cur.classList.remove("clicking");
    void cur.offsetWidth;
    cur.classList.add("clicking");
  }
}

const DEMO_STEPS = [
  /* ==================== BAB I: PENGANTAR & METODOLOGI ==================== */
  {
    phase: "Bab I • Pengantar",
    title: "Konteks Riset HAM10000 & Disclaimer Medis",
    durationMs: 9000,
    caption:
      "Prototipe riset klasifikasi 7 kelas lesi kulit HAM10000 (Informatika UMM). Fokus awal pada etika: sistem ini studi komputasi skrining awal, bukan pengganti diagnosis dokter.",
    run: async (ctx) => {
      $("#lightbox").classList.add("hidden");
      await switchTab("screening");
      await ctx.focus(".hero-section", { zoom: 1.12, ms: 560, spotlight: true });
      await ctx.wait(3100);

      await ctx.focus("#disclaimerBanner", { zoom: 1.2, ms: 680, spotlight: true });
      await demoPointAt("#disclaimerBanner", { click: false, waitMs: 440, token: ctx.token });
      await ctx.waitRemaining();
    },
  },
  {
    phase: "Bab I • Metodologi",
    title: "Protokol Split Tingkat Lesi & 3 Arsitektur Model",
    durationMs: 11000,
    caption:
      "Mencegah kebocoran data lewat split berstrata 7.470 lesi unik (70/15/15), serta membandingkan M1 EfficientNet-B0, M2 + Soft Attention, dan M3 ConvNeXt-Tiny + Soft Attention.",
    run: async (ctx) => {
      await ctx.flipToTab("research");

      const splitCard = $("#splitTable")?.closest(".subcard");
      await ctx.focus(splitCard, { zoom: 1.26, ms: 640, spotlight: true });
      await demoPointAt(splitCard, { click: false, waitMs: 420, token: ctx.token });
      await ctx.wait(3100);

      await ctx.focus(".arch-proposed", { zoom: 1.32, ms: 680, spotlight: true });
      await demoPointAt(".arch-proposed", { click: false, waitMs: 420, token: ctx.token });
      await ctx.waitRemaining();
    },
  },

  /* ==================== BAB II: EVALUASI 9 EKSPERIMEN ==================== */
  {
    phase: "Bab II • Evaluasi",
    title: "Dashboard 9 Eksperimen & Grafik S1–S3 × M1–M3",
    durationMs: 11000,
    caption:
      "Evaluasi pada 1.502 citra uji: Proposed Model s2_m3 meraih Val Macro-F1 73,58%, Test Macro-F1 71,79%, dan Macro-AUC 0,9591. Klik metrik memutar tampilan grafik secara interaktif.",
    run: async (ctx) => {
      await ctx.flipToTab("dashboard");

      await ctx.focus("#kpiGrid", { zoom: 1.18, ms: 620, spotlight: true });
      await ctx.wait(2800);

      const chartCard = $("#experimentsChart")?.closest(".subcard");
      await ctx.focus(chartCard, { zoom: 1.18, ms: 640, spotlight: true });

      const aucBtn = $('#metricSwitcher .btn-chip[data-metric="test_macro_auc"]');
      if (aucBtn) {
        await demoPointAt(aucBtn, { click: true, waitMs: 450, token: ctx.token });
        aucBtn.click();
        await ctx.wait(2100);
      }
      const f1Btn = $('#metricSwitcher .btn-chip[data-metric="test_macro_f1"]');
      if (f1Btn) {
        await demoPointAt(f1Btn, { click: true, waitMs: 450, token: ctx.token });
        f1Btn.click();
      }
      await ctx.waitRemaining();
    },
  },
  {
    phase: "Bab II • Evaluasi",
    title: "Tabel Ringkasan 9 Run, Uji Ablasi Bootstrap & SOTA",
    durationMs: 10000,
    caption:
      "Menyorot baris Proposed s2_m3 pada summary.csv, hasil signifikansi Paired Lesion-Level Bootstrap (2.000 resamples, 95% CI), serta perbandingan literatur HAM10000.",
    run: async (ctx) => {
      if (state.activeTab !== "dashboard") await switchTab("dashboard");

      const summaryCard = $("#summaryTable")?.closest(".subcard");
      await ctx.focus(summaryCard, { zoom: 1.18, ms: 620, spotlight: true });
      const bestRow = $('#summaryTable tr[data-run="s2_m3"]');
      if (bestRow) {
        await demoPointAt(bestRow, { click: false, waitMs: 450, token: ctx.token });
      }
      await ctx.wait(3400);

      const ablationCard = $("#ablationTable")?.closest(".subcard");
      const sotaCard = $("#sotaTable")?.closest(".subcard");
      await ctx.focus([ablationCard, sotaCard], { zoom: 1.16, ms: 640, spotlight: true });
      await demoPointAt(ablationCard, { click: false, waitMs: 420, token: ctx.token });
      await ctx.waitRemaining();
    },
  },
  {
    phase: "Bab II • Per-Kelas",
    title: "Confusion Matrix 7×7, Per-Kelas & Kurva ROC",
    durationMs: 12000,
    caption:
      "Analisis mendalam performa tiap kelas pada s2_m3, perbandingan flip cepat dengan Baseline s1_m1, serta kurva ROC One-vs-Rest 7 kelas.",
    run: async (ctx) => {
      await ctx.flipToTab("explorer");
      $("#runSelect").value = "s2_m3";
      await ctx.exec(() => loadRunDetail("s2_m3", false));

      const cmCard = $("#cmHeatmap")?.closest(".subcard");
      const pcCard = $("#perClassTable")?.closest(".subcard");
      await ctx.focus(cmCard, { zoom: 1.26, ms: 620, spotlight: true });
      setDemoSpotlight(cmCard, pcCard);
      await ctx.wait(2500);

      await ctx.focus(".explorer-head", { zoom: 1.14, ms: 520, spotlight: false });
      await demoPointAt("#runSelect", { click: true, waitMs: 400, token: ctx.token });
      $("#runSelect").value = "s1_m1";
      await ctx.exec(() => loadRunDetail("s1_m1", true));
      await ctx.focus([cmCard, pcCard], { zoom: 1.15, ms: 520, spotlight: true });
      await ctx.wait(1700);

      $("#runSelect").value = "s2_m3";
      await ctx.exec(() => loadRunDetail("s2_m3", true));
      await ctx.wait(900);

      const galleryCard = $("#runGallery")?.closest(".subcard");
      await ctx.focus(galleryCard, { zoom: 1.18, ms: 620, spotlight: true });
      await ctx.waitRemaining();
    },
  },

  /* ==================== BAB III: DEMO LIVE CITRA CONTOH ==================== */
  {
    phase: "Bab III • Demo Live",
    title: "Input Citra Lesi Contoh & Klasifikasi 7 Kelas",
    durationMs: 12000,
    caption:
      "Memasukkan citra lesi berpigmen contoh ke Proposed Model s2_m3, menampilkan Live Preview, lalu menyorot output estimasi tertinggi (MEL) & distribusi softmax 7 kelas.",
    run: async (ctx) => {
      await ctx.flipToTab("screening");
      $("#modelSelect").value = "s2_m3";
      $("#preprocToggle").checked = false;
      $("#melThreshold").value = "35";
      $("#melThresholdVal").textContent = "35%";

      await ctx.focus(".pane-sidebar", { zoom: 1.24, ms: 620, spotlight: true });
      await demoPointAt('[data-sample="mel"]', { click: true, waitMs: 460, token: ctx.token });

      await ctx.exec(async () => {
        const sampleFile = await loadSampleImage("mel");
        ctx.checkAbort();
        setSelectedFile(sampleFile);
      });
      await ctx.focus("#inputPreviewCard", { zoom: 1.32, ms: 560, spotlight: true });
      await ctx.wait(1300);

      await ctx.focus("#predictBtn", { zoom: 1.26, ms: 480, spotlight: false });
      await demoPointAt("#predictBtn", { click: true, waitMs: 420, token: ctx.token });
      await ctx.exec(() => runPrediction());

      await ctx.focus("#topPredBox", { zoom: 1.28, ms: 640, spotlight: true });
      await ctx.wait(2100);

      await ctx.focus(".probs-panel", { zoom: 1.28, ms: 620, spotlight: true });
      await ctx.waitRemaining();
    },
  },
  {
    phase: "Bab III • Demo Live",
    title: "Visualisasi Grad-CAM Interaktif & Zoom Detail Lesi",
    durationMs: 12000,
    caption:
      "Zoom fokus ke panggung inspeksi citra: menggeser Split-Slider (Asli vs Grad-CAM) untuk menginspeksi area pigmen gelap asimetris yang diaktivasi model, disertai pembesaran 1.5×–2×.",
    run: async (ctx) => {
      if (!state.lastPrediction) {
        const sampleFile = await loadSampleImage("mel");
        setSelectedFile(sampleFile);
        await runPrediction();
      }
      ctx.checkAbort();
      setActiveView("compare_cam");
      setZoom(1);

      await ctx.focus(".visual-panel", { zoom: 1.3, ms: 660, spotlight: true });
      await demoPointAt("#imageStage", { click: false, waitMs: 400, token: ctx.token });

      await ctx.tween(50, 14, 1700, (v) => setComparePosition(Math.round(v)));
      await ctx.tween(14, 86, 2200, (v) => setComparePosition(Math.round(v)));
      await ctx.tween(86, 48, 1200, (v) => setComparePosition(Math.round(v)));

      await demoPointAt('.zoom-btn[data-zoom="1.5"]', { click: true, waitMs: 400, token: ctx.token });
      setZoom(1.5);
      await ctx.wait(1200);

      await demoPointAt('.zoom-btn[data-zoom="2"]', { click: true, waitMs: 380, token: ctx.token });
      setZoom(2);
      await ctx.wait(1300);

      setZoom(1);
      await ctx.waitRemaining();
    },
  },
  {
    phase: "Bab III • Demo Live",
    title: "Preprocessing DullRazor Hair Removal + CLAHE",
    durationMs: 12000,
    caption:
      "Mengaktifkan DullRazor (Black-Hat 17×17 + Telea Inpainting) & CLAHE LAB, memutar tampilan ke perbandingan preprocessing serta peta deteksi artefak.",
    run: async (ctx) => {
      if (state.activeTab !== "screening") await switchTab("screening");
      if (!state.selectedFile) {
        const sampleFile = await loadSampleImage("mel");
        setSelectedFile(sampleFile);
      }

      await ctx.focus(".toggle-row", { zoom: 1.34, ms: 620, spotlight: true });
      await demoPointAt(".toggle-row .switch", { click: true, waitMs: 460, token: ctx.token });
      $("#preprocToggle").checked = true;
      await ctx.exec(() => runPrediction());

      await ctx.focus(".visual-panel", { zoom: 1.3, ms: 640, spotlight: true });
      await demoPointAt('.vtab[data-view="compare_preproc"]', { click: true, waitMs: 440, token: ctx.token });
      setActiveView("compare_preproc");

      await ctx.tween(50, 15, 1600, (v) => setComparePosition(Math.round(v)));
      await ctx.tween(15, 86, 1900, (v) => setComparePosition(Math.round(v)));
      await ctx.tween(86, 50, 1000, (v) => setComparePosition(Math.round(v)));

      await demoPointAt('.vtab[data-view="hair_mask"]', { click: true, waitMs: 420, token: ctx.token });
      setActiveView("hair_mask");
      await ctx.wait(1900);

      await demoPointAt('.vtab[data-view="compare_cam"]', { click: true, waitMs: 380, token: ctx.token });
      setActiveView("compare_cam");
      await ctx.waitRemaining();
    },
  },
  {
    phase: "Bab III • Demo Live",
    title: "Kontrol Sensitivitas Ambang Skrining Melanoma",
    durationMs: 9000,
    caption:
      "Menyesuaikan slider ambang melanoma secara langsung (35% → 75% → 35%) untuk memperlihatkan respons indikator peringatan skrining terhadap batas sensitivitas.",
    run: async (ctx) => {
      if (state.activeTab !== "screening") await switchTab("screening");

      await ctx.focus([".controls-stack", "#melAlertBox"], { zoom: 1.2, ms: 620, spotlight: false });
      setDemoSpotlight("#melAlertBox", ".controls-stack");
      await demoPointAt("#melThreshold", { click: false, waitMs: 420, token: ctx.token });

      await ctx.tween(35, 75, 1800, (v) => {
        const rounded = Math.round(v / 5) * 5;
        $("#melThreshold").value = String(rounded);
        $("#melThresholdVal").textContent = `${rounded}%`;
        if (state.lastPrediction) {
          updateMelanomaAlert(state.lastPrediction.melanoma_screening.melanoma_probability, rounded / 100);
        }
      });

      await ctx.focus("#melAlertBox", { zoom: 1.32, ms: 540, spotlight: true });
      await ctx.wait(1400);

      await ctx.tween(75, 35, 1600, (v) => {
        const rounded = Math.round(v / 5) * 5;
        $("#melThreshold").value = String(rounded);
        $("#melThresholdVal").textContent = `${rounded}%`;
        if (state.lastPrediction) {
          updateMelanomaAlert(state.lastPrediction.melanoma_screening.melanoma_probability, rounded / 100);
        }
      });
      await ctx.waitRemaining();
    },
  },

  /* ==================== BAB IV: PENUTUP & RINGKASAN ==================== */
  {
    phase: "Bab IV • Penutup",
    title: "Ringkasan Akhir & Pengingat Batas Non-Klinis",
    durationMs: 7000,
    caption:
      "Demo selesai! DermaScan mengintegrasikan evaluasi 9 eksperimen bebas kebocoran (Macro-AUC 0,9591) dengan visualisasi Grad-CAM transparan sebagai prototipe akademik.",
    run: async (ctx) => {
      if (state.activeTab !== "screening") await switchTab("screening");
      setActiveView("compare_cam");
      hideDemoCursor();
      await ctx.focus("#workspace", { zoom: 1.0, ms: 780, spotlight: false });
      setDemoSpotlight("#disclaimerBanner", "#topPredBox");
      await ctx.waitRemaining();
    },
  },
];

const DEMO_TOTAL_MS = DEMO_STEPS.reduce((acc, s) => acc + s.durationMs, 0); // 105,000 ms (01:45)

function getCumulativeBeforeStep(idx) {
  let sum = 0;
  for (let i = 0; i < idx; i++) sum += DEMO_STEPS[i].durationMs;
  return sum;
}

function updateDemoHudProgress() {
  const step = DEMO_STEPS[demoState.stepIndex];
  const baseMs = getCumulativeBeforeStep(demoState.stepIndex);
  const clampedStepMs = step ? Math.min(step.durationMs, demoState.stepElapsedMs) : 0;
  const currentMs = demoState.finished ? DEMO_TOTAL_MS : Math.min(DEMO_TOTAL_MS, baseMs + clampedStepMs);
  const pct = (currentMs / DEMO_TOTAL_MS) * 100;

  $("#demoProgressBar").style.width = `${pct.toFixed(2)}%`;
  $("#demoTimerText").textContent = `${formatMMSS(currentMs)} / ${formatMMSS(DEMO_TOTAL_MS)}`;
}

function syncDemoButtonsState() {
  const badge = $("#demoLiveBadge");
  const stateLbl = $("#demoStateLabel");
  const pauseBtn = $("#demoPauseBtn");
  const topBtn = $("#topAutoDemoBtn");
  const zoomBtn = $("#demoZoomToggleBtn");

  if (zoomBtn) {
    zoomBtn.classList.toggle("active", cameraState.enabled);
    zoomBtn.innerHTML = `&#128269; Auto-Zoom: ${cameraState.enabled ? "ON" : "OFF"}`;
  }

  if (demoState.finished) {
    badge.className = "autodemo-live-pill finished";
    stateLbl.textContent = "SELESAI";
    pauseBtn.innerHTML = "&#8635;";
    pauseBtn.title = "Putar ulang Auto Demo";
    topBtn?.classList.remove("is-running");
  } else if (demoState.paused) {
    badge.className = "autodemo-live-pill paused";
    stateLbl.textContent = "DIJEDA";
    pauseBtn.innerHTML = "&#9654;";
    pauseBtn.title = "Lanjutkan Auto Demo";
    topBtn?.classList.add("is-running");
  } else if (demoState.running) {
    badge.className = "autodemo-live-pill";
    stateLbl.textContent = "AUTO DEMO";
    pauseBtn.innerHTML = "&#10074;&#10074;";
    pauseBtn.title = "Jeda Auto Demo";
    topBtn?.classList.add("is-running");
  } else {
    topBtn?.classList.remove("is-running");
  }
}

function demoWait(ms, token) {
  if (ms <= 0) {
    if (demoState.token !== token) throw DEMO_ABORT;
    return Promise.resolve();
  }
  return new Promise((resolve, reject) => {
    let remaining = ms;
    let lastTick = performance.now();

    function frame(now) {
      if (demoState.token !== token) {
        reject(DEMO_ABORT);
        return;
      }
      const dt = now - lastTick;
      lastTick = now;

      if (!demoState.paused) {
        const consumed = Math.min(remaining, dt);
        remaining -= consumed;
        demoState.stepElapsedMs += consumed;
        updateDemoHudProgress();
      }

      if (remaining <= 0) {
        resolve();
      } else {
        requestAnimationFrame(frame);
      }
    }

    requestAnimationFrame(frame);
  });
}

function demoTween(fromVal, toVal, durationMs, onUpdate, token) {
  return new Promise((resolve, reject) => {
    let elapsed = 0;
    let lastTick = performance.now();

    function frame(now) {
      if (demoState.token !== token) {
        reject(DEMO_ABORT);
        return;
      }
      const dt = now - lastTick;
      lastTick = now;

      if (!demoState.paused) {
        const consumed = Math.min(durationMs - elapsed, dt);
        elapsed += consumed;
        demoState.stepElapsedMs += consumed;
        updateDemoHudProgress();

        const t = Math.min(1, elapsed / durationMs);
        const eased = t < 0.5 ? 4 * t * t * t : 1 - Math.pow(-2 * t + 2, 3) / 2;
        onUpdate(fromVal + (toVal - fromVal) * eased);
      }

      if (elapsed >= durationMs) {
        resolve();
      } else {
        requestAnimationFrame(frame);
      }
    }

    requestAnimationFrame(frame);
  });
}

async function startAutoDemo(startIndex = 0) {
  const token = ++demoState.token;
  demoState.running = true;
  demoState.paused = false;
  demoState.finished = false;
  demoState.stepIndex = Math.max(0, Math.min(DEMO_STEPS.length - 1, startIndex));

  document.body.classList.add("autodemo-active");
  $("#autoDemoHud").classList.remove("hidden");
  syncDemoButtonsState();

  try {
    for (let idx = demoState.stepIndex; idx < DEMO_STEPS.length; idx++) {
      if (demoState.token !== token) throw DEMO_ABORT;
      const step = DEMO_STEPS[idx];
      demoState.stepIndex = idx;
      demoState.stepElapsedMs = 0;

      const phaseEl = $("#demoPhaseTag");
      if (phaseEl) phaseEl.textContent = step.phase;
      $("#demoStepCounter").textContent = `Langkah ${idx + 1}/${DEMO_STEPS.length}`;
      $("#demoStepTitle").textContent = step.title;
      $("#demoStepCaption").textContent = step.caption;
      updateDemoHudProgress();

      const ctx = {
        token,
        checkAbort() {
          if (demoState.token !== token) throw DEMO_ABORT;
        },
        async exec(asyncFn) {
          const t0 = performance.now();
          const res = await asyncFn();
          if (demoState.token !== token) throw DEMO_ABORT;
          const elapsed = Math.max(0, performance.now() - t0);
          demoState.stepElapsedMs = Math.min(step.durationMs, demoState.stepElapsedMs + Math.min(elapsed, 1200));
          updateDemoHudProgress();
          return res;
        },
        async wait(ms) {
          const left = Math.max(0, step.durationMs - demoState.stepElapsedMs);
          await demoWait(Math.min(ms, left), token);
        },
        async tween(fromVal, toVal, ms, fn) {
          const left = Math.max(120, step.durationMs - demoState.stepElapsedMs);
          await demoTween(fromVal, toVal, Math.min(ms, left), fn, token);
        },
        async focus(targets, { zoom = 1.24, ms = 620, spotlight = true } = {}) {
          if (spotlight) setDemoSpotlight(targets);
          const left = Math.max(0, step.durationMs - demoState.stepElapsedMs);
          await animateCameraToTarget(targets, {
            zoom,
            durationMs: Math.min(ms, left),
            token,
            countTime: true,
          });
        },
        async flipToTab(tabName) {
          if (state.activeTab === tabName) return;
          // Frame the window tab bar cleanly at 1.0x so the full 3D Flip is visible
          const leftBefore = Math.max(0, step.durationMs - demoState.stepElapsedMs);
          await animateCameraToTarget(".window-bar", {
            zoom: 1.0,
            durationMs: Math.min(480, leftBefore),
            token,
            countTime: true,
          });
          const tabBtn = $(`.nav-tab[data-tab="${tabName}"]`);
          if (tabBtn) {
            await demoPointAt(tabBtn, { click: true, waitMs: 380, token });
          }
          await ctx.exec(() => switchTab(tabName));
          // Let the 3D flip-in animation settle cleanly before zooming into child cards
          await ctx.wait(420);
        },
        async waitRemaining() {
          const left = Math.max(0, step.durationMs - demoState.stepElapsedMs);
          if (left > 0) await demoWait(left, token);
          demoState.stepElapsedMs = step.durationMs;
          updateDemoHudProgress();
        },
      };

      await step.run(ctx);
    }

    if (demoState.token === token) {
      demoState.running = false;
      demoState.paused = false;
      demoState.finished = true;
      await animateCameraToTarget("#workspace", { zoom: 1.0, durationMs: 450, countTime: false }).catch(() => {});
      resetDemoCameraInstant();
      clearDemoSpotlights();
      hideDemoCursor();
      updateDemoHudProgress();
      syncDemoButtonsState();
    }
  } catch (err) {
    if (err !== DEMO_ABORT) {
      console.error("Auto Demo error:", err);
      stopAutoDemo();
    }
  }
}

function stopAutoDemo() {
  demoState.token++;
  demoState.running = false;
  demoState.paused = false;
  demoState.finished = false;
  resetDemoCameraInstant();
  clearDemoSpotlights();
  hideDemoCursor();
  $("#lightbox").classList.add("hidden");
  $("#autoDemoHud").classList.add("hidden");
  document.body.classList.remove("autodemo-active");
  syncDemoButtonsState();
}

function togglePauseAutoDemo() {
  if (demoState.finished) {
    startAutoDemo(0);
    return;
  }
  if (!demoState.running) {
    startAutoDemo(0);
    return;
  }
  demoState.paused = !demoState.paused;
  syncDemoButtonsState();
}

function initAutoDemo() {
  const dotsWrap = $("#demoChapterDots");
  if (dotsWrap) {
    dotsWrap.innerHTML = DEMO_STEPS.map(
      (s, idx) =>
        `<button type="button" class="autodemo-chapter-tick" data-step="${idx}" title="${s.phase} — Langkah ${idx + 1}: ${s.title}" aria-label="Lompat ke langkah ${idx + 1}"></button>`
    ).join("");
    dotsWrap.querySelectorAll(".autodemo-chapter-tick").forEach((btn) => {
      btn.addEventListener("click", () => {
        $("#lightbox").classList.add("hidden");
        startAutoDemo(Number(btn.dataset.step));
      });
    });
  }

  ["#heroAutoDemoBtn", "#topAutoDemoBtn", "#windowAutoDemoBtn"].forEach((sel) => {
    $(sel)?.addEventListener("click", () => {
      if (demoState.running && !demoState.paused) {
        togglePauseAutoDemo();
      } else {
        startAutoDemo(0);
      }
    });
  });

  $("#demoZoomToggleBtn")?.addEventListener("click", () => {
    cameraState.enabled = !cameraState.enabled;
    syncDemoButtonsState();
    if (!cameraState.enabled) {
      animateCameraToTarget("#workspace", { zoom: 1.0, durationMs: 360, countTime: false }).catch(() => {});
    } else if (demoState.running) {
      const activeSpots = $$(".demo-spotlight");
      if (activeSpots.length) {
        animateCameraToTarget(activeSpots, { zoom: 1.22, durationMs: 420, countTime: false }).catch(() => {});
      }
    }
  });

  $("#demoPauseBtn")?.addEventListener("click", togglePauseAutoDemo);
  $("#demoStopBtn")?.addEventListener("click", stopAutoDemo);
  $("#demoPrevBtn")?.addEventListener("click", () => {
    const target = Math.max(0, demoState.stepIndex - 1);
    $("#lightbox").classList.add("hidden");
    startAutoDemo(target);
  });
  $("#demoNextBtn")?.addEventListener("click", () => {
    $("#lightbox").classList.add("hidden");
    if (demoState.stepIndex + 1 < DEMO_STEPS.length) {
      startAutoDemo(demoState.stepIndex + 1);
    } else {
      stopAutoDemo();
    }
  });
}

init().catch((err) => console.error("Init error:", err));
