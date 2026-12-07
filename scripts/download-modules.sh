#!/usr/bin/env bash
# ==============================================================================
# WAQF ODOO DOCKER - MODULE DOWNLOAD & UPDATE UTILITY
# Inisiatif Kolaboratif: Amal Produktif, FWP & Asosiasi Nazhir Indonesia (ANI)
# Standar Akuntansi PSAK 412 (PSAK 112) & Standar LSP BWI
# ==============================================================================
set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
PROJECT_ROOT="$(cd "$SCRIPT_DIR/.." && pwd)"
EXTRA_ADDONS_DIR="$PROJECT_ROOT/extra-addons"
CACHE_DIR="$PROJECT_ROOT/.cache/waqf-odoo-modules"

# Muat konfigurasi dari .env jika tersedia
if [[ -f "$PROJECT_ROOT/.env" ]]; then
    # shellcheck disable=SC1091
    set -a
    source "$PROJECT_ROOT/.env"
    set +a
fi

# Default repositori resmi ekosistem modul wakaf ANI / FWP / Amal Produktif
REPO_URL="${WAQF_MODULES_REPO:-https://github.com/asosiasinazhir/waqf-odoo-modules.git}"
BRANCH="${WAQF_MODULES_BRANCH:-19.0}"

echo "===================================================================="
echo "    UNDUH / PERBARUI MODUL WAKAF (PSAK 412/112 & LSP BWI)          "
echo "===================================================================="
echo "Direktori target: $EXTRA_ADDONS_DIR"
echo "Repositori:       $REPO_URL"
echo "Branch:           $BRANCH"
echo ""

mkdir -p "$EXTRA_ADDONS_DIR" "$PROJECT_ROOT/.cache"

if [[ -d "$CACHE_DIR/.git" ]]; then
    echo "Memperbarui cache repositori modul (git pull)..."
    git -C "$CACHE_DIR" remote set-url origin "$REPO_URL"
    git -C "$CACHE_DIR" fetch origin "$BRANCH" 2>/dev/null || git -C "$CACHE_DIR" fetch origin "19.0" 2>/dev/null || true
    git -C "$CACHE_DIR" checkout "$BRANCH" 2>/dev/null || git -C "$CACHE_DIR" checkout "19.0" 2>/dev/null || true
    git -C "$CACHE_DIR" pull --ff-only 2>/dev/null || git -C "$CACHE_DIR" reset --hard "origin/${BRANCH}" 2>/dev/null || true
else
    echo "Mengkloning modul wakaf ke cache lokal..."
    if git clone --branch "$BRANCH" --depth 1 "$REPO_URL" "$CACHE_DIR" 2>/dev/null; then
        echo "✓ Kloning modul wakaf (branch ${BRANCH}) berhasil."
    elif git clone --branch "19.0" --depth 1 "$REPO_URL" "$CACHE_DIR" 2>/dev/null; then
        echo "✓ Kloning modul wakaf (fallback branch 19.0) berhasil."
    else
        echo "[INFO] Repositori remote tidak dapat dijangkau atau bersifat privat."
        echo "Sistem tetap menggunakan 6 modul wakaf bawaan di /mnt/waqf-addons."
        exit 0
    fi
fi

# Salin setiap folder modul (yang memiliki __manifest__.py) langsung ke extra-addons/
# agar langsung terbaca Odoo pada addons_path=/mnt/extra-addons
UPDATED_COUNT=0
for mod_dir in "$CACHE_DIR"/*/; do
    [[ -d "$mod_dir" ]] || continue
    mod_name="$(basename "$mod_dir")"
    if [[ -f "${mod_dir}__manifest__.py" ]]; then
        rm -rf "${EXTRA_ADDONS_DIR:?}/${mod_name}"
        cp -a "$mod_dir" "${EXTRA_ADDONS_DIR}/${mod_name}"
        echo "  ✓ Tersinkron ke extra-addons/${mod_name}"
        UPDATED_COUNT=$((UPDATED_COUNT + 1))
    fi
done

chmod -R 755 "$EXTRA_ADDONS_DIR"

echo ""
echo "Total modul tersinkron ke extra-addons: ${UPDATED_COUNT}"
echo "Untuk memperbarui aplikasi di Odoo:"
echo "1. Restart container web: docker compose restart web"
echo "2. Masuk ke Odoo sebagai Administrator -> Apps -> Update Apps List."
echo "3. Upgrade modul yang diperbarui."
echo "===================================================================="
