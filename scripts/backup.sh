#!/usr/bin/env bash
# ==============================================================================
# WAQF ODOO DOCKER - AUTOMATED BACKUP SCRIPT (v2.0)
# Inisiatif Kolaboratif: Amal Produktif, FWP & Asosiasi Nazhir Indonesia (ANI)
# Standar Akuntansi PSAK 412 (PSAK 112) & Standar LSP BWI
# ==============================================================================
# Mencadangkan seluruh database Odoo aktual (atau DB spesifik via argumen / ODOO_DB),
# PostgreSQL globals/roles, dan Odoo Filestore ke dalam satu arsip .tar.gz.
#
# Penggunaan:
#   ./scripts/backup.sh                  # Auto-deteksi seluruh database Odoo
#   ./scripts/backup.sh waqf_prod        # Cadangkan database spesifik
#
# Cron job harian (pukul 02.00):
#   0 2 * * * cd /opt/waqf-odoo && ./scripts/backup.sh >> /var/log/waqf_backup.log 2>&1
# ==============================================================================
set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
PROJECT_ROOT="$(cd "$SCRIPT_DIR/.." && pwd)"

cd "$PROJECT_ROOT"

# Muat variabel lingkungan dari .env
if [[ -f "$PROJECT_ROOT/.env" ]]; then
    # shellcheck disable=SC1091
    set -a
    source "$PROJECT_ROOT/.env"
    set +a
else
    echo "[$(date '+%Y-%m-%d %H:%M:%S')] [ERROR] File .env tidak ditemukan di $PROJECT_ROOT"
    exit 1
fi

TARGET_DB_INPUT="${1:-${ODOO_DB:-}}"
TIMESTAMP=$(date +"%Y%m%d_%H%M%S")
BACKUP_DIR="${BACKUP_DIR:-$PROJECT_ROOT/backups}"
RETENTION_DAYS="${BACKUP_RETENTION_DAYS:-7}"
TEMP_DIR="$BACKUP_DIR/tmp_${TIMESTAMP}"
BACKUP_FILE="$BACKUP_DIR/waqf_backup_${TIMESTAMP}.tar.gz"

cleanup() {
    rm -rf "$TEMP_DIR"
}
trap cleanup EXIT

echo "===================================================================="
echo "[$(date '+%Y-%m-%d %H:%M:%S')] Memulai proses pencadangan Odoo Wakaf ERP..."
echo "===================================================================="

mkdir -p "$TEMP_DIR/databases"

# 1. Pengecekan container yang berjalan
if ! docker compose ps --services --filter "status=running" | grep -q "^db$"; then
    echo "[$(date '+%Y-%m-%d %H:%M:%S')] [ERROR] Container database (db) tidak berjalan!"
    exit 1
fi

if ! docker compose ps --services --filter "status=running" | grep -q "^web$"; then
    echo "[$(date '+%Y-%m-%d %H:%M:%S')] [ERROR] Container web Odoo (web) tidak berjalan!"
    exit 1
fi

PG_USER="${POSTGRES_USER:-odoo}"
PG_MAINT_DB="${POSTGRES_DB:-postgres}"

# 2. Tentukan daftar database Odoo yang akan dibackup
DB_LIST=()
if [[ -n "$TARGET_DB_INPUT" ]]; then
    DB_LIST+=("$TARGET_DB_INPUT")
