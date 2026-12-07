#!/usr/bin/env bash
# ==============================================================================
# WAQF ODOO DOCKER - RESTORE UTILITY SCRIPT (v2.0)
# Inisiatif Kolaboratif: Amal Produktif, FWP & Asosiasi Nazhir Indonesia (ANI)
# Standar Akuntansi PSAK 412 (PSAK 112) & Standar LSP BWI
# ==============================================================================
set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
PROJECT_ROOT="$(cd "$SCRIPT_DIR/.." && pwd)"

cd "$PROJECT_ROOT"

AUTO_CONFIRM=false
BACKUP_ARCHIVE=""

for arg in "$@"; do
    case "$arg" in
        --yes|-y)
            AUTO_CONFIRM=true
            ;;
        *)
            BACKUP_ARCHIVE="$arg"
            ;;
    esac
done

if [[ -z "$BACKUP_ARCHIVE" ]]; then
    echo "Penggunaan: $0 [--yes] <path_ke_file_backup.tar.gz>"
    echo "Contoh:     $0 backups/waqf_backup_20260924_120000.tar.gz"
    exit 1
fi

if [[ ! -f "$BACKUP_ARCHIVE" ]]; then
    echo "[ERROR] File backup tidak ditemukan: $BACKUP_ARCHIVE"
    exit 1
fi

if [[ ! -f "$PROJECT_ROOT/.env" ]]; then
    echo "[ERROR] File .env tidak ditemukan di $PROJECT_ROOT"
    exit 1
fi

# shellcheck disable=SC1091
set -a
source "$PROJECT_ROOT/.env"
set +a

PG_USER="${POSTGRES_USER:-odoo}"
PG_MAINT_DB="${POSTGRES_DB:-postgres}"
TEMP_EXTRACT="$PROJECT_ROOT/backups/restore_tmp_$(date +%s)"

cleanup() {
    rm -rf "$TEMP_EXTRACT"
}
trap cleanup EXIT

echo "===================================================================="
echo "          PEMULIHAN DATA (RESTORE) ODOO WAKAF ERP                   "
echo "===================================================================="
echo "PERINGATAN: Tindakan ini akan menimpa database & filestore Odoo"
echo "saat ini dengan isi dari arsip backup:"
echo "-> $BACKUP_ARCHIVE"
echo ""

if [[ "$AUTO_CONFIRM" != true ]]; then
    read -r -p "Ketik 'YA' untuk melanjutkan proses restore: " CONFIRM
    if [[ "$CONFIRM" != "YA" ]]; then
        echo "Pemulihan data dibatalkan oleh pengguna."
        exit 0
    fi
fi

mkdir -p "$TEMP_EXTRACT"

echo "[1/4] Mengekstrak arsip backup..."
tar -xzf "$BACKUP_ARCHIVE" -C "$TEMP_EXTRACT"

HAS_MULTI_DB=false
HAS_LEGACY_DB=false
if [[ -d "$TEMP_EXTRACT/databases" ]] && compgen -G "$TEMP_EXTRACT/databases/*.sql.gz" > /dev/null; then
    HAS_MULTI_DB=true
elif [[ -f "$TEMP_EXTRACT/database.sql.gz" ]]; then
    HAS_LEGACY_DB=true
else
    echo "[ERROR] Arsip backup tidak memiliki dump database ('databases/*.sql.gz' atau 'database.sql.gz') yang valid!"
    exit 1
fi

echo "[2/4] Menghentikan service web Odoo sementara..."
docker compose stop web

restore_single_db() {
    local db_name="$1"
    local dump_file="$2"
    echo "      → Memulihkan database '${db_name}'..."
    docker compose exec -T db psql -U "$PG_USER" -d "$PG_MAINT_DB" -c \
        "SELECT pg_terminate_backend(pid) FROM pg_stat_activity WHERE datname = '${db_name}' AND pid <> pg_backend_pid();" > /dev/null || true
    if [[ "$db_name" != "$PG_MAINT_DB" ]]; then
        docker compose exec -T db dropdb -U "$PG_USER" --if-exists "$db_name"
        docker compose exec -T db createdb -U "$PG_USER" -O "$PG_USER" "$db_name"
    fi
    gunzip -c "$dump_file" | docker compose exec -T db psql -U "$PG_USER" -d "$db_name" > /dev/null
    echo "      ✓ Database '${db_name}' selesai dipulihkan."
}

echo "[3/4] Memulihkan database PostgreSQL..."
if [[ -f "$TEMP_EXTRACT/globals.sql.gz" ]]; then
    gunzip -c "$TEMP_EXTRACT/globals.sql.gz" | docker compose exec -T db psql -U "$PG_USER" -d "$PG_MAINT_DB" > /dev/null 2>&1 || true
fi

if [[ "$HAS_MULTI_DB" == true ]]; then
    for dump_file in "$TEMP_EXTRACT/databases"/*.sql.gz; do
        db_name="$(basename "$dump_file" .sql.gz)"
        restore_single_db "$db_name" "$dump_file"
    done
elif [[ "$HAS_LEGACY_DB" == true ]]; then
    LEGACY_TARGET="${ODOO_DB:-$PG_MAINT_DB}"
    restore_single_db "$LEGACY_TARGET" "$TEMP_EXTRACT/database.sql.gz"
fi

if [[ -s "$TEMP_EXTRACT/filestore.tar.gz" ]]; then
    echo "[4/4] Memulihkan Odoo Filestore ke volume persisten..."
    # Container 'web' sedang berhenti, gunakan one-off container untuk menulis ke volume /var/lib/odoo
    docker compose run --rm --no-deps --user root --entrypoint "" \
        -v "$TEMP_EXTRACT:/backup_restore:ro" \
        web sh -c "mkdir -p /var/lib/odoo && tar -xzf /backup_restore/filestore.tar.gz -C /var/lib/odoo/ && chown -R odoo:odoo /var/lib/odoo"
    echo "      ✓ Filestore berhasil dipulihkan."
else
    echo "[4/4] Tidak ada file filestore untuk dipulihkan; melewati langkah ini."
fi

echo "Menghidupkan kembali service web Odoo..."
docker compose start web

echo "===================================================================="
echo "DATA BERHASIL DIPULIHKAN DENGAN SEMPURNA!"
echo "===================================================================="
