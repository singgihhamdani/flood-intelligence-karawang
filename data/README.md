# Direktori Staging Data Lokal (`data/`)

Direktori ini dipakai untuk menaruh file data mentah hasil unduhan dari sumber publik (HDX COD-AB, OSM Overpass, BNPB DIBI) maupun ekspor notebook Colab/GEE sebelum diimpor ke platform melalui CLI.

- **`data/inbox/`** — tempat menaruh file unduhan + berkas `manifest.json` untuk impor. Seluruh isi direktori ini (kecuali `.gitkeep`) diabaikan oleh Git (`.gitignore`).
- **Kebijakan penyimpanan (ADR-034):** raster COG dan file sumber yang sudah diimpor disimpan di volume Docker (`storage_data`), bukan di repositori. Bersihkan file mentah di `data/inbox/` setelah proses impor terverifikasi agar ruang drive lokal tetap lega.
- **Data non-resmi (ADR-035):** sumber publik non-resmi yang dipakai pada tahap prototype tidak boleh dipublikasikan sebagai data resmi.
