# Copyright 2026 Amal Produktif, Forum Wakaf Produktif (FWP) & Asosiasi Nazhir Indonesia (ANI)
# License LGPL-3.0 or later (http://www.gnu.org/licenses/lgpl.html).

from datetime import date, timedelta
from odoo.exceptions import ValidationError
from odoo.tests import TransactionCase, tagged


@tagged("post_install", "-at_install")
class TestWaqfCash(TransactionCase):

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
        cls.acc_mdr = cls.env.ref("waqf_cash.account_5202_mdr_subsidy")
        cls.bank_journal = cls.env["account.journal"].create({
            "name": "LKS-PWU BSI Test",
            "code": "BSIC",
            "type": "bank",
            "company_id": cls.company.id,
            "default_account_id": cls.acc_cash.id,
        })
        cls.wakif = cls.env["res.partner"].create({
            "name": "Wakif Wakaf Uang",
            "is_wakif": True,
            "wakif_type": "individual",
            "nik": "3171010101800006",
        })

    def test_01_swu_mdr_subsidy_and_temporary_return_rules(self):
        receipt_perm = self.env["waqf.cash.receipt"].create({
            "partner_id": self.wakif.id,
            "waqf_nature": "perpetual",
            "journal_id": self.bank_journal.id,
            "amount_gross": 1000000.0,
            "mdr_fee_amount": 7000.0,
        })
        self.assertEqual(receipt_perm.amount_net_received, 993000.0)
        self.assertFalse(receipt_perm.principal_utuh_verified)

        # Harus ditolak bila ada MDR tanpa akun subsidi
        with self.assertRaises(ValidationError):
            receipt_perm.action_confirm()

        receipt_perm.write({"mdr_subsidy_account_id": self.acc_mdr.id})
        self.assertTrue(receipt_perm.principal_utuh_verified)
        receipt_perm.action_verify()
        receipt_perm.action_confirm()
        self.assertEqual(receipt_perm.state, "confirmed")
        self.assertEqual(sum(receipt_perm.move_id.line_ids.mapped("credit")), 1000000.0)

        # Wakaf abadi haram dikembalikan pokoknya
        with self.assertRaises(ValidationError):
            receipt_perm.action_return_principal()

        # Wakaf temporer boleh dikembalikan setelah jatuh tempo
        today = date.today()
        receipt_temp = self.env["waqf.cash.receipt"].create({
            "partner_id": self.wakif.id,
            "waqf_nature": "temporary",
            "period_years": 2,
            "date": today,
            "maturity_date": today + timedelta(days=730),
            "journal_id": self.bank_journal.id,
            "amount_gross": 5000000.0,
        })
        receipt_temp.action_confirm()
        receipt_temp.action_return_principal()
        self.assertEqual(receipt_temp.state, "matured_returned")
        self.assertTrue(receipt_temp.return_move_id)

    def test_02_placement_yield_and_nazhir_share_integration(self):
        today = date.today()
        placement = self.env["waqf.cash.placement"].create({
            "instrument_type": "cwls",
            "institution_name": "Kementerian Keuangan RI / BWI",
            "certificate_ref": "SWR004-001",
            "placement_date": today,
            "maturity_date": today + timedelta(days=365),
            "principal_amount": 100000000.0,
            "expected_yield_rate": 6.5,
            "cash_journal_id": self.bank_journal.id,
        })
        placement.action_activate()
        self.assertEqual(placement.state, "active")
        self.assertTrue(placement.placement_move_id)

        yld = self.env["waqf.cash.yield"].create({
            "placement_id": placement.id,
            "date": today,
            "amount": 500000.0,
            "journal_id": self.bank_journal.id,
        })
        yld.action_post_yield()
        self.assertEqual(yld.state, "posted")
        self.assertEqual(placement.total_yield_received, 500000.0)

        placement.action_mature()
        self.assertEqual(placement.state, "matured")
        self.assertTrue(placement.redemption_move_id)

        # Verifikasi masuk ke perhitungan Hak Nazhir
        share = self.env["waqf.nazhir.share"].create({
            "date_from": today,
            "date_to": today,
        })
        share.action_fetch_financial_data()
        self.assertGreaterEqual(share.gross_yield, 500000.0)
