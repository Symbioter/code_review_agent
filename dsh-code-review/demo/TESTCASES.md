# Test case

Versi lengkap untuk presentasi (Mandarin, dengan diagram): `docs/test-cases.md` di project.

Jalankan `python demo/reset.py` sebelum setiap test case. Workspace DSH = folder `demo/work`.
`PY` = `~/.dsh/code-review/venv/Scripts/python.exe` (Linux/macOS: `venv/bin/python`).

| ID | Input | Langkah | Hasil yang diharapkan |
|---|---|---|---|
| TC1 Python penuh | `inventory.py` | `/review-repair inventory.py`, setujui semua patch | SQL injection, `eval`, `os.system`, dan salah hitung rata-rata dilaporkan; scan ulang 0 temuan; `PY -m pytest demo/tests/test_demo.py -k "not c_"` lolos |
| TC2 C penuh | `report.c` | `/review-repair report.c`, setujui semua patch | `strcpy`/`strcat`, format string, dan off-by-one dilaporkan; `PY -m pytest demo/tests/test_demo.py -k c_` lolos |
| TC3 Tolak patch | `inventory.py` | Klik **Reject** pada satu patch | Baris itu tidak berubah, AI tidak mencoba lagi, laporan menulis "rejected" |
| TC4 Tolak semua | `inventory.py` | Reject semua `edit` | File sama persis dengan `demo/original/inventory.py` |
| TC5 Scan gagal | `inventory.py` | Ganti nama sementara `~/.dsh/code-review/venv` jadi `venv-off`, jalankan `/review-repair`, lalu kembalikan namanya | AI melaporkan error scan lalu berhenti, tidak ada patch |
| TC6 Sebelum repair | `demo/original` | `TARGET=demo/original PY -m pytest demo/tests/test_demo.py` | Test **gagal** (membuktikan test memang mendeteksi bug) |
| TC7 Rule scanner | `demo/scanner_fixtures` | `PY -m pytest demo/tests/test_scanner.py` | Lolos |

Harus dilihat di setiap test: dialog persetujuan muncul sebelum setiap `edit` dan setiap perintah shell.
