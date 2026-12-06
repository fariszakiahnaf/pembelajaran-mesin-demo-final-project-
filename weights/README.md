# Folder Bobot Model (.pt / .pth)

Berdasarkan notebook `FinalProject_HAM10000_v3.ipynb`, seluruh bobot model hasil training Anda **sudah otomatis tersimpan di Google Drive** pada lokasi:

- **Proposed Model (terbaik)**:
  `MyDrive/FP_HAM10000/results/best_model_s2_m3.pt`
- **Semua 9 Eksperimen**:
  `MyDrive/FP_HAM10000/results/weights/s2_m3.pt` (serta `s1_m1.pt` s.d. `s3_m3.pt`)

*(File `.pt` memang tidak ikut masuk ke `results.zip` karena dikecualikan di baris `not p.endswith(".pt")` pada sel terakhir notebook).*

## Cara Mengaktifkan Inferensi PyTorch Real-Time (Tanpa Training Ulang!)
1. Unduh `best_model_s2_m3.pt` (atau `weights/s2_m3.pt`, `s2_m1.pt`, `s2_m2.pt`, `s3_m3.pt`) dari Google Drive Anda lalu salin ke folder `web_app/weights/` ini.
2. Install PyTorch & `timm`:
   ```bash
   pip install -r requirements-ml.txt
   ```
3. Restart server (`python run.py`). Status di pojok kanan atas web otomatis berubah menjadi **PyTorch Active** dan menggunakan bobot asli hasil training Anda!
