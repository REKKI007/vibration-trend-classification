# Vibration Trend Classification and Onset Estimation — NOTES

Slug: u-quick-pika-95-7579-vibration-trend-classification-8b5c2a08
Hadiah: $20, HANYA 1 tempat dibayar (pemenang #1). FREE (entry_fee null).
Tutup: 6 Des 2026 14:00 UTC (21:00 WIB). Hasil due 28 Des 2026 18:00 UTC.
Harness: program/v1. Python 3.13 stdlib-only, main.py.
Kuota (cek 29 Nov 09:28 WIB): day cap 5 left 5, hard 40 left 40, can_submit true.

## Target (aturan 10b)
- Hanya #1 yang dibayar. Leaderboard metrics WITHHELD (tidak ada skor #1/#10 yang terlihat).
- Field sudah 925 submission ~9 jam setelah buka; banyak entri dev-score 100 (8/8 contoh publik).
- Target practice: 8/8 contoh publik + suite sintetis sendiri (semua 5 label x aturan B/C x efek sementara) lulus tinggi.
- Go/no-go submit: dev 8/8 DAN pendekatan berprinsip (bukan overfit contoh publik). Tie-break = ukuran repo terkompresi terkecil, lalu entri lebih awal — kode HARUS kecil.

## Spesifikasi (dari requirements, dibaca 29 Nov 09:28 WIB)
- Input: satu baris JSON di MAKEFUN_INPUT_DIR (default /input), kunci timestamps + values, array sama panjang 4–30000 elemen. Waktu: hari berlalu [0, 3650], naik ketat, finite. Nilai: amplitudo positif ≤ 1000000.
- Output: satu baris JSON ke MAKEFUN_OUTPUT_DIR, kunci label + onset_time. Perubahan: onset_time angka finite dalam rentang waktu input. Tanpa perubahan: null.
- Label: sustained_rise (baseline terus naik sampai akhir), step_stable (pindah ke plateau lebih tinggi, onset saat transisi mulai), spike_recovery (elevasi multi-reading multi-hari lalu pulih ke baseline), no_change, insufficient_data (aturan A/B/C).
- Aturan A: <15 active readings (kecualikan low inactive readings; glitch saat aktif dihitung).
- Aturan B: last active time − first active time < 14 hari. A atau B menang atas bentuk apa pun.
- Aturan C: A dan B tidak berlaku, dan keberangkatan naik jelas hanya di ujung dengan 2–5 elevated active readings setelah buang glitch; last active − midpoint(last pre-departure active, first elevated tail) < 7 hari. Restart transient, kembali ke regime tinggi lama, atau lone glitch TIDAK memicu C.
- Perubahan terkonfirmasi butuh: ≥15 active readings spanning ≥14 hari total, ≥6 sebelum onset spanning ≥10 hari, ≥7 pada/setelah onset spanning ≥14 hari. Spike harus tunjukkan elevasi + recovery di grup pasca-onset.
- Efek sementara: sampling tidak rata/gap hari–minggu, periode inactive (floor rendah atau tanpa reading), restart transient, regime lebih tinggi persisten pasca-restart bisa jadi step, level operasi berulang, glitch sensor terisolasi (abaikan), siklus harian/mingguan, noise heavy-tail + korelasi waktu.
- Scoring: checker parse JSON; case lulus hanya bila output valid + label benar; untuk perubahan, onset_time harus dalam 4 hari dari interval tertutup antara active readings yang mengapit onset sejati. Final: 10 hidden test, masing-masing cap 1,2 dtk, skor sama (10, 2 per label, mencakup aturan B dan C + sebaran efek sementara). Dev: 8 contoh publik, cap 1,2 dtk.
- Repo HANYA file teks UTF-8 tanpa byte NUL (tanpa .pyc, ekstensi native, arsip, lock file) — ditolak di intake bila ada file biner.

## Pipeline standar
- Repo: ~/workspace/makefun/u-quick-pika-95-7579-vibration-trend-classification-8b5c2a08-entry/
- LICENSE MIT, README referral 06fpcnax, .makefun/owner.json wallet 9KnLZ1GWLspknfXw6ibouVKjEfo2Q6vVNgtDDfrnGhHT, commit lokal rekki007.
- Kit segar dari /api/competitions/<slug>/kit. PERHATIAN kit-fetch: kit startup merusak Node fetch di sandbox ini — jalankan semua perintah kit dengan `node --import ~/workspace/makefun/kit-fetch-setup.mjs` (terbukti 29 Nov, boost-X).
- Builder TIDAK submit dan TIDAK push GitHub (gh tidak login) — parent verifikasi (10c) + bundle + kit check + submit.
- Xingchi via Hermes bridge untuk cross-check (coba sekali; lanjut tanpa bila gagal). Builder Muse yang menulis semua file.

## Hasil ronde 1 (1 Des 2026, diverifikasi parent sendiri)
- Versi final yang disubmit: main.py 19.404 byte, 465 baris (snapshot terakhir builder 01:12 UTC).
- Contoh publik (checker resmi kit, python3 -P -s): 7/8. dev-1 FAIL — onset 26,025 vs 42,0869 (label sustained_rise benar; ramp menanjak pelan, breakpoint fit linier jatuh terlalu dini karena pre-ramp lambat mulai ~t=30). dev-2..8 PASS.
- Suite sintetis sendiri (35 kasus, generator /tmp/test_gen.py): 31/35 — sustained_rise 6/7, step_stable 7/7, spike_recovery 2/4, no_change 12/13, insufficient_data 4/4. Gagal: nc-step-too-early (step terlalu dini dikira rise), rise-accel (onset), spike-full (terlewat jadi no_change), spike-twolevel-partial (dikira step_stable).
- Keputusan versi: versi 8/8 dev (14.310 byte, 00:39) hanya 22/35 sintetis (step 2/7, spike 1/4). Versi final menang agregat 38/43 vs 30/43, jadi versi final yang disubmit. Iterasi lanjutan builder berputar antara dev-1 dan sintetis tanpa perbaikan agregat — dihentikan parent, builder ditutup 01:17 UTC.
- Tes gaya grader (parent): n=30000 dalam 0,42 dtk (cap 1,2 dtk); deterministik 2x identik; output dir milik root mode 0777 bisa ditulis; stdlib-only (json, math, os, bisect, statistics); tidak menghapus/menulis di luar MAKEFUN_OUTPUT_DIR.
- Kelemahan diketahui: onset rise menanjak-pelan bisa jatuh terlalu dini; spike yang pulih penuh ke baseline kadang terlewat; spike parsial dua-level bisa dikira step. Ronde 2 (bila ada) fokus ke onset ramp akselerasi tanpa merusak step 7/7.
- Xingchi MATI saat build (bridge 401 "User account is not active", 1 Des ~00:18 UTC) — lanjut tanpa Xingchi sesuai instruksi tugas.
