/* DermaScan AI — Frontend Controller */

const state = {
  selectedFile: null,
  lastPrediction: null,
  activeView: "gradcam_overlay",
  experiments: [],
  overview: null,
  activeMetric: "test_macro_f1",
  currentRunId: "s2_m3",
};

const $ = (sel) => document.querySelector(sel);
const $$ = (sel) => Array.from(document.querySelectorAll(sel));

/* ---------- Navigation ---------- */
function switchTab(tabName) {
  $$(".nav-tab").forEach((b) => b.classList.toggle("active", b.dataset.tab === tabName));
  $$(".tab-panel").forEach((p) => p.classList.toggle("active", p.id === `tab-${tabName}`));
}

$$(".nav-tab").forEach((btn) => {
  btn.addEventListener("click", () => switchTab(btn.dataset.tab));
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
  canvas.width = 400;
  canvas.height = 300;
  const ctx = canvas.getContext("2d");

  // Surrounding skin tone
  const bgGrad = ctx.createRadialGradient(200, 150, 30, 200, 150, 220);
  bgGrad.addColorStop(0, "#e9bfa7");
  bgGrad.addColorStop(0.75, "#d8a48c");
  bgGrad.addColorStop(1, "#2a1e1c"); // slight dermoscope vignette
  ctx.fillStyle = bgGrad;
  ctx.fillRect(0, 0, 400, 300);

  if (kind === "mel") {
    // Asymmetric dark pigmented lesion
    ctx.save();
    ctx.translate(205, 152);
    ctx.rotate(0.28);
    const g = ctx.createRadialGradient(-12, -8, 10, 0, 0, 74);
    g.addColorStop(0, "#1d110e");
    g.addColorStop(0.45, "#4a2518");
    g.addColorStop(0.78, "#7c4732");
    g.addColorStop(1, "rgba(180,120,96,0)");
    ctx.fillStyle = g;
    ctx.beginPath();
    ctx.ellipse(0, 0, 76, 52, 0.2, 0, Math.PI * 2);
    ctx.fill();
    ctx.fillStyle = "rgba(15, 12, 20, 0.65)";
    ctx.beginPath();
    ctx.ellipse(18, -10, 26, 18, -0.4, 0, Math.PI * 2);
    ctx.fill();
    ctx.restore();

    // Draw dark hair artifacts to demonstrate DullRazor hair removal
    ctx.strokeStyle = "rgba(24, 16, 12, 0.85)";
    ctx.lineWidth = 2.2;
    for (let i = 0; i < 9; i++) {
      ctx.beginPath();
      ctx.moveTo(40 + i * 38, 10);
      ctx.quadraticCurveTo(140 + i * 22, 145, 70 + i * 42, 290);
      ctx.stroke();
    }
  } else if (kind === "nv") {
    // Symmetric light-brown benign nevus
    const g = ctx.createRadialGradient(200, 150, 8, 200, 150, 56);
    g.addColorStop(0, "#7c4a2d");
    g.addColorStop(0.65, "#a36b49");
    g.addColorStop(1, "rgba(216,164,140,0)");
    ctx.fillStyle = g;
    ctx.beginPath();
    ctx.arc(200, 150, 56, 0, Math.PI * 2);
    ctx.fill();
  } else {
    // Vascular reddish-purple cherry angioma
    const g = ctx.createRadialGradient(200, 150, 6, 200, 150, 48);
    g.addColorStop(0, "#991b1b");
    g.addColorStop(0.55, "#dc2626");
    g.addColorStop(0.85, "#e11d48");
    g.addColorStop(1, "rgba(216,164,140,0)");
    ctx.fillStyle = g;
    ctx.beginPath();
    ctx.arc(200, 150, 48, 0, Math.PI * 2);
    ctx.fill();
  }

  return new Promise((resolve) => {
    canvas.toBlob((blob) => {
      resolve(new File([blob], `sample_${kind}.png`, { type: "image/png" }));
    }, "image/png");
  });
}

/* ---------- Upload & Prediction ---------- */
const dropzone = $("#dropzone");
const imageInput = $("#imageInput");
const predictBtn = $("#predictBtn");

function setSelectedFile(file) {
  state.selectedFile = file;
  predictBtn.disabled = false;
  dropzone.querySelector(".dropzone-title").textContent = `Terpilih: ${file.name}`;
  dropzone.querySelector(".dropzone-sub").textContent = `${(file.size / 1024).toFixed(1)} KB — Siap dianalisis`;
}

dropzone.addEventListener("click", () => imageInput.click());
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
    const file = await generateSyntheticSample(btn.dataset.sample);
    setSelectedFile(file);
    await runPrediction();
  });
});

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

