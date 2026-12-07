# Copyright 2026 Amal Produktif, Forum Wakaf Produktif (FWP) & Asosiasi Nazhir Indonesia (ANI)
# License LGPL-3.0 or later (http://www.gnu.org/licenses/lgpl.html).

{
    "name": "Wakaf Uang & Portofolio Syariah - LKS-PWU, CWLS & Deposito Mudharabah",
    "summary": "Pengelolaan Wakaf Uang (SWU), Proteksi Pokok Utuh 100% atas MDR Fee, Penempatan CWLS/SBSN/Mudharabah & Kupon Bagi Hasil",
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
    ],
    "data": [
        "security/waqf_cash_security.xml",
        "security/ir.model.access.csv",
        "data/ir_sequence_data.xml",
        "data/waqf_cash_account_data.xml",
        "views/waqf_cash_receipt_views.xml",
        "views/waqf_cash_placement_views.xml",
        "views/waqf_cash_yield_views.xml",
        "views/waqf_cash_menus.xml",
        "report/waqf_swu_report.xml",
        "report/waqf_swu_template.xml",
    ],
    "images": [
        "static/description/icon.png",
    ],
}
