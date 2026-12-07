# Copyright 2026 Amal Produktif, Forum Wakaf Produktif (FWP) & Asosiasi Nazhir Indonesia (ANI)
# License LGPL-3.0 or later (http://www.gnu.org/licenses/lgpl.html).

from datetime import date, timedelta
from odoo.exceptions import ValidationError
from odoo.tests import TransactionCase, tagged


@tagged("post_install", "-at_install")
class TestWaqfCore(TransactionCase):

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.Partner = cls.env["res.partner"]
        cls.Pledge = cls.env["waqf.pledge"]
        cls.waqf_type_cash = cls.env.ref("waqf_core.waqf_type_cash")
        cls.waqf_type_land = cls.env.ref("waqf_core.waqf_type_land")
        cls.nazhir = cls.Partner.create({"name": "Yayasan Nazhir Amanah"})

    def test_01_wakif_nik_and_kyc_workflow(self):
        with self.assertRaises(ValidationError):
            self.Partner.create({
                "name": "Wakif Invalid NIK",
                "is_wakif": True,
                "wakif_type": "individual",
                "nik": "12345",
            })

        partner = self.Partner.create({
            "name": "Budi Santoso",
            "is_wakif": False,
            "nik": "bad_nik",
        })
        with self.assertRaises(ValidationError):
            partner.write({"is_wakif": True, "wakif_type": "individual"})

        wakif = self.Partner.create({
            "name": "H. Ahmad Wakif",
            "is_wakif": True,
            "wakif_type": "individual",
            "nik": "3171010101800001",
        })
        self.assertEqual(wakif.kyc_status, "unverified")
        wakif.action_verify_kyc()
        self.assertEqual(wakif.kyc_status, "verified")
        wakif.action_reject_kyc()
        self.assertEqual(wakif.kyc_status, "rejected")

    def test_02_pledge_validations_and_workflow(self):
        wakif = self.Partner.create({
            "name": "Wakif Valid",
            "is_wakif": True,
            "wakif_type": "individual",
            "nik": "3171010101800002",
        })

        # Wakaf uang <= 0 ditolak
        with self.assertRaises(ValidationError):
            self.Pledge.create({
                "partner_id": wakif.id,
                "nazhir_id": self.nazhir.id,
                "waqf_type_id": self.waqf_type_cash.id,
                "waqf_nature": "perpetual",
                "amount_nominal": 0.0,
                "allotment_purpose": "Beasiswa santri",
            })

        # Wakaf temporer tanpa jangka waktu atau return_date <= date_pledge ditolak
        today = date.today()
        with self.assertRaises(ValidationError):
            self.Pledge.create({
                "partner_id": wakif.id,
                "nazhir_id": self.nazhir.id,
                "waqf_type_id": self.waqf_type_cash.id,
                "waqf_nature": "temporary",
                "period_years": 0,
                "amount_nominal": 5000000.0,
                "allotment_purpose": "Modal UMKM",
            })
        with self.assertRaises(ValidationError):
            self.Pledge.create({
                "partner_id": wakif.id,
                "nazhir_id": self.nazhir.id,
                "waqf_type_id": self.waqf_type_cash.id,
                "waqf_nature": "temporary",
                "period_years": 5,
                "date_pledge": today,
                "return_date": today - timedelta(days=1),
                "amount_nominal": 5000000.0,
                "allotment_purpose": "Modal UMKM",
            })

        pledge = self.Pledge.create({
            "partner_id": wakif.id,
            "nazhir_id": self.nazhir.id,
            "waqf_type_id": self.waqf_type_cash.id,
            "waqf_nature": "perpetual",
            "amount_nominal": 10000000.0,
            "allotment_purpose": "Beasiswa pendidikan dhuafa",
        })
        self.assertEqual(pledge.total_asset_value, 10000000.0)
        pledge.action_verify_legal()
        self.assertEqual(pledge.state, "verified_legal")
        pledge.action_approve_nazhir()
        self.assertEqual(pledge.state, "approved_nazhir")
        with self.assertRaises(ValidationError):
            pledge.action_issue_aiw()
        pledge.write({"document_number": "AIW/KUA/2026/001"})
        pledge.action_issue_aiw()
        self.assertEqual(pledge.state, "issued")
        self.assertEqual(wakif.total_waqf_amount, 10000000.0)