async function runPrediction() {
  if (!state.selectedFile) return;
  predictBtn.disabled = true;
  predictBtn.textContent = "Memproses citra & Grad-CAM...";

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
    state.lastPrediction = data;
    renderPrediction(data);
  } catch (err) {
    alert(`Error: ${err.message}`);
  } finally {
    predictBtn.disabled = false;
    predictBtn.textContent = "Jalankan Klasifikasi & Grad-CAM";
  }
}

predictBtn.addEventListener("click", runPrediction);

function renderPrediction(data) {
  $("#emptyResultState").classList.add("hidden");
  $("#resultContent").classList.remove("hidden");

  const modeLabel = data.mode === "pytorch" ? "PyTorch Real-Time" : "Mode Simulasi";
  $("#inferMeta").textContent = `${modeLabel} • ${data.inference_ms} ms • ${data.preprocessing_backend}`;

  const top = data.top_prediction;
  $("#topCode").textContent = top.code;
  $("#topName").textContent = `${top.name_id} (${top.name})`;
  $("#topConf").textContent = `${top.percentage.toFixed(2)}%`;
  $("#topDesc").textContent = top.description;
  $("#topRec").textContent = top.recommendation;

  const badge = $("#topRiskBadge");
  badge.textContent = top.category;
  badge.className = `risk-badge risk-${top.risk}`;

  updateMelanomaAlert(data.melanoma_screening.melanoma_probability, data.melanoma_screening.threshold);

  $("#hairCoverageText").textContent = `Estimasi artefak rambut (DullRazor): ${data.hair_coverage_pct}%`;

  // Render 7-class probability bars
  const bars = $("#probBars");
  bars.innerHTML = data.predictions
    .map(
      (p) => `
      <div class="prob-item">
        <div class="prob-row-top">
          <span><strong>${p.code.toUpperCase()}</strong> &mdash; ${p.name_id}</span>
          <span class="mono-val">${p.percentage.toFixed(2)}%</span>
        </div>
        <div class="prob-track">
          <div class="prob-fill" style="width:${Math.max(p.percentage, 1.2)}%; background:${p.color};"></div>
        </div>
      </div>`
    )
    .join("");

  updateVisualStage();
}

function updateVisualStage() {
  if (!state.lastPrediction) return;
  const imgs = state.lastPrediction.images;
  const baseImg = $("#stageBaseImg");
  const overlayImg = $("#stageOverlayImg");
  const opacityCtrl = $("#opacityCtrl");

  if (state.activeView === "gradcam_overlay") {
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

$$(".vtab").forEach((btn) => {
  btn.addEventListener("click", () => {
    $$(".vtab").forEach((b) => b.classList.remove("active"));
    btn.classList.add("active");
    state.activeView = btn.dataset.view;
    updateVisualStage();
  });
});

$("#camOpacity").addEventListener("input", () => {
  if (state.activeView === "gradcam_overlay") {
    $("#stageOverlayImg").style.opacity = (Number($("#camOpacity").value) / 100).toString();
  }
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

  // Summary table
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
    tr.addEventListener("click", () => {
      openRunInExplorer(tr.dataset.run);
    });
  });

  // Ablation & SOTA tables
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
  const modelColors = { m1: "#94a3b8", m2: "#3b6ea5", m3: "#0f766e" };
  const modelNames = { m1: "M1: EfficientNet-B0", m2: "M2: EffNet-B0 + Soft Attn", m3: "M3: ConvNeXt-Tiny + Soft Attn" };

  const W = 860, H = 290, padL = 54, padR = 20, padT = 36, padB = 48;
  const plotW = W - padL - padR;
  const plotH = H - padT - padB;
  const minY = metric === "test_macro_auc" ? 0.88 : 0.55;
  const maxY = metric === "test_macro_auc" ? 1.0 : 0.90;

  const yPos = (v) => padT + plotH * (1 - (Math.max(minY, Math.min(maxY, v)) - minY) / (maxY - minY));

  let svg = `<svg viewBox="0 0 ${W} ${H}" style="width:100%; max-width:960px; display:block; margin:0 auto;">`;

  // Horizontal grid lines
  for (let i = 0; i <= 4; i++) {
    const val = minY + ((maxY - minY) * i) / 4;
    const y = yPos(val);
    svg += `<line x1="${padL}" y1="${y}" x2="${W - padR}" y2="${y}" stroke="#e2e8f0" stroke-dasharray="3,3" />`;
    svg += `<text x="${padL - 8}" y="${y + 4}" text-anchor="end" fill="#64748b" font-size="11" font-family="JetBrains Mono">${(val * 100).toFixed(0)}%</text>`;
  }

  // Grouped bars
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

      svg += `
        <g class="bar-group" data-run="${runId}" style="cursor:pointer;">
          <rect x="${bx}" y="${by}" width="${barW}" height="${bh}" rx="6" fill="${modelColors[m]}" opacity="${isProposed ? "1" : "0.88"}"
                stroke="${isProposed ? "#0f172a" : "none"}" stroke-width="${isProposed ? "1.5" : "0"}">
            <title>${runId}: ${(val * 100).toFixed(2)}% (klik untuk detail)</title>
          </rect>
          <text x="${bx + barW / 2}" y="${by - 6}" text-anchor="middle" fill="#0f172a" font-size="11" font-weight="700" font-family="JetBrains Mono">
            ${(val * 100).toFixed(1)}
          </text>
        </g>`;
    });
  });

  // Legend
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

