# Copyright 2026 Amal Produktif, Forum Wakaf Produktif (FWP) & Asosiasi Nazhir Indonesia (ANI)
# License LGPL-3.0 or later (http://www.gnu.org/licenses/lgpl.html).

from odoo import api, fields, models, _


class WaqfAsset(models.Model):
    _inherit = "waqf.asset"

    lease_ids = fields.One2many(
        comodel_name="waqf.property.lease",
        inverse_name="asset_id",
        string="Kontrak Sewa / Ijarah",
    )
    lease_count = fields.Integer(
        string="Jumlah Kontrak",
        compute="_compute_property_stats",
    )
    maintenance_ids = fields.One2many(
        comodel_name="waqf.property.maintenance",
        inverse_name="asset_id",
        string="Riwayat Pemeliharaan",
    )
    maintenance_count = fields.Integer(
        string="Jumlah Pemeliharaan",
        compute="_compute_property_stats",
    )
    total_property_revenue = fields.Monetary(
        string="Total Pendapatan Sewa Tertagih",
        currency_field="currency_id",
        compute="_compute_property_stats",
    )
    total_maintenance_cost = fields.Monetary(
        string="Total Realisasi Pemeliharaan",
        currency_field="currency_id",
        compute="_compute_property_stats",
    )

    @api.depends(
        "lease_ids",
        "lease_ids.total_collected",
        "maintenance_ids",
        "maintenance_ids.state",
        "maintenance_ids.actual_cost",
    )
    def _compute_property_stats(self):
        for rec in self:
            rec.lease_count = len(rec.lease_ids)
            rec.maintenance_count = len(rec.maintenance_ids)
            rec.total_property_revenue = sum(rec.lease_ids.mapped("total_collected"))
            done_maint = rec.maintenance_ids.filtered(lambda m: m.state == "done")
            rec.total_maintenance_cost = sum(done_maint.mapped("actual_cost"))

    def action_view_leases(self):
        self.ensure_one()
        return {
            "name": _("Kontrak Sewa: %s") % self.name,
            "type": "ir.actions.act_window",
            "res_model": "waqf.property.lease",
            "view_mode": "list,form",
            "domain": [("asset_id", "=", self.id)],
            "context": {"default_asset_id": self.id},
        }

    def action_view_maintenances(self):
        self.ensure_one()
        return {
            "name": _("Pemeliharaan: %s") % self.name,
            "type": "ir.actions.act_window",
            "res_model": "waqf.property.maintenance",
            "view_mode": "list,form",
            "domain": [("asset_id", "=", self.id)],
            "context": {"default_asset_id": self.id},
        }
