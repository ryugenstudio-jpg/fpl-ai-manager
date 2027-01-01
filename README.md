# FPL AI Manager V1.7 — Final Edition
Aplikasi web lokal untuk analisis Fantasy Premier League, Bahasa Indonesia, target Rp0.
Tidak memakai API AI berbayar, tidak meminta password akun FPL, tidak menjalankan transfer sungguhan.
V1.6 dipertahankan sebagai basis. Semua menu lama tersedia; model heuristik adalah fallback.

## Instalasi Windows 10/11 (pemula)
1. Hentikan V1.6: buka CMD aplikasi lama, tekan **Ctrl+C**. Simpan folder V1.6 sebagai cadangan.
2. Ekstrak ZIP V1.7 ke folder baru yang berisi app.py. Jangan menjalankan file dari dalam ZIP.
3. Klik dua kali **INSTALL_DAN_JALANKAN.bat**. Python 3.13 sebelumnya dapat digunakan. File ini membuat lingkungan .venv baru dan memasang library gratis, termasuk scikit-learn.
4. Tunggu instalasi selesai, buka http://localhost:8501 di browser. Jika halaman belum siap, tunggu beberapa detik dan refresh browser.
5. Hari berikutnya, klik dua kali **JALANKAN.bat**. Jangan tutup CMD selama aplikasi dipakai.
6. Bila Windows menampilkan peringatan, periksa asal file atau buka file BAT dengan Notepad. Jangan menonaktifkan antivirus.

### Cara manual (jika BAT gagal)
Buka folder proyek, klik address bar File Explorer, ketik cmd, Enter. Jalankan satu per satu:
```cmd
py -3.13 -m venv .venv
.venv\Scripts\python.exe -m pip install --upgrade pip
.venv\Scripts\python.exe -m pip install -r requirements.txt
.venv\Scripts\python.exe -m streamlit run app.py
```
Jika port 8501 sudah dipakai, hentikan aplikasi lama atau tambahkan --server.port 8502 dan buka http://localhost:8502.

## Tampilan dan fitur V1.7
- Dashboard awal menampilkan deadline, sumber snapshot, model aktif, proyeksi scouting, squad aktif dan pintasan fitur.
- Visual starting XI mempertahankan formasi solver, tepat 11 pemain dan 4 cadangan, label C/VC serta poin individu. Poin individu tidak termasuk bonus captain. Kartu lapangan responsif dan tidak memerlukan gambar eksternal.
- AI Decision Center adalah ringkasan deterministik dari prediksi dan solver, bukan chatbot LLM: top scouting, differential berdasarkan ambang kepemilikan, captain/vice, flag risiko, serta rencana transfer dan kalender chip terakhir. Rencana terakhir hanya ditampilkan bila squad, horizon dan model masih cocok. Bila belum ada, hitung di menu terkait. Status chip, harga jual dan FT harus diisi sesuai akun.
- Cache proyeksi sesi maksimum 4 kombinasi dan riwayat maksimum 96 pemain. Pengambilan detail dan training memakai data riwayat yang sama selama snapshot masih identik. Refresh sukses menghapus cache dan model; request gagal tidak di-cache. Tidak berbagi squad, Team ID, atau model antar sesi.
- Untuk hosting, lihat **DEPLOYMENT.md**. Mode default FPL live; environment FPL_DEFAULT_MODE=demo dapat dipakai untuk smoke test offline, tanpa mengubah pilihan mode di UI.

## Cara pakai setiap Gameweek
1. Tekan **Refresh data** pada sidebar saat ingin mengambil snapshot FPL terbaru. Tidak ada loop refresh otomatis.
2. Cek target deadline dan tentukan horizon 1–8 GW.
3. Bila ingin memakai ML, buka **Intelligence Lab**, pilih 24 pemain (atau 12/36/48) dan pemain prioritas. Squad aktif bisa diprioritaskan. Klik **Latih dan uji model lokal**. Data hanya diambil setelah klik; waktu bergantung koneksi API, dan request berhenti setelah 3 kegagalan berturut-turut. Jangan jalankan berkali-kali tanpa kebutuhan.
4. Periksa MAE/RMSE dan gerbang evaluasi. Bila model lolos, proyeksi pemain dengan riwayat cukup menggunakan ML (disesuaikan). Pemain lain tetap heuristik. Checkbox sidebar dapat menonaktifkan ML. Bila tidak lolos, aplikasi otomatis tetap heuristik.
5. Buka **Scouting** dan **Analisis risiko** untuk melihat proyeksi, sumber model, status FPL, tren 3/5/10 GW, rata-rata menit dan proporsi penampilan ≥60 menit.
6. Buka **AI Decision Center** untuk melihat ringkasan atau gunakan **Fixture**, **Detail & perbandingan**, **Squad builder**, **Tim saya**, dan **Starting XI & captain** seperti V1.5.
7. Di **Transfer planner**, masukkan bank, FT, dan harga jual aktual. Rekomendasi satu transfer lama tetap tersedia. Pilih horizon, batas 1–2 transfer/GW, dan lebar pencarian, kemudian klik **Rencanakan transfer multi-GW**.
8. Di **Chip strategy**, tandai chip yang masih tersedia, isi budget FH/WC yang realistis dan batas GW penggunaan masing-masing chip. Simulasi individual tetap tersedia; klik **Optimasi kalender chip** untuk jadwal bersama tanpa benturan. Skenario ini terpisah dari transfer biasa.
9. Unduh cadangan squad JSON di Tim saya, hasil transfer/kalender/scouting/backtest CSV. Data model dan snapshot disimpan dalam sesi; refresh data membatalkan model snapshot lama. Latih ulang bila diperlukan.

