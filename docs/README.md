# Code Review & Repair Agent untuk DSH

Alur: kamu kirim kode → Semgrep scan → AI menjelaskan masalah dan menunjukkan diff → **kamu setuju atau tolak** → patch → test dan scan ulang → laporan.

Semua yang dibutuhkan ada di folder `dsh-code-review/`. Salin folder itu ke laptop mana pun.

## Instal di laptop teman (Windows)

1. Pasang **Python 3.10+** dari python.org (centang *Add python.exe to PATH*) dan **Node.js 24.9+** dari nodejs.org. Cek di PowerShell: `python --version` dan `node -v`.
2. Ekstrak ZIP. Kalau hasilnya `dsh-code-review\dsh-code-review`, pakai folder yang **di dalam**.
3. Buka folder itu di File Explorer, klik kanan di area kosong → **Open in Terminal**.
4. Jalankan DSH sekali. Pertama kali ia mengunduh sekitar 300 MB; kalau gagal dengan `EIDLETIMEOUT`, jalankan lagi perintah yang sama.
```powershell
npx --yes @deepseek-ai/dsh@0.2.2-rc.5 web
```
5. Setelah halaman DSH terbuka di browser, kembali ke terminal dan tekan **Ctrl+C**.
6. Pasang plugin (beberapa menit). Tunggu sampai muncul `DONE`.
```powershell
python install.py --profile web
```
7. Jalankan DSH lagi (perintah langkah 4). Biarkan terminalnya terbuka.
8. Di DSH: tutup dialog *Get started*, lalu **More** (kiri bawah) → **Settings** → **Models** → **Add model provider**. Untuk penyedia resmi isi key di kartu **DeepSeek**; selain itu pilih tab **Custom model API**, isi Provider ID, Base URL, API key, lalu **Add model** dan **Create provider**.
9. Tambahkan workspace (ikon folder di sebelah **Workspaces**), pilih folder `dsh-code-review\demo\work`. Lalu di kotak chat klik **Select model** dan pilih modelmu.
10. Kirim `/review-repair inventory.py`.

Aplikasi **DSH Desktop** (kalau sudah punya): tutup aplikasinya, lalu jalankan `python install.py` tanpa `--profile web`.

`install.ps1` sama dengan `install.py`, tetapi Windows baru biasanya menolak menjalankan skrip PowerShell. Pakai `python install.py`.

Linux/macOS (belum diuji): `sh install.sh --profile web`

## Apa yang dipasang

`~/.dsh/code-review/` (plugin, scanner, venv), Skill di `~/.dsh/skills/review-repair/`, dan satu baris plugin di `cordis.patch.yml` (cadangan: `cordis.patch.yml.bak-review`). Installer **tidak** menyentuh API key. `gcc` hanya perlu kalau mau mengecek kode C. Internet dibutuhkan untuk instalasi dan setiap scan.

Untuk mencopot: hapus entri `review-approval-gate` di `cordis.patch.yml`, lalu hapus dua folder di atas.

Kode yang direview **dikirim ke penyedia model** yang kamu pilih. Jangan pakai untuk kode rahasia kalau penyedianya tidak kamu percaya.

## Demo

1. Kembalikan file demo ke versi asli (di folder `dsh-code-review/`):
```powershell
python demo\reset.py
```
2. Di DSH, buat New Session dengan workspace **`dsh-code-review/demo/work`** (langkah 9 di atas). Jangan buka folder paket, karena AI akan melihat jawabannya di folder test.
3. Pilih model, lalu kirim:
```text
/review-repair inventory.py
```
4. Scan jalan tanpa dialog. Baca penjelasan dan diff.
5. Untuk setiap edit dan perintah muncul dialog: **Allow once** atau **Reject**. Tolak satu patch supaya penjaganya terlihat. Kalau AI minta `danger-full-access`, Reject.
6. Tunjukkan laporan akhir.
7. Untuk C: reset lagi, lalu `/review-repair report.c`.

Test case tertulis dan hasil yang diharapkan: `dsh-code-review/demo/TESTCASES.md`.

Menjalankan test setelah perbaikan (di folder `dsh-code-review/`):
```powershell
& "$env:USERPROFILE\.dsh\code-review\venv\Scripts\python.exe" -m pytest demo\tests\test_demo.py -q
```
Pada kode asli, test ini **harus gagal** (7 dari 7). `test_samples.py`: 5 gagal, 1 lolos (file tanpa bug). `test_diff.py`: 2 gagal.

## Mode diff (review perubahan saja)

Untuk repo git lokal. Tidak memakai GitHub atau CI.

1. `python demo\reset.py` membuat repo contoh `demo\work-diff` (2 commit, commit kedua memasukkan bug).
2. Di DSH, pilih workspace `demo\work-diff`, lalu kirim:
```text
/review-repair --diff HEAD~1
```
`HEAD~1` bisa diganti `main`, nama branch, atau hash commit.

Yang terjadi: hanya file yang berubah sejak commit dasar yang di-scan (termasuk yang belum di-commit). Temuan di baris yang berubah diberi label `本次改动`, temuan lain di file itu `已有问题`. AI menerima diff, fungsi yang berubah, serta pemanggil dan yang dipanggil. Kalau laporannya besar (lebih dari 30.000 karakter), disimpan ke file sementara dan AI mendapat ringkasannya. Patch tetap harus kamu setujui.

Batasan mode diff:
- Pemanggil dicari dengan pencocokan nama (Python: AST, C: regex). Fungsi dengan nama sama bisa tercampur, dan maksimal 8 per fungsi.
- File yang dihapus hanya disebut namanya. File yang dipindah dianggap file baru.
- File baru yang belum di-`git add` ikut dianggap perubahan, termasuk yang ada di `.gitignore`.

## Test case

- Untuk presentasi dan pengunjung (bahasa Mandarin, dengan diagram alur): `docs/test-cases.md`.
- Sample: `inventory.py`, `report.c`, `library.py`, `students.c`, `shipping.py` (tanpa bug), `vector_add.cu`.
- Test otomatis: `test_demo.py`, `test_samples.py`, `test_diff.py` (gagal sebelum perbaikan), `test_scanner.py` (rule).

## Persetujuan

Plugin meminta izin untuk **semua tool yang tidak diketahui hanya-baca**: edit, write, shell, subagent, dan tool baru apa pun. Ini berlaku di semua workspace DSH di profil itu, bukan hanya saat review.

`code_scan` tidak meminta izin: ia hanya bisa menjalankan scanner pada file di dalam workspace, dan berjalan di luar sandbox DSH.

## Batasan

- **0 temuan tidak berarti bebas bug.** Semgrep hanya menemukan yang ada di rule-nya. Sisanya bergantung pada AI, yang bisa salah.
- **CUDA lemah:** Semgrep tidak bisa membaca kernel (`__global__`), dan tidak ada compile check tanpa `nvcc`.
- **Mode diff hanya lokal.** Belum ada integrasi GitHub, PR, atau CI.
- **CUDA tanpa `nvcc` hanya bisa di-scan ulang.** Tidak di-compile dan tidak dijalankan.
- Komentar `nosemgrep` diabaikan, supaya temuan tidak bisa disembunyikan.
- Penjelasan dan format diff berasal dari Skill, jadi AI tidak selalu patuh. Yang benar-benar menahan perubahan adalah dialog persetujuan.
- Linux/macOS belum diuji.
- Test case demo hanya dua file kecil, bukan ukuran akurasi.
