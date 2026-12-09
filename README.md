# DermaScan AI — Klasifikasi 7 Kelas Lesi Kulit HAM10000

Implementasi aplikasi web **Final Project Mata Kuliah Pembelajaran Mesin** (Program Studi Informatika, Universitas Muhammadiyah Malang).

**Tim Peneliti:**
- **Paulus Leo Martin** (202310370311189)
- **Faris Zaki Ahnaf** (202310370311174)

---

## Ringkasan Project
Aplikasi web ini mengimplementasikan sistem skrining dan dashboard evaluasi untuk klasifikasi **7 kelas lesi kulit** pada dataset dermoskopi **HAM10000** (`akiec`, `bcc`, `bkl`, `df`, `mel`, `nv`, `vasc`) dengan pembagian bebas kebocoran tingkat lesi (`lesion_id`, 70/15/15, seed 42):

- **3 Arsitektur Model**:
  1. `Model 1` — EfficientNet-B0 (baseline, 4.02M params)
  2. `Model 2` — EfficientNet-B0 + Soft Attention 16-head (4.85M params)
  3. `Model 3` — **ConvNeXt-Tiny + Soft Attention 16-head** (27.94M params)
- **3 Skenario Data**:
  1. `S1` — Dataset asli + Focal Loss ($\gamma = 2$)
  2. `S2` — Augmentasi (Flip, Rotasi $\pm 15^\circ$, Color Jitter, MixUp $\alpha = 0.2$, Square-root Oversampling)
  3. `S3` — Preprocessing **DullRazor Hair Removal + CLAHE (LAB)** + Augmentasi
- **Proposed Model (`s2_m3` — ConvNeXt-Tiny + Soft Attention + Augmentasi)**:
  - **Val Macro-F1**: `0.7358` | **Test Accuracy**: `82.62%` | **Test Macro-F1**: `0.7179` | **Test Macro-AUC**: `0.9591`

---

## Fitur Utama Web
1. **Skrining & Grad-CAM Workbench**:
   - Upload citra dermoskopi (JPG/PNG/WEBP) atau uji cepat dengan **Sampel Sintetis**.
   - Toggle real-time **DullRazor Hair Removal (black-hat 17×17 + Telea inpainting) + CLAHE LAB**.
   - Slider **Opasitas Grad-CAM** dan tab perbandingan (*Grad-CAM Overlay*, *Original*, *DullRazor + CLAHE*, *Mask Rambut*, *Heatmap*).
   - Slider **Ambang Skrining Melanoma** dengan peringatan risiko klinis.
2. **Dashboard 9 Eksperimen**:
   - Grafik interaktif 9 run (`S1–S3 × M1–M3`), tabel `summary.csv`, hasil uji ablasi *Paired Lesion-Level Bootstrap*, dan perbandingan *State of the Art*.
3. **Detail Run & Analisis Per-Kelas**:
   - Confusion Matrix 7×7 interaktif, tabel metrik per kelas, serta galeri kurva training, ROC, dan Confusion Matrix.
4. **Metodologi & Integrasi Bobot PyTorch**:
   - Otomatis berjalan di **Mode Simulasi** tanpa memerlukan PyTorch/GPU, dan otomatis beralih ke **PyTorch Real-Time** begitu file `.pt` dimasukkan ke `weights/`.

---

## Cara Menjalankan di Laptop Anda

### 1. Clone & Install Dependensi Web
```bash
git clone https://github.com/fariszakiahnaf/pembelajaran-mesin-demo-final-project-.git
cd pembelajaran-mesin-demo-final-project-
pip install -r requirements.txt
```

### 2. Jalankan Server Lokal (FastAPI atau Streamlit)
```bash
# Opsi A — FastAPI Web Server (lokal):
python run.py
# Buka: http://127.0.0.1:8000

# Opsi B — Streamlit Server (identik dengan Streamlit Cloud):
streamlit run streamlit_app.py
```

---

## Deploy ke Streamlit Community Cloud (`share.streamlit.io`)
Proyek ini sudah dilengkapi `streamlit_app.py` mandiri yang membungkus seluruh antarmuka web interaktif (termasuk **Auto Demo 01:45**, kamera **Auto-Zoom**, animasi **3D Flip**, dan **Split-Slider Grad-CAM**) serta **Mode Native Python Backend** tanpa memerlukan port tambahan:

1. Push repository ke GitHub.
2. Buka https://share.streamlit.io → klik **Create app**.
3. Pilih repository ini, branch **`main`**, dan isi **Main file path** dengan:
   ```text
   streamlit_app.py
   ```
4. Klik **Deploy!** (Streamlit Cloud otomatis memasang `requirements.txt` dan membaca `.streamlit/config.toml`).

---

## (Opsional) Mengaktifkan Inferensi PyTorch Asli (`.pt`)
File bobot model `.pt` tidak di-upload ke GitHub karena ukurannya besar. Untuk mengaktifkan inferensi PyTorch asli:

1. Install PyTorch versi CPU (~180 MB, ringan) + `timm`:
   ```bash
   pip install torch torchvision --index-url https://download.pytorch.org/whl/cpu
   pip install timm
   ```
2. Salin file bobot hasil training (misalnya `best_model_s2_m3.pt` atau `s2_m3.pt`) ke folder `weights/`.
3. Restart `python run.py` — status di pojok kanan atas web akan otomatis berubah menjadi **PyTorch Active**.

---

> **Disclaimer Klinis:** Aplikasi ini adalah prototipe riset komputasi sebagai alat bantu skrining awal, bukan pengganti diagnosis dokter spesialis kulit (dermatolog).