## Model ML dan backtesting
- Model: HistGradientBoostingRegressor scikit-learn; CPU lokal, tanpa model eksternal.
- Data: riwayat per fixture dari endpoint element-summary untuk sampel posisi yang dipilih secara deterministik; prioritas user opsional. Snapshot publik hanya memasukkan GW yang ditandai selesai. Data live dan demo tidak dicampur.
- Fitur: posisi, kandang/tandang, jumlah observasi lampau, rerata poin/menit dari 3/5/10 GW lampau, proporsi menit ≥60 pada lima GW lampau, xGI rata-rata lima GW. Tidak memakai agregat musim berjalan sebagai fitur historis.
- Target: poin per fixture yang tercatat (termasuk nol jika API merekam DNP). Fitur hanya menggunakan GW lebih awal, dengan perkiraan waktu data tersedia = kickoff + 3 jam sebelum deadline target. Dua pertandingan Double GW memakai riwayat sebelum deadline yang sama. Blank = tidak ada fixture dan proyeksi 0.
- Split: latih awal, validasi dan uji akhir secara urut waktu, tanpa shuffle; label match yang tersedia setelah cut-off split dikeluarkan. Model test dilatih dengan data yang tersedia sebelum blok test. Baseline pembanding adalah rerata poin/fixture lima GW sebelumnya. MAE/RMSE dalam poin per fixture. Model dilatih ulang dengan semua baris yang lolos untuk proyeksi masa depan.
- Gate: ML aktif jika MAE lebih kecil dari baseline di validasi DAN uji akhir. Uji akhir merupakan gerbang penerimaan, bukan estimasi independen setelah keputusan seleksi. Bukan perbandingan langsung dengan formula heuristik V1.5.
- Batas: data historis API dapat dikoreksi belakangan, roster/posisi sekarang tidak sepenuhnya historis, dan waktu poin tersedia diperkirakan. Sampel terbatas dan bias pemain prioritas mungkin terjadi. Forecast ML dipotong minimum 0 dan memakai faktor FDR/ketersediaan sebagai penyesuaian heuristik yang belum diuji dalam backtest. Bukan jaminan poin.
- Risiko pemain: 65% ketidaktersediaan FPL + 35% proporsi laga <60 menit berdasarkan lima GW historis (indeks deskriptif). Tanpa riwayat indeks kosong; status FPL tetap tampil. Ini bukan probabilitas cedera/rotasi terkalibrasi.

## Optimasi dan strategi
- Squad builder: solver MILP SciPy, 15 pemain (2 GK, 5 DEF, 5 MID, 3 FWD), max 3 per klub, budget, XI & captain; status waktu solver ditampilkan. Total horizon merupakan proxy jumlah proyeksi.
- Transfer multi-GW: pencarian beam dengan pilihan hold, satu atau dua swap tiap GW, harga jual input awal dan harga beli statis untuk pemain baru, saldo, FT rollover maksimum 5, hit 4 poin per transfer tambahan. Kandidat shortlist dan batas pencarian berarti tidak menjamin solusi optimal global. Tidak memodelkan chip di jalur transfer.
- Kalender chip: satu per GW, satu penggunaan tiap jenis chip yang dipilih pada horizon, batas expiry user. TC menambah poin captain, BB menambah poin cadangan, FH membentuk squad sementara, WC squad baru berlaku setelah GW penggunaan. Bandingkan skenario vs mempertahankan squad. FH/WC memakai budget statis yang dimasukkan; tidak memodelkan transfer rutin, auto-sub, perubahan harga, atau kalender chip sepanjang musim. Kandidat solver yang gagal ditandai; solusi terbatas waktu belum terbukti optimal.
- Periksa peraturan dan ketersediaan chip di https://fantasy.premierleague.com/en/help dan akun sendiri. Impor Team ID publik hanya snapshot GW terpublikasi, bukan saldo/harga jual aktual.

## Offline, privasi, biaya, dan deployment
- Demo offline adalah data fiktif; model demo tidak digunakan pada mode live. Jika API gagal, snapshot terakhir tetap diperlihatkan dengan peringatan.
- Tidak ada auto-login, database akun, atau API AI berbayar. ID tim hanya dikirim ke FPL saat menekan impor.
- Python 3.13 dan Streamlit dapat dipakai lokal gratis. Data internet/komputer tetap memerlukan koneksi dan sumber daya milik pengguna.
- Aplikasi belum dipublikasikan online. Siapkan hosting hanya setelah uji Windows. Untuk deploy Streamlit Community Cloud, gunakan app.py dan requirements.txt, pilih Python 3.13 bila tersedia; cek batas free tier saat publikasi.

## Pengujian
```cmd
.venv\Scripts\python.exe -m unittest discover -s tests -v
```
Lihat HASIL_PENGUJIAN.txt. Test engine dan Streamlit AppTest menggunakan data demo serta respons impor tim simulasi. Pengujian nyata terpisah menggunakan API publik dan sampel riwayat, bukan akun pribadi.

## Struktur
- app.py: antarmuka Streamlit
- engine.py: proyeksi heuristik, optimizer, lineup, transfer satu-per-satu
- intelligence.py: fitur historis, training, evaluasi, risk & forecast hybrid
- planner.py: transfer beam, kalender chip
- fpl_api.py: API publik read-only
- demo.py: data fiktif
- ui.py & assets/dashboard.css: dashboard dan lapangan responsif
- decision.py: ringkasan keputusan dan validasi konteks hasil lama
- session_cache.py: cache terbatas per sesi
- DEPLOYMENT.md: petunjuk gratis hosting dan checklist keamanan
- tests/: unit & integration tests
- .streamlit/config.toml: tema
- requirements.txt & launcher BAT
