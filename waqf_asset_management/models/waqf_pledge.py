# Copyright 2026 Amal Produktif, Forum Wakaf Produktif (FWP) & Asosiasi Nazhir Indonesia (ANI)
# License LGPL-3.0 or later (http://www.gnu.org/licenses/lgpl.html).

from odoo import api, fields, models, _
from odoo.exceptions import UserError


class WaqfPledge(models.Model):
    _inherit = "waqf.pledge"

    asset_ids = fields.One2many(
        comodel_name="waqf.asset",
        inverse_name="pledge_id",
        string="Aset Fisik Terdaftar",
    )
    asset_count = fields.Integer(
        string="Jumlah Aset Fisik",
        compute="_compute_asset_count",
    )

    @api.depends("asset_ids")
    def _compute_asset_count(self):
        for rec in self:
            rec.asset_count = len(rec.asset_ids)

    def action_create_waqf_asset(self):
        """Daftarkan aset fisik (tanah/bangunan/sarana) secara otomatis dari AIW/APAIW terbit."""
        self.ensure_one()
        if self.state != "issued":
            raise UserError(_("Pendaftaran aset fisik hanya dapat dilakukan setelah AIW/APAIW berstatus Terbit."))
        if self.waqf_category == "movable_cash":
            raise UserError(_("AIW kategori Wakaf Uang tidak didaftarkan sebagai aset fisik tanah/bangunan."))

        type_map = {
            "WQF-LAND": "land",
            "WQF-BLD": "building",
            "WQF-VEH": "vehicle",
        }
        legal_map = {
            "shm": "shm_waqf",
            "girik": "girik_letter_c",
            "hgb": "hgb_hp",
            "hgu": "hgb_hp",
        }
        asset_type = type_map.get(self.waqf_type_id.code, "other")
        legal_status = legal_map.get(self.land_certificate_type, "aiw_in_process")
        asset_name = _("%s - %s") % (self.waqf_type_id.name, self.partner_id.name)

        asset = self.env["waqf.asset"].create({
            "name": asset_name,
            "asset_type": asset_type,
            "waqf_nature": self.waqf_nature,
            "pledge_id": self.id,
            "partner_id": self.partner_id.id,
            "legal_status": legal_status,
            "bpn_certificate_number": self.land_certificate_number,
            "land_area": self.land_area_m2,
            "building_area": self.building_area_m2,
            "street": self.asset_location,
            "acquisition_value": self.estimated_value,
            "current_appraised_value": self.estimated_value,
            "company_id": self.company_id.id,
        })
        self.message_post(
            body=_("Aset fisik wakaf baru (%s) berhasil didaftarkan dari AIW ini.") % asset.code
        )
        return {
            "name": _("Aset Fisik Wakaf"),
            "type": "ir.actions.act_window",
            "res_model": "waqf.asset",
            "res_id": asset.id,
            "view_mode": "form",
            "target": "current",
        }

    def action_view_assets(self):
        self.ensure_one()
        return {
            "name": _("Aset Fisik: %s") % self.name,
            "type": "ir.actions.act_window",
            "res_model": "waqf.asset",
            "view_mode": "list,form",
            "domain": [("pledge_id", "=", self.id)],
            "context": {"default_pledge_id": self.id},
        }
