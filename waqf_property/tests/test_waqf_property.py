# Copyright 2026 Amal Produktif, Forum Wakaf Produktif (FWP) & Asosiasi Nazhir Indonesia (ANI)
# License LGPL-3.0 or later (http://www.gnu.org/licenses/lgpl.html).

from datetime import date, timedelta
from odoo.exceptions import ValidationError
from odoo.tests import TransactionCase, tagged


@tagged("post_install", "-at_install")
class TestWaqfProperty(TransactionCase):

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
        cls.acc_net_perm = cls._find_psak_account("net_asset_permanent")
        cls.bank_journal = cls.env["account.journal"].create({
            "name": "Bank Properti Wakaf",
            "code": "BPWP",
            "type": "bank",
            "company_id": cls.company.id,
            "default_account_id": cls.acc_cash.id,
        })
        cls.tenant = cls.env["res.partner"].create({"name": "PT Mitra Syariah Utama"})

    def test_01_lease_billing_and_maintenance_workflow(self):
        today = date.today()
        disputed_asset = self.env["waqf.asset"].create({
            "name": "Tanah Sengketa",
            "legal_status": "dispute",
            "utilization_type": "idle",
        })
        disputed_lease = self.env["waqf.property.lease"].create({
            "asset_id": disputed_asset.id,
            "tenant_id": self.tenant.id,
            "date_start": today,
            "date_end": today + timedelta(days=365),
            "rent_amount": 12000000.0,
            "journal_id": self.bank_journal.id,
        })
        with self.assertRaises(ValidationError):
            disputed_lease.action_activate()

        asset = self.env["waqf.asset"].create({
            "name": "Ruko Wakaf Produktif",
            "asset_type": "building",
            "legal_status": "shm_waqf",
            "utilization_type": "idle",
            "asset_condition": "damaged",
        })
        lease = self.env["waqf.property.lease"].create({
            "asset_id": asset.id,
            "tenant_id": self.tenant.id,
            "contract_type": "ijarah",
            "date_start": today,
            "date_end": today + timedelta(days=365),
            "rent_amount": 15000000.0,
            "journal_id": self.bank_journal.id,
        })
        lease.action_activate()
        self.assertEqual(lease.state, "active")
        self.assertEqual(asset.utilization_type, "productive_commercial")

        lease.action_generate_billing()
        self.assertEqual(lease.billing_count, 1)
        billing = lease.billing_ids[0]
        billing.action_invoice()
        billing.action_mark_paid()
        self.assertEqual(billing.state, "paid")
        self.assertTrue(billing.move_id)
        self.assertEqual(asset.total_property_revenue, 15000000.0)

        # Pemeliharaan tidak boleh memakai akun pokok permanen
        with self.assertRaises(ValidationError):
            self.env["waqf.property.maintenance"].create({
                "asset_id": asset.id,
                "description": "Renovasi atap",
                "actual_cost": 1000000.0,
                "expense_account_id": self.acc_net_perm.id,
            })

        inspection = self.env["waqf.asset.inspection"].create({
            "asset_id": asset.id,
            "date": today,
            "condition_observed": "damaged",
            "findings": "Atap bocor.",
            "action_status": "pending",
        })
        maint = self.env["waqf.property.maintenance"].create({
            "asset_id": asset.id,
            "inspection_id": inspection.id,
            "maintenance_type": "corrective",
            "description": "Perbaikan atap ruko",
            "estimated_cost": 2000000.0,
            "actual_cost": 1800000.0,
            "journal_id": self.bank_journal.id,
        })
        maint.action_approve()
        maint.action_start()
        maint.action_complete()

        self.assertEqual(maint.state, "done")
        self.assertTrue(maint.move_id)
        self.assertEqual(inspection.action_status, "completed")
        self.assertEqual(inspection.realized_cost, 1800000.0)
        self.assertEqual(asset.asset_condition, "good")
        self.assertEqual(asset.total_maintenance_cost, 1800000.0)
