# Copyright 2026 Amal Produktif, Forum Wakaf Produktif (FWP) & Asosiasi Nazhir Indonesia (ANI)
# License LGPL-3.0 or later (http://www.gnu.org/licenses/lgpl.html).

from odoo import api, fields, models, _
from odoo.exceptions import UserError, ValidationError


class WaqfPropertyLease(models.Model):
    _name = "waqf.property.lease"
    _description = "Kontrak Sewa & Kerja Sama Produktif Aset Wakaf (Ijarah / BOT)"
    _inherit = ["mail.thread", "mail.activity.mixin"]
    _order = "date_start desc, id desc"

    name = fields.Char(
        string="Nomor Kontrak",
        required=True,
        copy=False,
        readonly=True,
        index=True,
        default="/",
        tracking=True,
    )
    asset_id = fields.Many2one(
        comodel_name="waqf.asset",
        string="Aset Wakaf Produktif",
        required=True,
        tracking=True,
    )
    tenant_id = fields.Many2one(
        comodel_name="res.partner",
        string="Mitra / Penyewa (Musta'jir)",
        required=True,
        tracking=True,
    )
    contract_type = fields.Selection(
        selection=[
            ("ijarah", "Akad Ijarah (Sewa Menyewa)"),
            ("mudharabah_op", "Kerja Sama Bagi Hasil (Mudharabah)"),
            ("musyarakah", "Kemitraan Usaha (Musyarakah)"),
            ("bot", "Bangun Guna Serah Syariah (BOT)"),
        ],
        string="Jenis Akad Kerja Sama",
        default="ijarah",
        required=True,
        tracking=True,
    )
    contract_number = fields.Char(
        string="Nomor Perjanjian Notariil / Resmi",
        tracking=True,
    )
    date_start = fields.Date(
        string="Tanggal Mulai Kontrak",
        required=True,
        default=fields.Date.context_today,
        tracking=True,
    )
    date_end = fields.Date(
        string="Tanggal Berakhir Kontrak",
        required=True,
        tracking=True,
    )
    payment_schedule = fields.Selection(
        selection=[
            ("monthly", "Bulanan"),
            ("quarterly", "Triwulanan"),
            ("semiannual", "Semesteran"),
            ("annual", "Tahunan"),
            ("lump_sum", "Sekaligus (Lump Sum)"),
        ],
        string="Jadwal Pembayaran",
        default="monthly",
        required=True,
    )
    rent_amount = fields.Monetary(
        string="Nilai Sewa / Imbal Hasil per Termin",
        currency_field="currency_id",
        required=True,
        tracking=True,
    )
    security_deposit = fields.Monetary(
        string="Uang Jaminan (Security Deposit)",
        currency_field="currency_id",
        default=0.0,
    )
    journal_id = fields.Many2one(
        comodel_name="account.journal",
        string="Jurnal Kas/Bank Penerimaan",
        domain="[('type', 'in', ('bank', 'cash'))]",
        required=True,
    )
    revenue_account_id = fields.Many2one(
        comodel_name="account.account",
        string="Akun Hasil Pengelolaan Wakaf (420100)",
        domain="[('psak112_category', '=', 'revenue_yield')]",
    )
    billing_ids = fields.One2many(
        comodel_name="waqf.property.billing",
        inverse_name="lease_id",
        string="Daftar Tagihan Sewa",
    )
    billing_count = fields.Integer(
        string="Jumlah Tagihan",
        compute="_compute_billing_stats",
        store=True,
    )
    total_billed = fields.Monetary(
        string="Total Ditagihkan",
        currency_field="currency_id",
        compute="_compute_billing_stats",
        store=True,
    )
    total_collected = fields.Monetary(
        string="Total Tertagih (Lunas)",
        currency_field="currency_id",
        compute="_compute_billing_stats",
        store=True,
    )
    state = fields.Selection(
        selection=[
            ("draft", "Draf"),
            ("active", "Aktif Berjalan"),
            ("expired", "Berakhir"),
            ("terminated", "Dihentikan"),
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
    notes = fields.Text(string="Klausul Syariah & Catatan Kontrak")

    @api.model_create_multi
    def create(self, vals_list):
        for vals in vals_list:
            if vals.get("name", "/") == "/":
                vals["name"] = self.env["ir.sequence"].next_by_code("waqf.property.lease") or "/"
        return super().create(vals_list)

    @api.depends("billing_ids", "billing_ids.state", "billing_ids.amount")
    def _compute_billing_stats(self):
        for rec in self:
            valid = rec.billing_ids.filtered(lambda b: b.state != "cancel")
            paid = valid.filtered(lambda b: b.state == "paid")
            rec.billing_count = len(valid)
            rec.total_billed = sum(valid.mapped("amount"))
            rec.total_collected = sum(paid.mapped("amount"))

    @api.constrains("date_start", "date_end", "rent_amount", "security_deposit")
    def _check_lease_terms(self):
        for rec in self:
            if rec.date_start and rec.date_end and rec.date_end <= rec.date_start:
                raise ValidationError(
                    _("Tanggal berakhir kontrak harus lebih besar dari tanggal mulai kontrak.")
                )
            if rec.rent_amount <= 0:
                raise ValidationError(_("Nilai sewa / imbal hasil per termin harus lebih besar dari Rp 0."))
            if rec.security_deposit < 0:
                raise ValidationError(_("Uang jaminan tidak boleh bernilai negatif."))

    def action_activate(self):
        for rec in self:
            if rec.state != "draft":
                raise UserError(_("Hanya kontrak berstatus Draf yang dapat diaktifkan."))
            if rec.asset_id.legal_status == "dispute":
                raise ValidationError(
                    _(
                        "Aset wakaf '%s' sedang dalam status sengketa/klaim pihak ketiga "
                        "dan dilarang disewakan secara komersial sebelum status hukum selesai!"
                    ) % rec.asset_id.name
                )
            if rec.asset_id.utilization_type == "idle":
                rec.asset_id.write({"utilization_type": "productive_commercial"})
            rec.write({"state": "active"})
            rec.message_post(body=_("Kontrak kerja sama properti wakaf diaktifkan."))

    def action_generate_billing(self):
        self.ensure_one()
        if self.state != "active":
            raise UserError(_("Tagihan hanya dapat dibuat untuk kontrak berstatus Aktif."))
        billing = self.env["waqf.property.billing"].create({
            "lease_id": self.id,
            "date_due": fields.Date.context_today(self),
            "amount": self.rent_amount,
            "period_label": _("Termin %s") % fields.Date.context_today(self).strftime("%Y-%m"),
            "company_id": self.company_id.id,
        })
        self.message_post(body=_("Tagihan sewa baru (%s) diterbitkan.") % billing.name)
        return {
            "name": _("Tagihan Sewa Properti Wakaf"),
            "type": "ir.actions.act_window",
            "res_model": "waqf.property.billing",
            "res_id": billing.id,
            "view_mode": "form",
            "target": "current",
        }

    def action_expire(self):
        for rec in self:
            if rec.state == "active":
                rec.write({"state": "expired"})

    def action_terminate(self):
        for rec in self:
            if rec.state == "active":
                rec.write({"state": "terminated"})

    def action_cancel(self):
        for rec in self:
            if rec.state != "draft":
                raise UserError(_("Hanya kontrak Draf yang dapat dibatalkan."))
            rec.write({"state": "cancel"})

    def action_draft(self):
        for rec in self:
            if rec.state == "cancel":
                rec.write({"state": "draft"})

    def action_view_billings(self):
        self.ensure_one()
        return {
            "name": _("Tagihan Kontrak: %s") % self.name,
            "type": "ir.actions.act_window",
            "res_model": "waqf.property.billing",
            "view_mode": "list,form",
            "domain": [("lease_id", "=", self.id)],
            "context": {"default_lease_id": self.id, "default_amount": self.rent_amount},
        }
