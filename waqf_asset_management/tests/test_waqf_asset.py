# Copyright 2026 Amal Produktif, Forum Wakaf Produktif (FWP) & Asosiasi Nazhir Indonesia (ANI)
# License LGPL-3.0 or later (http://www.gnu.org/licenses/lgpl.html).

from datetime import date
from odoo.exceptions import ValidationError
from odoo.tests import TransactionCase, tagged


@tagged("post_install", "-at_install")
class TestWaqfAssetManagement(TransactionCase):

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.wakif = cls.env["res.partner"].create({
            "name": "Wakif Tanah",
            "is_wakif": True,
            "wakif_type": "individual",
            "nik": "3171010101800005",
        })
        cls.nazhir = cls.env["res.partner"].create({"name": "Nazhir Aset"})

    def test_01_asset_validations_inspection_and_aiw_link(self):
        with self.assertRaises(ValidationError):
            self.env["waqf.asset"].create({
                "name": "Tanah Negatif",
                "land_area": -10.0,
            })

        with self.assertRaises(ValidationError):
            self.env["waqf.asset"].create({
                "name": "GPS Invalid",
                "geolocation_lat": 95.0,
            })

        pledge = self.env["waqf.pledge"].create({
            "partner_id": self.wakif.id,
            "nazhir_id": self.nazhir.id,
            "waqf_type_id": self.env.ref("waqf_core.waqf_type_land").id,
            "waqf_nature": "perpetual",
            "estimated_value": 500000000.0,
            "land_certificate_type": "shm",
            "land_certificate_number": "SHM-WQF-001",
            "land_area_m2": 1200.0,
            "asset_location": "Jl. Wakaf Produktif No. 1",
            "allotment_purpose": "Kompleks Pesantren",
            "document_number": "AIW/ASET/2026/01",
        })
        pledge.action_verify_legal()
        pledge.action_approve_nazhir()
        pledge.action_issue_aiw()
        pledge.action_create_waqf_asset()

        self.assertEqual(pledge.asset_count, 1)
        asset = pledge.asset_ids[0]
        self.assertEqual(asset.legal_status, "shm_waqf")
        self.assertEqual(asset.land_area, 1200.0)
        self.assertEqual(asset.acquisition_value, 500000000.0)

        asset.write({"geolocation_lat": -6.2088, "geolocation_lng": 106.8456})
        self.assertIn("google.com/maps?q=-6.2088,106.8456", asset.map_url)

        inspection = self.env["waqf.asset.inspection"].create({
            "asset_id": asset.id,
            "date": date.today(),
            "inspection_type": "routine",
            "condition_observed": "fair",
            "boundary_status": "safe",
            "findings": "Pagar utara perlu pengecatan ulang.",
            "action_status": "pending",
        })
        self.assertEqual(asset.asset_condition, "fair")
        self.assertEqual(asset.inspection_count, 1)
        self.assertEqual(asset.last_inspection_date, inspection.date)
