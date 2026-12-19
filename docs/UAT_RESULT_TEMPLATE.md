# Template Hasil UAT — Dimsum Mentai Cihuy Web

> **Jangan mengisi dokumen ini secara otomatis.** Seluruh kolom Actual result, PASS/FAIL, Evidence, dan Catatan pengguna harus diisi berdasarkan pengujian pengguna nyata. Dokumen ini templat kosong, bukan laporan persetujuan.

## 1. Identitas Sesi UAT

| Item | Isi |
|---|---|
| Tanggal pengujian | ______________________________ |
| Nama penguji (Owner) | ______________________________ |
| Nama penguji (Kasir) | ______________________________ |
| Perangkat / OS / browser desktop | ______________________________ |
| Perangkat / OS / browser mobile | ______________________________ |
| Branch / commit yang diuji | `feature/f7` / `5a6f966` |
| Database UAT | `.local/uat/uat-final.sqlite` (terisolasi) |
| URL frontend | http://localhost:5184 (desktop) / http://<IP-PC>:5184 (mobile) |
| URL backend | http://127.0.0.1:8791 (diakses lewat proxy frontend) |

## 2. Ringkasan Hasil

| Total skenario | PASS | FAIL | BLOCKED | Belum diuji |
|---|---:|---:|---:|---:|
| ____ | ____ | ____ | ____ | ____ |

## 3. Hasil per Skenario

Isi satu baris per skenario dari `docs/UAT_TEST_SCENARIOS.md`.

| ID | Requirement | Role | Actual result | PASS/FAIL | Evidence | Catatan pengguna |
|---|---|---|---|---|---|---|
| UAT-AUTH-01 | FR-AUTH-001 | Owner | | | | |
| UAT-AUTH-02 | FR-AUTH-001 | Kasir | | | | |
| UAT-AUTH-03 | FR-AUTH-002 | Owner/Kasir | | | | |
| UAT-AUTH-04 | FR-AUTH-003 | Owner/Kasir | | | | |
| UAT-RBAC-01 | FR-RBAC-001 | Kasir | | | | |
| UAT-ACCT-01 | FR-ACCOUNT-001 | Owner | | | | |
| UAT-DASH-01 | FR-DASH-002 | Owner | | | | |
| UAT-DASH-02 | FR-DASH-001 | Kasir | | | | |
| UAT-CAT-01 | FR-CATALOG-001 | Owner | | | | |
| UAT-CAT-02 | FR-CATALOG-001 | Owner | | | | |
| UAT-CAT-03 | FR-CATALOG-001 | Owner | | | | |
| UAT-PHOTO-01 | FR-PHOTO-001 | Owner | | | | |
| UAT-PHOTO-02 | FR-PHOTO-001 | Owner | | | | |
| UAT-PHOTO-03 | FR-PHOTO-001 | Owner | | | | |
| UAT-PHOTO-04 | FR-PHOTO-001 | Kasir | | | | |
| UAT-PHOTO-05 | FR-PHOTO-001 | Kasir | | | | |
| UAT-SHIFT-01 | FR-SHIFT-001 | Kasir | | | | |
| UAT-SHIFT-02 | FR-INV-001 | Kasir | | | | |
| UAT-SHIFT-03 | FR-SHIFT-002 | Kasir | | | | |
| UAT-POS-01 | FR-PAY-001 | Kasir | | | | |
| UAT-POS-02 | FR-PAY-002 | Kasir | | | | |
| UAT-POS-03 | FR-PAY-003 | Kasir | | | | |
| UAT-POS-04 | FR-PEND-001 | Kasir | | | | |
| UAT-POS-05 | FR-PEND-001 | Kasir | | | | |
| UAT-INV-01 | FR-INV-002 | Owner/Kasir | | | | |
| UAT-DISC-01 | FR-EXT-DISC-001 | Owner | | | | |
| UAT-CORR-01 | FR-CORRECTION-001 | Owner | | | | |
| UAT-HIST-01 | FR-HISTORY-001 | Owner/Kasir | | | | |
| UAT-HIST-02 | FR-HISTORY-001 | Owner/Kasir | | | | |
| UAT-REP-01 | FR-REPORT-001 | Owner | | | | |
| UAT-REP-02 | FR-REPORT-001 | Owner | | | | |
| UAT-REP-03 | FR-REPORT-002 | Owner | | | | |
| UAT-REP-04 | FR-REPORT-002 | Kasir | | | | |
| UAT-REP-05 | FR-REPORT-001 | Owner | | | | |
| UAT-REP-06 | FR-REPORT-002 | Owner | | | | |
| UAT-RECON-01 | FR-RECON-001 | Owner | | | | |
| UAT-BACKUP-01 | FR-BACKUP-001 | Owner | | | | |
| UAT-BACKUP-02 | FR-BACKUP-001 | Owner | | | | |
| UAT-BACKUP-03 | FR-BACKUP-001 | Owner/Kasir | | | | |
| UAT-RESP-01 | NFR-RESP-001 | Owner/Kasir | | | | |
| UAT-ERR-01 | NFR-ERR-001 | Owner/Kasir | | | | |

## 4. Format Detail Satu Skenario (bila perlu catatan panjang)

```
ID:
Requirement PRD:
Role pengguna:
Prasyarat:
Langkah pengujian:
Input:
Expected result:
Actual result:
PASS/FAIL:
Evidence (path file / link):
Catatan pengguna:
Waktu pengujian:
```

## 5. Format Pencatatan Bug / Temuan

| Field | Isi |
|---|---|
| Bug ID | BUG-UAT-___ |
| Tanggal / waktu | |
| Ditemukan oleh | |
| Perangkat / browser | |
| Skenario terkait | UAT-___ |
| Severity | Critical / High / Medium / Low |
| Judul singkat | |
| Langkah reproduksi | |
| Actual result | |
| Expected result | |
| Evidence | |
| Status | Open / In Progress / Fixed / Verified / Deferred |
| Catatan pengembang | |

## 6. Evidence

Simpan bukti di folder yang disepakati, misalnya `.local/uat/evidence/uat-<tanggal>/`. Contoh penamaan:

- `UAT-PHOTO-04-pos-desktop.png`
- `UAT-REP-03-laporan-pdf.pdf`
- `UAT-SHIFT-03-selisih.png`
- `UAT-BACKUP-02-restore.png`

Jangan menyimpan password, cookie sesi, token CSRF, atau data pribadi di evidence.

## 7. Keputusan Penguji (diisi manual)

- [ ] Semua skenario Critical/High PASS
- [ ] Temuan yang tersisa sudah terdokumentasi dan disetujui penguji
- [ ] Siap dilanjutkan ke tahap berikutnya: ______________________________
- [ ] Belum siap; alasan: ______________________________

| Peran | Nama | Tanda tangan / konfirmasi | Tanggal |
|---|---|---|---|
| Owner (penguji) | | | |
| Kasir (penguji) | | | |
| Fasilitator | | | |

**Catatan**: Dokumen ini tidak boleh diisi atas nama pengguna nyata. Persetujuan bisnis, akademik, dan mitra tetap mengikuti proses terpisah di luar template ini.
