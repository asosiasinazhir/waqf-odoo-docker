# Copyright 2026 Amal Produktif, Forum Wakaf Produktif (FWP) & Asosiasi Nazhir Indonesia (ANI)
# License LGPL-3.0 or later (http://www.gnu.org/licenses/lgpl.html).

from odoo import api, fields, models, _
from odoo.exceptions import UserError, ValidationError

from .psak_utils import find_psak112_account


class WaqfPropertyMaintenance(models.Model):
    _name = "waqf.property.maintenance"
    _description = "Pemeliharaan & Perbaikan Aset Fisik Wakaf"
    _inherit = ["mail.thread", "mail.activity.mixin"]
    _order = "date_request desc, id desc"

    name = fields.Char(
        string="Nomor Perintah Kerja",
        required=True,
        copy=False,
        readonly=True,
        index=True,
        default="/",
        tracking=True,
    )
    asset_id = fields.Many2one(
        comodel_name="waqf.asset",
        string="Aset Wakaf Fisik",
        required=True,
        tracking=True,
    )
    inspection_id = fields.Many2one(
        comodel_name="waqf.asset.inspection",
        string="Rujukan Log Inspeksi",
        domain="[('asset_id', '=', asset_id)]",
    )
    maintenance_type = fields.Selection(
        selection=[
            ("preventive", "Pemeliharaan Rutin / Preventif"),
            ("corrective", "Perbaikan Kerusakan"),
            ("renovation", "Renovasi / Peningkatan Nilai Aset"),
        ],
        string="Jenis Pemeliharaan",
        default="preventive",
        required=True,
        tracking=True,
    )
    vendor_id = fields.Many2one(
        comodel_name="res.partner",
        string="Kontraktor / Vendor",
    )
    date_request = fields.Date(
        string="Tanggal Pengajuan",
        required=True,
        default=fields.Date.context_today,
        tracking=True,
    )
    date_completed = fields.Date(
        string="Tanggal Selesai",
        tracking=True,
    )
    description = fields.Text(
        string="Uraian Pekerjaan Pemeliharaan",
        required=True,
    )
    estimated_cost = fields.Monetary(
        string="Estimasi Biaya",
        currency_field="currency_id",
        default=0.0,
    )
    actual_cost = fields.Monetary(
        string="Biaya Realisasi",
        currency_field="currency_id",
        default=0.0,
        tracking=True,
    )
    expense_account_id = fields.Many2one(
        comodel_name="account.account",
        string="Akun Beban Pemeliharaan (PSAK 412)",
        domain="[('is_waqf_account', '=', True), ('waqf_net_asset_type', '=', 'unrestricted'), ('account_type', '=', 'expense')]",
    )
    journal_id = fields.Many2one(
        comodel_name="account.journal",
        string="Jurnal Kas/Bank Pembayaran",
        domain="[('type', 'in', ('bank', 'cash'))]",
    )
    move_id = fields.Many2one(
        comodel_name="account.move",
        string="Entri Jurnal Pemeliharaan",
        readonly=True,
        copy=False,
    )
    state = fields.Selection(
        selection=[
            ("draft", "Draf"),
            ("approved", "Disetujui"),
            ("in_progress", "Sedang Dikerjakan"),
            ("done", "Selesai"),
            ("cancel", "Dibatalkan"),
        ],
        string="Status",
        default="draft",
        required=True,
        tracking=True,
    )
    currency_id = fields.Many2one(
        comodel_name="res.currency",
        string="Mata Uang",
        default=lambda self: self.env.company.currency_id,
        required=True,
    )
    company_id = fields.Many2one(
        comodel_name="res.company",
        string="Entitas Nazhir",
        default=lambda self: self.env.company,
        required=True,
    )

    @api.model_create_multi
    def create(self, vals_list):
        for vals in vals_list:
            if vals.get("name", "/") == "/":
                vals["name"] = self.env["ir.sequence"].next_by_code("waqf.property.maintenance") or "/"
        return super().create(vals_list)

    @api.constrains("estimated_cost", "actual_cost", "expense_account_id")
    def _check_maintenance_rules(self):
        for rec in self:
            if rec.estimated_cost < 0 or rec.actual_cost < 0:
                raise ValidationError(_("Estimasi atau realisasi biaya pemeliharaan tidak boleh negatif."))
            if rec.expense_account_id and rec.expense_account_id.waqf_net_asset_type == "permanent":
                raise ValidationError(
                    _(
                        "[PELANGGARAN SYARIAH PSAK 412]\n\n"
                        "Biaya pemeliharaan properti wakaf DILARANG mendebit atau menggerus "
                        "Pokok Wakaf Permanen (Aset Neto Terikat Permanen). "
                        "Gunakan akun Beban Pengelolaan & Pemeliharaan (Aset Neto Tidak Terikat)."
                    )
                )

    def action_approve(self):
        for rec in self:
            if rec.state != "draft":
                raise UserError(_("Hanya pengajuan Draf yang dapat disetujui."))
            rec.write({"state": "approved"})

    def action_start(self):
        for rec in self:
            if rec.state != "approved":
                raise UserError(_("Pekerjaan pemeliharaan harus disetujui terlebih dahulu."))
            rec.write({"state": "in_progress"})

    def action_complete(self):
        """Selesaikan pemeliharaan, posting biaya ke PSAK 412 (520100), dan mutakhirkan inspeksi/kondisi aset."""
        for rec in self:
            if rec.state not in ("approved", "in_progress"):
                raise UserError(_("Pemeliharaan hanya dapat diselesaikan setelah disetujui/dikerjakan."))

            move = False
            if rec.actual_cost > 0:
                if not rec.journal_id:
                    raise UserError(_("Silakan pilih Jurnal Kas/Bank pembayaran untuk realisasi biaya."))
                cash_account = rec.journal_id.default_account_id
                if not cash_account:
                    raise UserError(_("Jurnal '%s' belum memiliki Akun Default.") % rec.journal_id.name)
                exp_account = rec.expense_account_id or find_psak112_account(
                    rec.env, "expense_management", rec.company_id
                )
                if not exp_account:
                    raise UserError(_("Akun Beban Pemeliharaan PSAK 412 (expense_management) tidak ditemukan."))
                if exp_account.waqf_net_asset_type == "permanent":
                    raise ValidationError(_("Akun pemeliharaan tidak boleh berjenis Pokok Permanen."))

                move_date = rec.date_completed or fields.Date.context_today(rec)
                move = rec.env["account.move"].create({
                    "journal_id": rec.journal_id.id,
                    "date": move_date,
                    "ref": _("Pemeliharaan Aset %s - %s") % (rec.name, rec.asset_id.name),
                    "move_type": "entry",
                    "company_id": rec.company_id.id,
                    "line_ids": [
                        (
                            0,
                            0,
                            {
                                "name": _("Beban Pemeliharaan: %s") % rec.asset_id.name,
                                "account_id": exp_account.id,
                                "partner_id": rec.vendor_id.id,
                                "debit": rec.actual_cost,
                                "credit": 0.0,
                                "company_id": rec.company_id.id,
                            },
                        ),
                        (
                            0,
                            0,
                            {
                                "name": _("Pengeluaran Kas Pemeliharaan - %s") % rec.name,
                                "account_id": cash_account.id,
                                "partner_id": rec.vendor_id.id,
                                "debit": 0.0,
                                "credit": rec.actual_cost,
                                "company_id": rec.company_id.id,
                            },
                        ),
                    ],
                })
                move.action_post()

            done_date = rec.date_completed or fields.Date.context_today(rec)
            vals = {"state": "done", "date_completed": done_date}
            if move:
                vals["move_id"] = move.id
            rec.write(vals)

            if rec.inspection_id:
                rec.inspection_id.write({
                    "action_status": "completed",
                    "realized_cost": rec.actual_cost or rec.estimated_cost,
                })
            if rec.asset_id.asset_condition in ("fair", "damaged"):
                rec.asset_id.write({"asset_condition": "good"})
            rec.message_post(body=_("Pekerjaan pemeliharaan aset wakaf telah selesai."))

    def action_cancel(self):
        for rec in self:
            if rec.state == "done" and rec.move_id:
                raise UserError(_("Pemeliharaan selesai yang sudah dijurnal tidak dapat dibatalkan langsung."))
            rec.write({"state": "cancel"})

    def action_draft(self):
        for rec in self:
            if rec.state == "cancel":
                rec.write({"state": "draft"})

    def action_view_move(self):
        self.ensure_one()
        return {
            "name": _("Jurnal Pemeliharaan"),
            "type": "ir.actions.act_window",
            "res_model": "account.move",
            "res_id": self.move_id.id,
            "view_mode": "form",
            "target": "current",
        }
