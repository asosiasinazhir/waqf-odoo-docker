# Direktori Modul Tambahan & Override Odoo Wakaf (Extra Addons)

Direktori ini di-*mount* langsung ke dalam container Odoo pada path `/mnt/extra-addons`, dan memiliki prioritas lebih tinggi daripada 6 modul bawaan di `/mnt/waqf-addons` (`addons_path = /mnt/extra-addons,/mnt/waqf-addons,...`).

## 📦 Ekosistem 6 Modul Wakaf Amal Produktif, FWP & ANI

Seluruh 6 modul inti berikut sudah terpasang bawaan di `/mnt/waqf-addons`:

1. **`waqf_core`**: Master Data Wakif (KYC & NIK 16 digit), Akta Ikrar Wakaf (`AIW/APAIW`), dan Sertifikat Wakaf BWI.
2. **`l10n_id_waqf_psak112`**: COA Standar PSAK 412/112, Proteksi Pokok Permanen, Batasan Hak Nazhir 10%, Dashboard OWL & 4 Laporan Keuangan PDF.
3. **`waqf_cash`**: Penerimaan Wakaf Uang (`SWU`) LKS-PWU, Subsidi MDR Pokok Utuh 100%, CWLS/SBSN/Deposito Mudharabah & Bagi Hasil.
4. **`waqf_asset_management`**: Inventarisasi Aset Fisik, Sertifikasi BPN, Tapal Batas Persil, Asuransi Syariah & Log Inspeksi Rutin.
5. **`waqf_property`**: Kontrak Sewa/Ijarah Properti Produktif, Tagihan Sewa ke PSAK 412 & Perintah Kerja Pemeliharaan Aset.
6. **`waqf_distribution`**: Master `Mauquf 'Alaih`, Program Penyaluran, Otomasi Jurnal Beban PSAK 412 & BAST Standar BWI.

---

## 🚀 Cara Menambahkan atau Memperbarui Modul Eksternal

### Opsi A: Menggunakan Script Otomatis
```bash
./scripts/download-modules.sh
docker compose restart web
```
Skrip akan menyinkronkan modul dari `https://github.com/asosiasinazhir/waqf-odoo-modules.git` ke folder ini (`extra-addons/<nama_modul>`).

### Opsi B: Mengunggah Folder Modul Sendiri
Salin folder modul Anda langsung ke dalam `extra-addons/<nama_modul>/` (pastikan memiliki `__manifest__.py` dan `__init__.py`).

---

## 🔄 Aktivasi Modul di Odoo Web UI
1. Masuk ke Odoo sebagai **Administrator**.
2. Buka **Settings** → gulir ke bawah → klik **Activate the developer mode**.
3. Buka menu **Apps** → klik **Update Apps List**.
4. Hapus filter `"Apps"`, lalu cari `waqf` atau `psak` dan klik **Install / Upgrade**.
