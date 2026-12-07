# Copyright 2026 Amal Produktif, Forum Wakaf Produktif (FWP) & Asosiasi Nazhir Indonesia (ANI)
# License LGPL-3.0 or later (http://www.gnu.org/licenses/lgpl.html).

from odoo.exceptions import UserError, ValidationError
from odoo.tests import TransactionCase, tagged


@tagged("post_install", "-at_install")
class TestWaqfDistribution(TransactionCase):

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
        cls.acc_dist = cls._find_psak_account("expense_distribution")
        cls.acc_net_perm = cls._find_psak_account("net_asset_permanent")
        cls.bank_journal = cls.env["account.journal"].create({
            "name": "Bank Penyaluran Wakaf",
            "code": "BPWT",
            "type": "bank",
            "company_id": cls.company.id,
            "default_account_id": cls.acc_cash.id,
        })
        cls.program = cls.env.ref("waqf_distribution.program_education_scholarship")

    def test_01_beneficiary_nik_and_distribution_workflow(self):
        with self.assertRaises(ValidationError):
            self.env["waqf.beneficiary"].create({
                "name": "Mustahiq Invalid NIK",
                "beneficiary_type": "individual",
                "identity_number": "1234",
            })

        beneficiary = self.env["waqf.beneficiary"].create({
            "name": "Ahmad Mustahiq",
            "beneficiary_type": "individual",
            "identity_number": "3275010101900001",
            "sector": "education",
        })

        wakif = self.env["res.partner"].create({
            "name": "Wakif Distribusi",
            "is_wakif": True,
            "wakif_type": "individual",
            "nik": "3171010101800004",
        })
        nazhir = self.env["res.partner"].create({"name": "Nazhir Distribusi"})
        pledge = self.env["waqf.pledge"].create({
            "partner_id": wakif.id,
            "nazhir_id": nazhir.id,
            "waqf_type_id": self.env.ref("waqf_core.waqf_type_cash").id,
            "waqf_nature": "perpetual",
            "amount_nominal": 10000000.0,
            "allotment_purpose": "Beasiswa",
            "document_number": "AIW/DIST/01",
        })
        pledge.action_verify_legal()
        pledge.action_approve_nazhir()
        pledge.action_issue_aiw()

        # Tidak boleh pakai akun permanen sebagai expense_account_id
        with self.assertRaises(ValidationError):
            self.env["waqf.distribution"].create({
                "program_id": self.program.id,
                "beneficiary_id": beneficiary.id,
                "amount": 1000000.0,
                "expense_account_id": self.acc_net_perm.id,
                "journal_id": self.bank_journal.id,
                "disbursement_purpose": "Uji penolakan pokok permanen",
            })

        # Nominal <= 0 ditolak
        with self.assertRaises(ValidationError):
            self.env["waqf.distribution"].create({
                "program_id": self.program.id,
                "beneficiary_id": beneficiary.id,
                "amount": 0.0,
                "expense_account_id": self.acc_dist.id,
                "journal_id": self.bank_journal.id,
                "disbursement_purpose": "Uji nol",
            })

        dist = self.env["waqf.distribution"].create({
            "program_id": self.program.id,
            "beneficiary_id": beneficiary.id,
            "pledge_id": pledge.id,
            "amount": 2500000.0,
            "expense_account_id": self.acc_dist.id,
            "journal_id": self.bank_journal.id,
            "disbursement_purpose": "Beasiswa semester ganjil",
        })
        dist.action_review()

        # Mustahiq belum eligible -> ditolak
        with self.assertRaises(ValidationError):
            dist.action_approve()

        beneficiary.action_set_eligible()
        dist.action_approve()
        dist.action_disburse()

        self.assertEqual(dist.state, "disbursed")
        self.assertTrue(dist.move_id)
        self.assertEqual(dist.move_id.waqf_pledge_id, pledge)
        self.assertEqual(self.program.budget_realized, 2500000.0)
        self.assertEqual(self.program.budget_remaining, 97500000.0)

        with self.assertRaises(UserError):
            dist.action_cancel()

    def test_02_onchange_program_account_lookup(self):
        beneficiary = self.env["waqf.beneficiary"].create({
            "name": "Pesantren Al-Falah",
            "beneficiary_type": "institution",
        })
        dist = self.env["waqf.distribution"].new({
            "program_id": self.program.id,
            "beneficiary_id": beneficiary.id,
            "amount": 500000.0,
            "journal_id": self.bank_journal.id,
            "disbursement_purpose": "Tes onchange",
        })
        dist._onchange_program_id()
        self.assertTrue(dist.expense_account_id)
