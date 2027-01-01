# Publikasi FPL AI Manager V1.7 — Streamlit Community Cloud

Paket ini siap dipersiapkan untuk deploy; belum ada website online yang dipublikasikan. Streamlit Community Cloud mendokumentasikan hosting gratis yang terhubung ke GitHub. Batas akun, kuota, kebijakan tidur, dan akses FPL dari cloud dapat berubah. Tidak ada jaminan uptime atau biaya layanan di masa depan.

## 1. Uji lokal dahulu
- Jalankan INSTALL_DAN_JALANKAN.bat di Windows (Python 3.13), tes Dashboard, Starting XI, Intelligence Lab, transfer/chip, dan tampilan browser HP.
- Simpan backup squad JSON secara pribadi. Aplikasi tidak membutuhkan password atau kredensial FPL.
- Jangan mengunggah .venv, __pycache__, file backup squad, .streamlit/secrets.toml, token, data personal atau log akun.

## 2. Siapkan sumber GitHub
1. Buat akun GitHub gratis bila belum ada, lalu buat repository baru (misalnya fpl-ai-manager).
2. Ekstrak ZIP. Isi folder FPL_AI_Manager_V1.7 harus berada di ROOT repository: app.py, engine.py, intelligence.py, planner.py, decision.py, ui.py, session_cache.py, fpl_api.py, demo.py, requirements.txt, assets/dashboard.css, .streamlit/config.toml, .gitignore, dan tests/.
3. Unggah file/folder tersebut menggunakan git atau GitHub Desktop. Pastikan folder tersembunyi .streamlit ikut terunggah. Launcher BAT dan dokumentasi boleh ikut, tetapi tidak diperlukan untuk hosting. Jangan mengunggah file ZIP sebagai pengganti sumber.
4. Jika repository publik, kode akan terlihat orang lain. Pilih privat bila ingin membatasi akses, sesuai ketentuan akun GitHub/Streamlit.

## 3. Deploy
1. Buka https://share.streamlit.io/ dan sign in / hubungkan akun GitHub.
2. Pilih Create app -> pilih repository, branch (biasanya main), dan entrypoint app.py.
3. Buka Advanced settings, pilih Python 3.13 (atau versi Python kompatibel yang tersedia); tidak perlu secrets.
4. Pilih subdomain (tergantung ketersediaan) dan klik Deploy.
5. Tunggu proses build requirements.txt. Buka URL *.streamlit.app yang ditetapkan, cek bahwa snapshot FPL atau demo berhasil dimuat.
6. Jangan mengikat server ke 127.0.0.1 di hosting. Launcher BAT mengatur localhost hanya untuk pemakaian lokal; konfigurasi .streamlit tidak memaksa host/port.

## 4. Uji online sebelum dibagikan
- Browser desktop/HP: dashboard, navigasi sidebar, lapangan, tabel.
- Refresh live, demo fallback, impor Team ID publik jika diinginkan.
- Jalankan training sampel 12 atau 24 dahulu. Tidak perlu retraining berulang. Optimizer dan training memakai CPU server.
- Pastikan sesi berbeda tidak berbagi squad; buka browser privat untuk memeriksa.
- Jika API FPL diblokir atau gagal dari hosting, aplikasi memberi peringatan; demo tetap bisa dipakai. Jangan mengatasi pembatasan dengan bypass autentikasi.
- Batas resource: per sesi cache terbatas, latihan sampel maksimal 48 pemain, pencarian solver memiliki batas waktu. Bila host mencapai batas, pilih horizon atau sampel lebih kecil, atau hentikan proses dan coba lagi.
- Aplikasi bisa tidur saat tidak aktif; pengunjung dapat membangunkannya sesuai kebijakan platform. Data di RAM/session dapat hilang saat tab ditutup atau server restart, jadi simpan backup squad secara pribadi.
- Jangan upload model atau data pemain pribadi melalui GitHub. Semua perubahan squad dilakukan manual di FPL resmi; website hanya untuk analisis.

## Dokumentasi resmi (diperiksa 1 Januari 2027)
- Streamlit Community Cloud: https://docs.streamlit.io/deploy/streamlit-community-cloud
- Deploy dan pilihan Python: https://docs.streamlit.io/deploy/streamlit-community-cloud/deploy-your-app/deploy
- Dependensi: https://docs.streamlit.io/deploy/streamlit-community-cloud/deploy-your-app/app-dependencies
- Manajemen/hibernasi: https://docs.streamlit.io/deploy/streamlit-community-cloud/manage-your-app
- Resource limits: https://docs.streamlit.io/knowledge-base/deploy/resource-limits

Tidak perlu membeli domain; pakai alamat subdomain Streamlit yang diberikan. Bila platform mengubah kebijakan free tier, periksa ulang sebelum menerbitkan.