else
    while IFS= read -r db_name; do
        [[ -n "$db_name" ]] && DB_LIST+=("$db_name")
    done < <(
        docker compose exec -T db psql -U "$PG_USER" -d "$PG_MAINT_DB" -Atc \
            "SELECT datname FROM pg_database WHERE datistemplate = false AND datname NOT IN ('postgres') ORDER BY datname;"
    )
    if [[ ${#DB_LIST[@]} -eq 0 ]]; then
        echo "[$(date '+%Y-%m-%d %H:%M:%S')] [WARN] Belum ada database Odoo terdeteksi; menggunakan fallback '${PG_MAINT_DB}'."
        DB_LIST+=("$PG_MAINT_DB")
    fi
fi

# 3. Dump globals & setiap database PostgreSQL
echo "[$(date '+%Y-%m-%d %H:%M:%S')] [1/4] Mengekspor PostgreSQL globals dan ${#DB_LIST[@]} database..."
docker compose exec -T db pg_dumpall -U "$PG_USER" --globals-only | gzip > "$TEMP_DIR/globals.sql.gz"

DB_JSON_ITEMS=()
for db_name in "${DB_LIST[@]}"; do
    echo "[$(date '+%Y-%m-%d %H:%M:%S')]       → Dumping database '${db_name}'..."
    dump_path="$TEMP_DIR/databases/${db_name}.sql.gz"
    docker compose exec -T db pg_dump -U "$PG_USER" --no-owner --no-acl "$db_name" | gzip > "$dump_path"
    if [[ ! -s "$dump_path" ]]; then
        echo "[$(date '+%Y-%m-%d %H:%M:%S')] [ERROR] Dump database '${db_name}' kosong atau gagal!"
        exit 1
    fi
    DB_JSON_ITEMS+=("\"${db_name}\"")
    echo "[$(date '+%Y-%m-%d %H:%M:%S')]       ✓ '${db_name}' selesai ($(du -h "$dump_path" | cut -f1))"
done

# 4. Kompresi Odoo Filestore
echo "[$(date '+%Y-%m-%d %H:%M:%S')] [2/4] Mengarsipkan Odoo Filestore (/var/lib/odoo/filestore)..."
docker compose exec -T web sh -c 'if [ -d /var/lib/odoo/filestore ]; then tar -czf - -C /var/lib/odoo filestore; fi' > "$TEMP_DIR/filestore.tar.gz" 2>/dev/null || true

if [[ ! -s "$TEMP_DIR/filestore.tar.gz" ]]; then
    echo "[$(date '+%Y-%m-%d %H:%M:%S')] [WARN] Filestore kosong atau belum terbuat. Membuat arsip kosong..."
    tar -czf "$TEMP_DIR/filestore.tar.gz" -T /dev/null
fi
echo "[$(date '+%Y-%m-%d %H:%M:%S')]       ✓ Filestore berhasil diarsipkan ($(du -h "$TEMP_DIR/filestore.tar.gz" | cut -f1))"

# 5. Buat file manifest informasi backup
DBS_JSON=$(IFS=,; echo "${DB_JSON_ITEMS[*]}")
cat <<EOF > "$TEMP_DIR/manifest.json"
{
  "format_version": "2.0",
  "system": "waqf-odoo-docker",
  "organization": "Amal Produktif, Forum Wakaf Produktif (FWP) & Asosiasi Nazhir Indonesia (ANI)",
  "standard": "PSAK 412 (112) & LSP BWI",
  "timestamp": "${TIMESTAMP}",
  "databases": [${DBS_JSON}],
  "created_at": "$(date -u +"%Y-%m-%dT%H:%M:%SZ")"
}
EOF

# 6. Gabungkan ke dalam satu arsip terenkapsulasi
echo "[$(date '+%Y-%m-%d %H:%M:%S')] [3/4] Menggabungkan arsip backup final..."
tar -czf "$BACKUP_FILE" -C "$TEMP_DIR" databases globals.sql.gz filestore.tar.gz manifest.json

BACKUP_SIZE=$(du -h "$BACKUP_FILE" | cut -f1)
echo "[$(date '+%Y-%m-%d %H:%M:%S')]       ✓ File backup selesai dibuat: $BACKUP_FILE ($BACKUP_SIZE)"

# 7. Rotasi Backup Lokal (> RETENTION_DAYS hari)
echo "[$(date '+%Y-%m-%d %H:%M:%S')] [4/4] Memeriksa rotasi backup lokal (> $RETENTION_DAYS hari)..."
find "$BACKUP_DIR" -name "waqf_backup_*.tar.gz" -type f -mtime +"$RETENTION_DAYS" -exec rm -f {} \;
echo "[$(date '+%Y-%m-%d %H:%M:%S')]       ✓ Pembersihan file usang selesai."

# 8. Upload Offsite via Rclone (Jika dikonfigurasi)
if [[ -n "${RCLONE_REMOTE:-}" ]]; then
    echo "[$(date '+%Y-%m-%d %H:%M:%S')] [OFFSITE] Mengunggah backup ke cloud storage (${RCLONE_REMOTE}:${RCLONE_DEST_PATH:-WaqfOdooBackups})..."
    if command -v rclone &> /dev/null; then
        rclone copy "$BACKUP_FILE" "${RCLONE_REMOTE}:${RCLONE_DEST_PATH:-WaqfOdooBackups}" --stats-one-line -v
        echo "[$(date '+%Y-%m-%d %H:%M:%S')]       ✓ Upload offsite selesai."
        rclone delete --min-age "${RETENTION_DAYS}d" "${RCLONE_REMOTE}:${RCLONE_DEST_PATH:-WaqfOdooBackups}" 2>/dev/null || true
    else
        echo "[$(date '+%Y-%m-%d %H:%M:%S')] [WARN] Rclone tidak terpasang di host. Lewati upload offsite."
    fi
fi

echo "===================================================================="
echo "[$(date '+%Y-%m-%d %H:%M:%S')] PROSES BACKUP SELESAI DENGAN SUKSES!"
echo "===================================================================="
