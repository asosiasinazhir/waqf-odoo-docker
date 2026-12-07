# Copyright 2026 Amal Produktif, Forum Wakaf Produktif (FWP) & Asosiasi Nazhir Indonesia (ANI)
# License LGPL-3.0 or later (http://www.gnu.org/licenses/lgpl.html).

from datetime import date, timedelta
from odoo.exceptions import ValidationError
from odoo.tests import TransactionCase, tagged


@tagged("post_install", "-at_install")
class TestPsak112(TransactionCase):

    @classmethod
    def _find_psak_account(cls, category):
        account_model = cls.env["account.account"]
        domain = [("psak112_category", "=", category)]
        if "company_ids" in account_model._fields:
            acc = account_model.search(domain + [("company_ids", "in", [cls.company.id])], limit=1)
        else:
            acc = account_model.search(domain + [("company_id", "=", cls.company.id)], limit=1)
        return acc or account_model.search(domain, limit=1)

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.company = cls.env.company
        cls.acc_cash = cls._find_psak_account("asset_cash_waqf")
        cls.acc_rec = cls._find_psak_account("asset_receivable")
        cls.acc_land = cls._find_psak_account("asset_land")
        cls.acc_net_perm = cls._find_psak_account("net_asset_permanent")
        cls.acc_yield = cls._find_psak_account("revenue_yield")
        cls.acc_nazhir_exp = cls._find_psak_account("expense_nazhir_share")
        cls.acc_nazhir_pay = cls.env["account.account"].search([("code", "=", "210200")], limit=1)
        cls.acc_mgmt_exp = cls._find_psak_account("expense_management")
        cls.acc_dist_exp = cls._find_psak_account("expense_distribution")

        cls.bank_journal = cls.env["account.journal"].create({
            "name": "Bank Syariah Wakaf Test",
            "code": "BSWT",
            "type": "bank",
            "company_id": cls.company.id,
            "default_account_id": cls.acc_cash.id,
        })
        cls.general_journal = cls.env["account.journal"].create({
            "name": "Jurnal Umum Wakaf Test",
            "code": "JUWT",
            "type": "general",
            "company_id": cls.company.id,
        })

    def test_01_shariah_permanent_principal_protection(self):
        # Debiting Aset Neto Terikat Permanen (310100) for expense must fail
        move_forbidden = self.env["account.move"].create({
            "journal_id": self.general_journal.id,
            "date": date.today(),
            "move_type": "entry",
            "company_id": self.company.id,
            "line_ids": [
                (0, 0, {"name": "Debit Pokok Permanen", "account_id": self.acc_net_perm.id, "debit": 1000000.0, "credit": 0.0}),
                (0, 0, {"name": "Debit Beban Salur", "account_id": self.acc_dist_exp.id, "debit": 500000.0, "credit": 0.0}),
                (0, 0, {"name": "Kredit Kas", "account_id": self.acc_cash.id, "debit": 0.0, "credit": 1500000.0}),
            ],
        })
        with self.assertRaises(ValidationError):
            move_forbidden.action_post()

        # Debiting Tanah (130100) alongside management expense must NOT falsely fail
        move_asset_acq = self.env["account.move"].create({
            "journal_id": self.general_journal.id,
            "date": date.today(),
            "move_type": "entry",
            "company_id": self.company.id,
            "line_ids": [
                (0, 0, {"name": "Perolehan Tanah Wakaf", "account_id": self.acc_land.id, "debit": 5000000.0, "credit": 0.0}),
                (0, 0, {"name": "Biaya Notaris PPAT", "account_id": self.acc_mgmt_exp.id, "debit": 500000.0, "credit": 0.0}),
                (0, 0, {"name": "Kredit Kas", "account_id": self.acc_cash.id, "debit": 0.0, "credit": 5500000.0}),
            ],
        })
        move_asset_acq.action_post()
        self.assertEqual(move_asset_acq.state, "posted")

    def test_02_nazhir_share_ten_percent_cap(self):
        today = date.today()
        # Posting yield 10,000,000 and direct mgmt expense 2,000,000 -> net yield = 8,000,000 -> max 10% = 800,000
        move = self.env["account.move"].create({
            "journal_id": self.general_journal.id,
            "date": today,
            "move_type": "entry",
            "company_id": self.company.id,
            "line_ids": [
                (0, 0, {"name": "Kas Masuk", "account_id": self.acc_cash.id, "debit": 8000000.0, "credit": 0.0}),
                (0, 0, {"name": "Beban Kelola", "account_id": self.acc_mgmt_exp.id, "debit": 2000000.0, "credit": 0.0}),
                (0, 0, {"name": "Hasil Kelola", "account_id": self.acc_yield.id, "debit": 0.0, "credit": 10000000.0}),
            ],
        })
        move.action_post()

        share = self.env["waqf.nazhir.share"].create({
            "date_from": today,
            "date_to": today,
            "journal_id": self.general_journal.id,
            "nazhir_expense_account_id": self.acc_nazhir_exp.id,
            "nazhir_payable_account_id": self.acc_nazhir_pay.id,
        })
        share.action_fetch_financial_data()
        self.assertEqual(share.net_yield, 8000000.0)
        self.assertEqual(share.max_allowed_nazhir_share, 800000.0)
        self.assertEqual(share.actual_nazhir_share, 800000.0)

        with self.assertRaises(ValidationError):
            share.write({"actual_nazhir_share": 840000.0})  # 10.5%

        share.action_verify()
        share.action_post_journal()
        self.assertEqual(share.state, "posted")
        self.assertTrue(share.move_id)

        # Defisit / nol tidak boleh ambil hak nazhir
        with self.assertRaises(ValidationError):
            self.env["waqf.nazhir.share"].create({
                "date_from": today,
                "date_to": today,
                "gross_yield": 100000.0,
                "direct_expenses": 200000.0,
                "actual_nazhir_share": 10000.0,
            })

    def test_03_pledge_to_psak112_receipt_and_dashboard_kpis(self):
        wakif = self.env["res.partner"].create({
            "name": "Wakif PSAK Test",
            "is_wakif": True,
            "wakif_type": "individual",
            "nik": "3171010101800003",
        })
        nazhir = self.env["res.partner"].create({"name": "Nazhir PSAK Test"})
        pledge = self.env["waqf.pledge"].create({
            "partner_id": wakif.id,
            "nazhir_id": nazhir.id,
            "waqf_type_id": self.env.ref("waqf_core.waqf_type_cash").id,
            "waqf_nature": "perpetual",
            "amount_nominal": 25000000.0,
            "allotment_purpose": "Klinik Dhuafa",
            "document_number": "AIW/PSAK/2026/01",
            "receipt_journal_id": self.bank_journal.id,
        })
        pledge.action_verify_legal()
        pledge.action_approve_nazhir()
        pledge.action_issue_aiw()
        pledge.action_create_psak112_receipt_move()
        self.assertTrue(pledge.receipt_move_id)
        self.assertEqual(pledge.move_count, 1)

        # Dashboard & cash flow calculation checks
        d_from = date.today()
        d_prev = d_from - timedelta(days=1)
        opening_move = self.env["account.move"].create({
            "journal_id": self.general_journal.id,
            "date": d_prev,
            "move_type": "entry",
            "company_id": self.company.id,
            "line_ids": [
                (0, 0, {"name": "Saldo Awal Kas", "account_id": self.acc_cash.id, "debit": 1000000.0, "credit": 0.0}),
                (0, 0, {"name": "Modal Awal", "account_id": self.acc_net_perm.id, "debit": 0.0, "credit": 1000000.0}),
            ],
        })
        opening_move.action_post()

        day_move = self.env["account.move"].create({
            "journal_id": self.general_journal.id,
            "date": d_from,
            "move_type": "entry",
            "company_id": self.company.id,
            "line_ids": [
                (0, 0, {"name": "Piutang", "account_id": self.acc_rec.id, "debit": 500000.0, "credit": 0.0}),
                (0, 0, {"name": "Beban Kelola", "account_id": self.acc_mgmt_exp.id, "debit": 100000.0, "credit": 0.0}),
                (0, 0, {"name": "Hasil Kelola", "account_id": self.acc_yield.id, "debit": 0.0, "credit": 600000.0}),
            ],
        })
        day_move.action_post()

        dash = self.env["waqf.psak112.report.wizard"].get_dashboard_data(
            date_from=str(d_from), date_to=str(d_from), report_type="cash_flow"
        )
        # Opening cash must only reflect d_prev (1,000,000), not d_from receipt (25,000,000)
        self.assertEqual(dash["data"]["saldo_awal_kas"]["val"], 1000000.0)
        # Total asset includes piutang (500,000) + cash (26,000,000) = 26,500,000
        self.assertEqual(dash["kpis"]["total_aset"], 26500000.0)
        self.assertEqual(dash["data"]["kas_beban_kelola"]["val"], 100000.0)
