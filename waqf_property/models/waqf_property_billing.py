# Copyright 2026 Amal Produktif, Forum Wakaf Produktif (FWP) & Asosiasi Nazhir Indonesia (ANI)
# License LGPL-3.0 or later (http://www.gnu.org/licenses/lgpl.html).

from odoo import api, fields, models, _
from odoo.exceptions import UserError, ValidationError

from .psak_utils import find_psak112_account


class WaqfPropertyBilling(models.Model):
    _name = "waqf.property.billing"
    _description = "Penagihan & Realisasi Hasil Sewa Properti Wakaf"
    _inherit = ["mail.thread", "mail.activity.mixin"]
    _order = "date_due desc, id desc"

    name = fields.Char(
        string="Nomor Tagihan",
        required=True,
        copy=False,
        readonly=True,
        index=True,
        default="/",
        tracking=True,
    )
    lease_id = fields.Many2one(
        comodel_name="waqf.property.lease",
        string="Kontrak Sewa / Ijarah",
        required=True,
        tracking=True,
    )
    asset_id = fields.Many2one(
        related="lease_id.asset_id",
        string="Aset Wakaf",
        store=True,
        readonly=True,
    )
    tenant_id = fields.Many2one(
        related="lease_id.tenant_id",
        string="Mitra / Penyewa",
        store=True,
        readonly=True,
    )
    period_label = fields.Char(string="Periode Termin")
    date_due = fields.Date(
        string="Tanggal Jatuh Tempo",
        required=True,
        default=fields.Date.context_today,
        tracking=True,
    )
    date_paid = fields.Date(
        string="Tanggal Pelunasan",
        tracking=True,
    )
    amount = fields.Monetary(
        string="Nominal Tagihan",
        currency_field="currency_id",
        required=True,
        tracking=True,
    )
    state = fields.Selection(
        selection=[
            ("draft", "Draf"),
            ("invoiced", "Tertagih (Menunggu Pembayaran)"),
            ("paid", "Lunas & Dijurnal PSAK 412"),
            ("cancel", "Dibatalkan"),
        ],
        string="Status",
        default="draft",
        required=True,
        tracking=True,
    )
    move_id = fields.Many2one(
        comodel_name="account.move",
        string="Entri Jurnal Hasil Sewa",
        readonly=True,
        copy=False,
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
                vals["name"] = self.env["ir.sequence"].next_by_code("waqf.property.billing") or "/"
        return super().create(vals_list)

    @api.constrains("amount")
    def _check_amount(self):
        for rec in self:
            if rec.amount <= 0:
                raise ValidationError(_("Nominal tagihan sewa harus lebih besar dari Rp 0."))

    def action_invoice(self):
        for rec in self:
            if rec.state != "draft":
                raise UserError(_("Hanya tagihan berstatus Draf yang dapat diterbitkan."))
            rec.write({"state": "invoiced"})

    def action_mark_paid(self):
        """Catat pelunasan sewa properti wakaf dan akui sebagai Hasil Pengelolaan Wakaf (420100)."""
        for rec in self:
            if rec.state not in ("draft", "invoiced"):
                raise UserError(_("Pelunasan hanya dapat dilakukan dari status Draf atau Tertagih."))
            if rec.move_id:
                raise UserError(_("Tagihan ini sudah memiliki jurnal akuntansi (%s).") % rec.move_id.name)
            journal = rec.lease_id.journal_id
            cash_account = journal.default_account_id
            if not cash_account:
                raise UserError(_("Jurnal '%s' belum memiliki Akun Default.") % journal.name)
            rev_account = rec.lease_id.revenue_account_id or find_psak112_account(
                rec.env, "revenue_yield", rec.company_id
            )
            if not rev_account:
                raise UserError(_("Akun Hasil Pengelolaan Wakaf PSAK 412 (revenue_yield) tidak ditemukan."))

            pay_date = rec.date_paid or fields.Date.context_today(rec)
            move = rec.env["account.move"].create({
                "journal_id": journal.id,
                "date": pay_date,
                "ref": _("Pembayaran Sewa Wakaf %s - %s") % (rec.name, rec.asset_id.name),
                "move_type": "entry",
                "company_id": rec.company_id.id,
                "line_ids": [
                    (
                        0,
                        0,
                        {
                            "name": _("Kas Masuk Sewa Properti - %s") % rec.name,
                            "account_id": cash_account.id,
                            "partner_id": rec.tenant_id.id,
                            "debit": rec.amount,
                            "credit": 0.0,
                            "company_id": rec.company_id.id,
                        },
                    ),
                    (
                        0,
                        0,
                        {
                            "name": _("Pendapatan Hasil Pengelolaan Properti - %s") % rec.lease_id.name,
                            "account_id": rev_account.id,
                            "partner_id": rec.tenant_id.id,
                            "debit": 0.0,
                            "credit": rec.amount,
                            "company_id": rec.company_id.id,
                        },
                    ),
                ],
            })
            move.action_post()
            rec.write({
                "date_paid": pay_date,
                "move_id": move.id,
                "state": "paid",
            })
            rec.message_post(
                body=_("Pembayaran sewa diterima dan dijurnal ke Hasil Pengelolaan Wakaf: %s.") % move.name
            )

    def action_cancel(self):
        for rec in self:
            if rec.state == "paid" and rec.move_id:
                raise UserError(_("Tagihan lunas yang sudah dijurnal tidak dapat dibatalkan langsung."))
            rec.write({"state": "cancel"})

    def action_draft(self):
        for rec in self:
            if rec.state == "cancel":
                rec.write({"state": "draft"})

    def action_view_move(self):
        self.ensure_one()
        return {
            "name": _("Jurnal Tagihan Sewa"),
            "type": "ir.actions.act_window",
            "res_model": "account.move",
            "res_id": self.move_id.id,
            "view_mode": "form",
            "target": "current",
        }