$$("#metricSwitcher .btn").forEach((btn) => {
  btn.addEventListener("click", () => {
    $$("#metricSwitcher .btn").forEach((b) => b.classList.remove("active"));
    btn.classList.add("active");
    state.activeMetric = btn.dataset.metric;
    renderExperimentsChart();
  });
});

/* ---------- Run Explorer ---------- */
function openRunInExplorer(runId) {
  $("#runSelect").value = runId;
  loadRunDetail(runId);
  switchTab("explorer");
}

async function loadRunDetail(runId) {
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

  // Confusion Matrix Heatmap
  const { labels, matrix } = data.confusion_matrix;
  let cmHtml = `<table class="cm-table"><thead><tr><th>Aktual \\ Pred</th>${labels.map((l) => `<th>${l}</th>`).join("")}</tr></thead><tbody>`;
  matrix.forEach((row, ri) => {
    const rowSum = row.reduce((a, b) => a + b, 0) || 1;
    cmHtml += `<tr><th>${labels[ri]}</th>`;
    row.forEach((val, ci) => {
      const ratio = val / rowSum;
      const bg = ri === ci
        ? `rgba(15, 118, 110, ${0.14 + 0.78 * ratio})`
        : val > 0
        ? `rgba(185, 28, 28, ${0.09 + 0.65 * ratio})`
        : `#f8fafc`;
      const textCol = ratio > 0.45 ? "#ffffff" : "#1e293b";
      cmHtml += `<td style="background:${bg}; color:${textCol};" title="Aktual ${labels[ri]} → Prediksi ${labels[ci]}: ${val} (${(ratio * 100).toFixed(1)}%)">${val}</td>`;
    });
    cmHtml += `</tr>`;
  });
  cmHtml += `</tbody></table>`;
  $("#cmHeatmap").innerHTML = cmHtml;

  // Per-class table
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

  // Gallery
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
}

$("#runSelect").addEventListener("change", (e) => loadRunDetail(e.target.value));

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

  // Update status pill
  const pill = $("#engineStatusPill");
  const isPytorch = status.mode === "pytorch";
  pill.classList.toggle("pytorch", isPytorch);
  $("#engineStatusText").textContent = isPytorch
    ? `PyTorch Active (${status.available_weights.length} bobot)`
    : "Mode Simulasi (Siap .pth)";
  $("#modeChip").textContent = isPytorch ? "PyTorch Real-Time" : "Mode Simulasi";
  $("#setupModeBadge").textContent = isPytorch ? "PyTorch Active" : "Mode Simulasi";

  $("#envStatusList").innerHTML = `
    <span class="chip">PyTorch: ${status.torch_available ? "Terpasang ✓" : "Belum terpasang"}</span>
    <span class="chip">OpenCV (DullRazor+CLAHE): ${status.opencv_available ? "Terpasang ✓" : "Fallback PIL"}</span>
    <span class="chip">File .pth di weights/: ${status.available_weights.length ? status.available_weights.join(", ") : "Belum ada"}</span>
  `;

  // Populate run selector
  const runSelect = $("#runSelect");
  runSelect.innerHTML = state.experiments
    .map((r) => `<option value="${r.run}">${r.run} — ${r.skenario} | ${r.model}</option>`)
    .join("");
  runSelect.value = state.overview.best_run || "s2_m3";

  renderDashboard();
  await loadRunDetail(runSelect.value);
}

init().catch((err) => console.error("Init error:", err));
