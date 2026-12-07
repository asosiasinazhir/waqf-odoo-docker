# Copyright 2026 Amal Produktif, Forum Wakaf Produktif (FWP) & Asosiasi Nazhir Indonesia (ANI)
# License LGPL-3.0 or later (http://www.gnu.org/licenses/lgpl.html).

{
    "name": "Wakaf Produktif & Manajemen Properti - Kontrak Sewa, Ijarah & Pemeliharaan",
    "summary": "Manajemen Kontrak Sewa/Ijarah Aset Produktif, Penagihan Sewa ke PSAK 412, dan Pemeliharaan Aset Fisik",
    "version": "19.0.1.0.0",
    "category": "Accounting/Localizations",
    "author": "Amal Produktif, Forum Wakaf Produktif (FWP), Asosiasi Nazhir Indonesia (ANI), Odoo Community Association (OCA)",
    "website": "https://amalproduktif.or.id, https://fwp.or.id, https://ani.or.id",
    "license": "LGPL-3",
    "application": True,
    "installable": True,
    "auto_install": False,
    "depends": [
        "base",
        "mail",
        "account",
        "waqf_core",
        "l10n_id_waqf_psak112",
        "waqf_asset_management",
    ],
    "data": [
        "security/waqf_property_security.xml",
        "security/ir.model.access.csv",
        "data/ir_sequence_data.xml",
        "views/waqf_property_lease_views.xml",
        "views/waqf_property_billing_views.xml",
        "views/waqf_property_maintenance_views.xml",
        "views/waqf_asset_views.xml",
        "views/waqf_property_menus.xml",
        "report/waqf_property_report.xml",
        "report/waqf_property_template.xml",
    ],
    "images": [
        "static/description/icon.png",
    ],
}
