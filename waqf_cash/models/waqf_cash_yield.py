# Copyright 2026 Amal Produktif, Forum Wakaf Produktif (FWP) & Asosiasi Nazhir Indonesia (ANI)
# License LGPL-3.0 or later (http://www.gnu.org/licenses/lgpl.html).

from odoo import api, fields, models, _
from odoo.exceptions import UserError, ValidationError

from .psak_utils import find_psak112_account


class WaqfCashYield(models.Model):
    _name = "waqf.cash.yield"
    _description = "Penerimaan Kupon & Bagi Hasil Wakaf Uang"
    _inherit = ["mail.thread", "mail.activity.mixin"]
    _order = "date desc, id desc"

    name = fields.Char(
        string="Nomor Penerimaan Hasil",
        required=True,
        copy=False,
        readonly=True,
        index=True,
        default="/",
        tracking=True,
    )
    placement_id = fields.Many2one(
        comodel_name="waqf.cash.placement",
        string="Portofolio Investasi Syariah",
        required=True,
        domain="[('state', 'in', ('active', 'matured'))]",
        tracking=True,
    )
    date = fields.Date(
        string="Tanggal Penerimaan Bagi Hasil",
        required=True,
        default=fields.Date.context_today,
        tracking=True,
    )
    amount = fields.Monetary(
        string="Nominal Imbal Hasil / Kupon",
        currency_field="currency_id",
        required=True,
        tracking=True,
    )
    journal_id = fields.Many2one(
        comodel_name="account.journal",
        string="Jurnal Kas/Bank Penerima",
        domain="[('type', 'in', ('bank', 'cash'))]",
        required=True,
    )
    revenue_account_id = fields.Many2one(
        comodel_name="account.account",
        string="Akun Hasil Pengelolaan Wakaf (420100)",
        domain="[('psak112_category', '=', 'revenue_yield')]",
    )
    state = fields.Selection(
        selection=[
            ("draft", "Draf"),
            ("posted", "Diposting (PSAK 412)"),
            ("cancel", "Dibatalkan"),
        ],
        string="Status",
        default="draft",
        required=True,
        tracking=True,
    )
    move_id = fields.Many2one(
        comodel_name="account.move",
        string="Entri Jurnal Hasil Kelola",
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
    notes = fields.Text(string="Catatan Bagi Hasil")

    @api.model_create_multi
    def create(self, vals_list):
        for vals in vals_list:
            if vals.get("name", "/") == "/":
                vals["name"] = self.env["ir.sequence"].next_by_code("waqf.cash.yield") or "/"
        return super().create(vals_list)

    @api.onchange("placement_id")
    def _onchange_placement_id(self):
        if self.placement_id and not self.journal_id:
            self.journal_id = self.placement_id.cash_journal_id

    @api.constrains("amount")
    def _check_amount(self):
        for rec in self:
            if rec.amount <= 0:
                raise ValidationError(_("Nominal imbal hasil/kupon harus lebih besar dari Rp 0."))

    def action_post_yield(self):
        """Posting penerimaan kupon/bagi hasil ke akun Hasil Pengelolaan Wakaf (420100)."""
        for rec in self:
            if rec.state != "draft":
                raise UserError(_("Hanya penerimaan berstatus Draf yang dapat diposting."))
            if rec.placement_id.state not in ("active", "matured"):
                raise ValidationError(
                    _("Portofolio '%s' harus berstatus Aktif atau Jatuh Tempo sebelum mencatat bagi hasil.")
                    % rec.placement_id.name
                )
            cash_account = rec.journal_id.default_account_id
            if not cash_account:
                raise UserError(_("Jurnal '%s' belum memiliki Akun Default.") % rec.journal_id.name)
            rev_account = rec.revenue_account_id or find_psak112_account(
                rec.env, "revenue_yield", rec.company_id
            )
            if not rev_account:
                raise UserError(_("Akun Hasil Pengelolaan Wakaf PSAK 412 (revenue_yield) tidak ditemukan."))

            move = rec.env["account.move"].create({
                "journal_id": rec.journal_id.id,
                "date": rec.date,
                "ref": _("Kupon / Bagi Hasil %s - %s") % (rec.name, rec.placement_id.name),
                "move_type": "entry",
                "company_id": rec.company_id.id,
                "line_ids": [
                    (
                        0,
                        0,
                        {
                            "name": _("Kas Masuk Bagi Hasil - %s") % rec.placement_id.name,
                            "account_id": cash_account.id,
                            "debit": rec.amount,
                            "credit": 0.0,
                            "company_id": rec.company_id.id,
                        },
                    ),
                    (
                        0,
                        0,
                        {
                            "name": _("Hasil Pengelolaan Wakaf Uang - %s") % rec.name,
                            "account_id": rev_account.id,
                            "debit": 0.0,
                            "credit": rec.amount,
                            "company_id": rec.company_id.id,
                        },
                    ),
                ],
            })
            move.action_post()
            rec.write({
                "revenue_account_id": rev_account.id,
                "move_id": move.id,
                "state": "posted",
            })
            rec.message_post(body=_("Bagi hasil wakaf uang berhasil dijurnal ke PSAK 412: %s.") % move.name)

    def action_cancel(self):
        for rec in self:
            if rec.state == "posted" and rec.move_id:
                raise UserError(_("Bagi hasil yang sudah diposting ke akuntansi tidak dapat langsung dibatalkan."))
            rec.write({"state": "cancel"})

    def action_draft(self):
        for rec in self:
            if rec.state == "cancel":
                rec.write({"state": "draft"})

    def action_view_move(self):
        self.ensure_one()
        return {
            "name": _("Jurnal Bagi Hasil"),
            "type": "ir.actions.act_window",
            "res_model": "account.move",
            "res_id": self.move_id.id,
            "view_mode": "form",
            "target": "current",
        }
