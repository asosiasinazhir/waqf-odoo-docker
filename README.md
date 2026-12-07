# 🕌 Waqf Odoo Docker

> **Paket Instalasi Turnkey (1-Click Ready-to-Deploy) Sistem ERP Wakaf Berstandar PSAK 412 (PSAK 112) & LSP BWI**  
> Inisiatif kolaboratif **Amal Produktif ([amalproduktif.or.id](https://amalproduktif.or.id))**, **Forum Wakaf Produktif (FWP / [fwp.or.id](https://fwp.or.id))**, dan **Asosiasi Nazhir Indonesia (ANI / [ani.or.id](https://ani.or.id))** untuk kemandirian, transparansi, dan tata kelola Nazhir di seluruh Indonesia.

[![Odoo Version](https://img.shields.io/badge/Odoo-20.0%20%7C%2019.0%20%7C%2018.0%20(LTS)%20%7C%2017.0-714B67?logo=odoo&logoColor=white)](https://www.odoo.com)
[![PostgreSQL](https://img.shields.io/badge/PostgreSQL-17--alpine%20%7C%2016-336791?logo=postgresql&logoColor=white)](https://www.postgresql.org)
[![Proxy](https://img.shields.io/badge/Reverse%20Proxy-Caddy%202-00ADD8?logo=caddy&logoColor=white)](https://caddyserver.com)
[![Accounting Standard](https://img.shields.io/badge/Standard-PSAK%20412%20(112)%20%7C%20LSP%20BWI-059669)](https://www.bwi.go.id)
[![Collaboration](https://img.shields.io/badge/Initiative-Amal%20Produktif%20%C3%97%20FWP%20%C3%97%20ANI-10B981)](https://amalproduktif.or.id)
[![Docker Compose](https://img.shields.io/badge/Docker%20Compose-v2-2496ED?logo=docker&logoColor=white)](https://docs.docker.com/compose/)
[![License](https://img.shields.io/badge/License-LGPL--3.0-blue.svg)](LICENSE)

---

## 📋 Daftar Isi
1. [Latar Belakang & Visi Proyek](#-latar-belakang--visi-proyek)
2. [Arsitektur Sistem](#-arsitektur-sistem)
3. [Spesifikasi Server Minimum](#-spesifikasi-server-minimum)
4. [Panduan Cepat: Deploy Odoo Wakaf dalam 5 Menit](#-panduan-cepat-deploy-odoo-wakaf-dalam-5-menit)
5. [Struktur Repositori](#-struktur-repositori)
6. [Fitur Keamanan & Performa Produksi](#-fitur-keamanan--performa-produksi)
7. [Ekosistem 6 Modul Wakaf Terintegrasi](#-ekosistem-6-modul-wakaf-terintegrasi)
8. [Manajemen Operasional & Pemeliharaan](#-manajemen-operasional--pemeliharaan)
   - [Perintah Docker Harian](#perintah-docker-harian)
   - [Otomasi Backup Harian (Cron Job)](#otomasi-backup-harian-cron-job)
   - [Pemulihan Data Bencana (Disaster Recovery)](#pemulihan-data-bencana-disaster-recovery)
   - [Pembaruan Modul Wakaf](#pembaruan-modul-wakaf)
   - [Menjalankan Unit Test Modul (TransactionCase)](#menjalankan-unit-test-modul-transactioncase)
9. [Troubleshooting & Tanya Jawab](#-troubleshooting--tanya-jawab)
10. [Inisiator & Kontribusi](#-inisiator--kontribusi)

---

## 🌟 Latar Belakang & Visi Proyek

Pengelolaan wakaf di Indonesia menuntut akuntabilitas publik yang tinggi sesuai amanat **UU No. 41 Tahun 2004 tentang Wakaf**, standar akuntansi **PSAK 412: Akuntansi Wakaf** (sebelumnya **PSAK 112**), serta standar kompetensi kerja **LSP BWI (Badan Wakaf Indonesia)**.

**Amal Produktif**, **Forum Wakaf Produktif (FWP)**, dan **Asosiasi Nazhir Indonesia (ANI)** menghadirkan **`waqf-odoo-docker`** sebagai solusi instalasi instan (*turnkey package*) berisi **6 modul ERP Wakaf terintegrasi penuh** di atas Odoo 20.0 / 19.0 / 18.0 LTS / 17.0 Community Edition:

- **Efisien**: Dioptimasi khusus untuk VPS ekonomis (4 GB – 8 GB RAM).
- **Aman**: Isolasi port internal, hardening `list_db = False` (`scripts/lock-production.sh`), dan SSL otomatis via Caddy 2.
- **Patuh Syariah & Terintegrasi**: Alur menyeluruh dari Akta Ikrar Wakaf (`AIW/APAIW`) → Pengakuan Jurnal PSAK 412 → Portofolio Wakaf Uang (SWU, CWLS, Mudharabah) & Properti Produktif (Ijarah, Pemeliharaan) → Penjagaan Aset BPN → Penyaluran Manfaat (`Mauquf 'Alaih`).

---

## 🏛️ Arsitektur Sistem

Sistem dirancang dengan topologi 3-tier terisolasi:

```mermaid
flowchart TD
    subgraph Internet ["🌐 Internet Publik"]
        User["Pengguna / Nazhir / Auditor\n(Browser / Mobile)"]
    end

    subgraph Host ["🖥️ Host Server (VPS Ubuntu)"]
        subgraph Ports ["Port Terbuka Publik"]
            P80["Port 80 (HTTP)"]
            P443["Port 443 (HTTPS)"]
        end

        subgraph DockerNet ["🔒 Internal Bridge Network (waqf-network)"]
            Proxy["Service 'proxy'\n(Caddy 2 Alpine)\n- Auto SSL Let's Encrypt\n- HTTP/3 & Gzip/Zstd\n- WebSocket Routing"]
            Web["Service 'web'\n(Odoo 20 / 19 / 18 LTS / 17)\n- Multi-Worker Pre-fork\n- Proxy Mode True\n- 6 Modul Wakaf PSAK 412"]
            DB["Service 'db'\n(PostgreSQL 17 / 16 Alpine)\n- Tuned Buffer Cache\n- Healthchecked\n- Port 5432 Terisolasi"]
            
            Proxy -->|Trafik Web / :8069| Web
            Proxy -->|WebSocket /websocket* :8072| Web
            Web -->|TCP Internal:5432| DB
        end

        subgraph Storage ["💾 Persistent Volumes & Addons"]
            VolWeb[("waqf_odoo_web_data\n(Filestore & Sessions)")]
            VolDB[("waqf_odoo_db_data\n(Data PostgreSQL)")]
            VolTLS[("waqf_caddy_data\n(Sertifikat SSL)")]
            Bundled[("/mnt/waqf-addons\n(6 Modul Bawaan: Core, PSAK412,\nCash, Asset, Property, Distribution)")]
            Addons[("/mnt/extra-addons\n(Modul Eksternal / Override)")]
        end

        Web --- VolWeb
        DB --- VolDB
        Proxy --- VolTLS
        Web --- Bundled
        Web --- Addons
    end

    User -->|HTTPS :443| P443 --> Proxy
    User -->|Redirect HTTP :80| P80 --> Proxy
```

---

## 💻 Spesifikasi Server Minimum

| Komponen | Spesifikasi Minimum | Rekomendasi Produksi |
| :--- | :--- | :--- |
| **Sistem Operasi** | Ubuntu 22.04 LTS / 24.04 LTS | Ubuntu 24.04 LTS / Debian 12 |
| **vCPU** | 2 Core | 4 Core |
| **RAM** | 4 GB (*wajib Swap 2 GB*) | 8 GB RAM |
| **Penyimpanan** | 25 GB SSD / NVMe | 50 GB NVMe |
| **Jaringan** | 1 IPv4 Publik statis | 1 IPv4 Publik statis |
| **Akses Domain** | 1 Subdomain (misal: `erp.nazhirwakaf.id`) | DNS A-Record mengarah ke IP VPS |

---

## ⚡ Panduan Cepat: Deploy Odoo Wakaf dalam 5 Menit

### Langkah 1: Kloning Repositori ke VPS
```bash
git clone https://github.com/asosiasinazhir/waqf-odoo-docker.git -b 19.0 /opt/waqf-odoo
cd /opt/waqf-odoo
```

### Langkah 2: Jalankan Inisialisasi Otomatis
Skrip `init-setup.sh` akan memeriksa Docker, menyiapkan Swap 2 GB bila dibutuhkan, men-generate password acak DB & Master Admin ke `.env`, menyusun `config/odoo.conf` (dengan `list_db = True` sementara untuk inisiasi awal), dan mengatur izin folder seluruh 6 modul wakaf:
```bash
chmod +x init-setup.sh
sudo ./init-setup.sh
```

### Langkah 3: Sesuaikan Domain, Versi Odoo (Opsional) & Email SSL
```bash
nano .env
```
Sesuaikan:
```env
DOMAIN_NAME=erp.nazhiranda.or.id
ACME_EMAIL=admin@nazhiranda.or.id
# Opsional: pilih odoo:20.0, odoo:19.0 (default), odoo:18.0 (LTS), atau odoo:17.0
ODOO_IMAGE=odoo:19.0
```
*(Jika Anda mengubah `ODOO_WORKERS` atau `LIST_DB` di `.env`, jalankan ulang `./init-setup.sh` agar tersinkron ke `config/odoo.conf`).*

### Langkah 4: Jalankan Service Docker
```bash
docker compose up -d
docker compose logs -f
```

### Langkah 5: Buat Database Pertama & Kunci Mode Produksi
1. Buka `https://erp.nazhiranda.or.id/web/database/manager`.
2. Masukkan **Master Password** (`ADMIN_PASSWORD` dari `.env`) dan buat database baru (misalnya `waqf_prod`, Country: `Indonesia`).
3. **Kunci keamanan produksi segera setelah database selesai dibuat:**
   ```bash
   ./scripts/lock-production.sh
   ```
   Perintah ini mengubah `LIST_DB=False` pada `.env` & `config/odoo.conf` serta merestart `web` agar daftar database tidak terekspos ke publik.
4. Masuk ke Odoo → aktifkan **Developer Mode** → **Apps** → **Update Apps List** → pasang modul wakaf yang dibutuhkan (`waqf_core`, `l10n_id_waqf_psak112`, `waqf_cash`, `waqf_asset_management`, `waqf_property`, `waqf_distribution`).

---

## 📂 Struktur Repositori

```text
waqf-odoo-docker/
├── .env.example                  # Template variabel lingkungan (Odoo 20/19/18/17, DB, tuning)
├── .gitignore                    # Filter kredensial, token, backup, dan cache
├── docker-compose.yml            # Orkestrasi 3-tier (db, web + 6 mount /mnt/waqf-addons, proxy)
├── Dockerfile                    # Custom image Odoo + dependensi PSAK 412 (num2words, openpyxl, qrcode)
├── init-setup.sh                 # Skrip automasi 1-klik provisioning server
├── config/
│   ├── odoo.conf                 # Konfigurasi Odoo aktif (addons_path=/mnt/extra-addons,/mnt/waqf-addons,...)
│   ├── odoo.conf.template        # Template konfigurasi untuk injeksi .env
│   └── Caddyfile                 # Konfigurasi Caddy reverse proxy, Auto-SSL & WebSocket (:8072)
├── waqf_core/                    # Modul 1: Master Wakif (KYC), AIW/APAIW & Sertifikat BWI
├── l10n_id_waqf_psak112/         # Modul 2: COA & 4 Laporan PSAK 412, Hak Nazhir 10%, Dashboard OWL
├── waqf_cash/                    # Modul 3: Wakaf Uang (SWU), Proteksi Pokok 100% MDR, CWLS & Mudharabah
├── waqf_asset_management/        # Modul 4: Inventarisasi Tanah/Gedung, BPN, Tapal Batas & Inspeksi
├── waqf_property/                # Modul 5: Kontrak Sewa/Ijarah Properti Produktif, Tagihan & Pemeliharaan
├── waqf_distribution/            # Modul 6: Mauquf 'Alaih, Program Penyaluran, Jurnal PSAK 412 & BAST
├── extra-addons/                 # Folder mount (/mnt/extra-addons) untuk modul tambahan / override
└── scripts/
    ├── backup.sh                 # Backup multi-DB otomatis (psql auto-detect + filestore + rclone)
    ├── restore.sh                # Restore database & filestore (aman saat container web berhenti)
    ├── download-modules.sh       # Unduh/sinkronkan modul dari asosiasinazhir/waqf-odoo-modules
    ├── lock-production.sh        # Hardening produksi (set list_db = False & restart web)
    └── validate_repo.py          # Validator CI lokal (XML, Python AST, Manifest, CSV, Docker, Shell)
```

---

## 🛡️ Fitur Keamanan & Performa Produksi

1. **Isolasi Port (Zero Host Exposure)**: Port PostgreSQL (`5432`) dan internal Odoo (`8069`, `8072`) terisolasi di jaringan bridge internal `waqf_internal_network`. Hanya port `80` dan `443` pada Caddy yang terbuka ke publik.
2. **Alur Inisiasi & Production Lock (`LIST_DB`)**: Awal deploy menggunakan `LIST_DB=True` agar admin mudah membuat database di `/web/database/manager`, lalu `./scripts/lock-production.sh` menguncinya menjadi `list_db = False` di produksi.
3. **WebSocket Odoo 20 / 19 / 18 LTS / 17**: Trafik `/websocket*` diarahkan ke `web:8072` oleh Caddy dengan header proxy lengkap dan `proxy_mode = True`.
4. **Multi-Worker & PostgreSQL Tuning**: Mendukung penyesuaian `ODOO_WORKERS`, `ODOO_LIMIT_MEMORY_*`, dan parameter memori PostgreSQL (`POSTGRES_SHARED_BUFFERS`, dll.) via `.env`.

---

## 🧩 Ekosistem 6 Modul Wakaf Terintegrasi

Seluruh 6 modul sudah tersedia langsung di repositori ini (di-mount read-only ke `/mnt/waqf-addons`) dan saling terintegrasi secara *end-to-end*:

| Modul | Standar Acuan | Fungsi Utama & Integrasi |
| :--- | :--- | :--- |
| **`waqf_core`** | UU No. 41/2004 & LSP BWI | Master Data Wakif (KYC & validasi NIK 16 digit), alur Akta Ikrar Wakaf (`AIW/APAIW`), cetak Sertifikat Wakaf BWI (QWeb PDF). |
| **`l10n_id_waqf_psak112`** | PSAK 412 / 112 (IAI) | COA Standar Wakaf, aturan syariah pokok abadi haram tergerus beban, pembatasan hak nazhir maks. 10% (UU 41/2004 Ps. 12), konversi AIW Terbit → Jurnal Pengakuan Pokok PSAK 412, Dashboard OWL & 4 Laporan Keuangan PDF. |
| **`waqf_cash`** | Fatwa DSN-MUI & BWI | Penerimaan Sertifikat Wakaf Uang (`SWU`) LKS-PWU, protokol **Pokok Utuh 100%** (talangan subsidi MDR fee dari infak operasional), proteksi pokok abadi dilarang kembali, penempatan CWLS/SBSN/Deposito Mudharabah, dan jurnal kupon bagi hasil ke `420100`. |
| **`waqf_asset_management`** | UU 41/2004 Ps. 40 & BPN | Konversi AIW Aset Non-Uang → Master Aset Fisik, sertifikasi BPN, NIB, 4 sisi tapal batas, GPS Google Maps, Takaful, dan log inspeksi berkala. |
| **`waqf_property`** | BWI, FWP & ANI | Kontrak sewa/kerja sama produktif (`Ijarah`, `Mudharabah`, `Musyarakah`, `BOT`), proteksi aset sengketa, penagihan & realisasi sewa ke pendapatan PSAK 412 (`420100`), serta perintah kerja pemeliharaan terhubung ke log inspeksi dan beban pengelolaan (`520100`). |
| **`waqf_distribution`** | Syariah & UU Wakaf | Master `Mauquf 'Alaih` (validasi NIK & asesmen kelayakan), program penyaluran per sektor, rujukan opsional AIW terikat, jurnal beban penyaluran (`530100`) dari Aset Neto Tidak Terikat, serta cetak BAST 3 pihak. |

---

## 🛠️ Manajemen Operasional & Pemeliharaan

### Perintah Docker Harian
| Kebutuhan | Perintah |
| :--- | :--- |
| Memeriksa status & healthcheck container | `docker compose ps` |
| Melihat log seluruh service | `docker compose logs -f` |
| Melihat log Odoo saja | `docker compose logs -f web` |
| Mengunci pemilih database di produksi | `./scripts/lock-production.sh` |
| Merestart service Odoo | `docker compose restart web` |
| Menghentikan seluruh service | `docker compose down` |
| Menjalankan kembali di latar belakang | `docker compose up -d` |

### Otomasi Backup Harian (Cron Job)
Skrip `scripts/backup.sh` secara otomatis mendeteksi seluruh database Odoo aktual di PostgreSQL (atau target spesifik lewat `./scripts/backup.sh nama_db` / `ODOO_DB`), mengekspor globals/roles, mengarsipkan filestore Odoo, dan merotasi arsip lebih tua dari `BACKUP_RETENTION_DAYS`:
```bash
./scripts/backup.sh
```
Contoh cron job harian pukul **02.00 dini hari**:
```cron
0 2 * * * cd /opt/waqf-odoo && ./scripts/backup.sh >> /var/log/waqf_backup.log 2>&1
```
Untuk upload offsite otomatis via `rclone`, isi `RCLONE_REMOTE` dan `RCLONE_DEST_PATH` di `.env`.

### Pemulihan Data Bencana (Disaster Recovery)
Mendukung arsip backup format v2.0 (`databases/*.sql.gz`) maupun format lama (`database.sql.gz`), termasuk pemulihan filestore secara aman ketika container `web` dihentikan:
```bash
./scripts/restore.sh backups/waqf_backup_YYYYMMDD_HHMMSS.tar.gz
```
Ketik `YA` untuk konfirmasi (atau tambahkan `--yes` untuk mode non-interaktif).

### Pembaruan Modul Wakaf
Jika Anda ingin mengambil pembaruan modul eksternal dari repositori `asosiasinazhir/waqf-odoo-modules` ke folder override `./extra-addons`:
```bash
./scripts/download-modules.sh
docker compose restart web
```
Lalu buka **Apps → Update Apps List → Upgrade** modul terkait.

### Menjalankan Unit Test Modul (`TransactionCase`)
Seluruh 6 modul dilengkapi unit test `TransactionCase` (`@tagged("post_install", "-at_install")`). Untuk menjalankan suite pengujian di dalam container `web`:
```bash
docker compose exec web odoo -d waqf_test \
  -i waqf_core,l10n_id_waqf_psak112,waqf_cash,waqf_asset_management,waqf_property,waqf_distribution \
  --test-tags /waqf_core,/l10n_id_waqf_psak112,/waqf_cash,/waqf_asset_management,/waqf_property,/waqf_distribution \
  --stop-after-init
```
Untuk validasi statis cepat sebelum commit/deploy (tanpa Docker):
```bash
python3 scripts/validate_repo.py
```

---

## ❓ Troubleshooting & Tanya Jawab

<details>
<summary><b>1. Tidak bisa mengakses /web/database/manager saat baru install?</b></summary>
<br>
Pastikan variabel <code>LIST_DB=True</code> di file <code>.env</code> lalu jalankan ulang <code>./init-setup.sh</code> dan <code>docker compose restart web</code>. Setelah database selesai dibuat, segera jalankan <code>./scripts/lock-production.sh</code>.
</details>

<details>
<summary><b>2. Browser menampilkan pesan "Not Secure" atau sertifikat SSL gagal terbit?</b></summary>
<br>
Pastikan domain yang Anda masukkan di <code>.env</code> sudah memiliki DNS A-Record yang mengarah ke IP publik VPS Anda dan port 80/443 terbuka. Periksa log Caddy dengan <code>docker compose logs proxy</code>.
</details>

<details>
<summary><b>3. Fitur Chat / Discuss sering muncul tulisan "Connection Lost"?</b></summary>
<br>
Pastikan Anda menggunakan <code>config/Caddyfile</code> dan <code>config/odoo.conf</code> bawaan (<code>proxy_mode = True</code>, routing <code>/websocket*</code> ke port <code>8072</code>).
</details>

<details>
<summary><b>4. Server lambat atau container Database Out of Memory?</b></summary>
<br>
Pada VPS RAM 4 GB, pastikan Swap 2 GB aktif (<code>free -h</code>) dan sesuaikan <code>ODOO_WORKERS</code> serta parameter memori PostgreSQL di <code>.env</code>.
</details>

---

## 🤝 Inisiator & Kontribusi

Proyek ini bersifat sumber terbuka (*Open-Source*) di bawah lisensi **LGPL-3.0**. Diinisiasi dan dikembangkan secara kolaboratif oleh:
- **Amal Produktif** – [amalproduktif.or.id](https://amalproduktif.or.id) (*Lembaga Nazhir Wakaf Produktif & Lead Technical Maintainer*)
- **Forum Wakaf Produktif (FWP)** – [fwp.or.id](https://fwp.or.id) (*Wadah Kolaborasi Nazhir Produktif Nasional*)
- **Asosiasi Nazhir Indonesia (ANI)** – [ani.or.id](https://ani.or.id) (*Asosiasi Resmi Profesi & Kelembagaan Nazhir Indonesia*)
- **Didukung oleh Standar Kompetensi**: LSP Badan Wakaf Indonesia (BWI) & DSAS IAI (PSAK 412/112)

---
*Semoga menjadi amal jariyah bagi para kontributor dan memudahkan seluruh Nazhir di Indonesia mengelola amanah wakaf secara profesional, akuntabel, dan transparan.*
