# Copyright 2026 Amal Produktif, Forum Wakaf Produktif (FWP) & Asosiasi Nazhir Indonesia (ANI)
# License LGPL-3.0 or later (http://www.gnu.org/licenses/lgpl.html).

from odoo import api, fields, models, _
from odoo.exceptions import UserError, ValidationError

from .psak_utils import find_psak112_account


class WaqfCashPlacement(models.Model):
    _name = "waqf.cash.placement"
    _description = "Penempatan Portofolio Syariah Wakaf Uang (CWLS, SBSN, Mudharabah)"
    _inherit = ["mail.thread", "mail.activity.mixin"]
    _order = "placement_date desc, id desc"

    name = fields.Char(
        string="Nomor Referensi Portofolio",
        required=True,
        copy=False,
        readonly=True,
        index=True,
        default="/",
        tracking=True,
    )
    instrument_type = fields.Selection(
        selection=[
            ("cwls", "Cash Waqf Linked Sukuk (CWLS)"),
            ("sbsn", "Surat Berharga Syariah Negara (SBSN)"),
            ("mudharabah_deposit", "Deposito Mudharabah LKS-PWU"),
            ("shariah_mutual_fund", "Reksa Dana Syariah Terproteksi"),
            ("productive_financing", "Pembiayaan Sektor Riil / BUMW Syariah"),
        ],
        string="Instrumen Investasi Syariah",
        required=True,
        default="cwls",
        tracking=True,
    )
    institution_name = fields.Char(
        string="Lembaga Penerbit / LKS-PWU / MI",
        required=True,
        tracking=True,
    )
    certificate_ref = fields.Char(
        string="Nomor Bilyet / Seri Sukuk",
        tracking=True,
    )
    placement_date = fields.Date(
        string="Tanggal Penempatan",
        required=True,
        default=fields.Date.context_today,
        tracking=True,
    )
    maturity_date = fields.Date(
        string="Tanggal Jatuh Tempo",
        tracking=True,
    )
    principal_amount = fields.Monetary(
        string="Nominal Pokok Penempatan",
        currency_field="currency_id",
        required=True,
        tracking=True,
    )
    expected_yield_rate = fields.Float(
        string="Indikasi Imbal Hasil (% p.a.)",
        digits=(5, 2),
    )
    nisbah_nazhir = fields.Float(
        string="Nisbah Bagi Hasil (%)",
        digits=(5, 2),
        default=100.0,
    )
    yield_frequency = fields.Selection(
        selection=[
            ("monthly", "Bulanan"),
            ("quarterly", "Triwulanan"),
            ("semiannual", "Semesteran"),
            ("maturity", "Saat Jatuh Tempo"),
        ],
        string="Frekuensi Kupon / Bagi Hasil",
        default="monthly",
        required=True,
    )
    cash_journal_id = fields.Many2one(
        comodel_name="account.journal",
        string="Jurnal Kas/Bank Sumber Dana",
        domain="[('type', 'in', ('bank', 'cash'))]",
        required=True,
        tracking=True,
    )
    investment_account_id = fields.Many2one(
        comodel_name="account.account",
        string="Akun Investasi Wakaf (PSAK 412)",
        domain="[('psak112_category', '=', 'asset_investment')]",
    )
    yield_ids = fields.One2many(
        comodel_name="waqf.cash.yield",
        inverse_name="placement_id",
        string="Riwayat Kupon & Bagi Hasil",
    )
    yield_count = fields.Integer(
        string="Jumlah Kupon",
        compute="_compute_yield_stats",
        store=True,
    )
    total_yield_received = fields.Monetary(
        string="Total Imbal Hasil Diterima",
        currency_field="currency_id",
        compute="_compute_yield_stats",
        store=True,
    )
    state = fields.Selection(
        selection=[
            ("draft", "Draf"),
            ("active", "Aktif Ditempatkan"),
            ("matured", "Jatuh Tempo & Cair"),
            ("cancel", "Dibatalkan"),
        ],
        string="Status",
        default="draft",
        required=True,
        tracking=True,
    )
    placement_move_id = fields.Many2one(
        comodel_name="account.move",
        string="Jurnal Penempatan",
        readonly=True,
        copy=False,
    )
    redemption_move_id = fields.Many2one(
        comodel_name="account.move",
        string="Jurnal Pencairan Jatuh Tempo",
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
    notes = fields.Text(string="Catatan Kepatuhan & Akad Investasi")

    @api.model_create_multi
    def create(self, vals_list):
        for vals in vals_list:
            if vals.get("name", "/") == "/":
                vals["name"] = self.env["ir.sequence"].next_by_code("waqf.cash.placement") or "/"
        return super().create(vals_list)

    @api.depends("yield_ids", "yield_ids.state", "yield_ids.amount")
    def _compute_yield_stats(self):
        for rec in self:
            posted_yields = rec.yield_ids.filtered(lambda y: y.state == "posted")
            rec.yield_count = len(posted_yields)
            rec.total_yield_received = sum(posted_yields.mapped("amount"))

    @api.constrains("principal_amount", "placement_date", "maturity_date", "expected_yield_rate", "nisbah_nazhir")
    def _check_placement_constraints(self):
        for rec in self:
            if rec.principal_amount <= 0:
                raise ValidationError(_("Nominal pokok penempatan investasi harus lebih besar dari Rp 0."))
            if rec.maturity_date and rec.placement_date and rec.maturity_date <= rec.placement_date:
                raise ValidationError(_("Tanggal jatuh tempo harus lebih besar dari tanggal penempatan."))
            if not (0.0 <= rec.expected_yield_rate <= 100.0):
                raise ValidationError(_("Indikasi imbal hasil harus berada di antara 0% dan 100%."))
            if not (0.0 <= rec.nisbah_nazhir <= 100.0):
                raise ValidationError(_("Nisbah bagi hasil harus berada di antara 0% dan 100%."))

    def _resolve_accounts(self):
        self.ensure_one()
        cash_account = self.cash_journal_id.default_account_id
        if not cash_account:
            raise UserError(_("Jurnal '%s' belum memiliki Akun Default.") % self.cash_journal_id.name)
        inv_account = self.investment_account_id or find_psak112_account(
            self.env, "asset_investment", self.company_id
        )
        if not inv_account:
            raise UserError(_("Akun Investasi Portofolio Wakaf PSAK 412 (asset_investment) tidak ditemukan."))
        return cash_account, inv_account

    def action_activate(self):
        """Aktifkan penempatan portofolio syariah dan posting jurnal perpindahan kas ke investasi."""
        for rec in self:
            if rec.state != "draft":
                raise UserError(_("Penempatan hanya dapat diaktifkan dari status Draf."))
            cash_account, inv_account = rec._resolve_accounts()
            move = rec.env["account.move"].create({
                "journal_id": rec.cash_journal_id.id,
                "date": rec.placement_date,
                "ref": _("Penempatan Portofolio Syariah: %s (%s)") % (rec.name, rec.institution_name),
                "move_type": "entry",
                "company_id": rec.company_id.id,
                "line_ids": [
                    (
                        0,
                        0,
                        {
                            "name": _("Penempatan Investasi %s - %s") % (rec.instrument_type.upper(), rec.name),
                            "account_id": inv_account.id,
                            "debit": rec.principal_amount,
                            "credit": 0.0,
                            "company_id": rec.company_id.id,
                        },
                    ),
                    (
                        0,
                        0,
                        {
                            "name": _("Pengeluaran Kas Penempatan - %s") % rec.name,
                            "account_id": cash_account.id,
                            "debit": 0.0,
                            "credit": rec.principal_amount,
                            "company_id": rec.company_id.id,
                        },
                    ),
                ],
            })
            move.action_post()
            rec.write({
                "investment_account_id": inv_account.id,
                "placement_move_id": move.id,
                "state": "active",
            })
            rec.message_post(body=_("Penempatan portofolio syariah aktif. Entri jurnal: %s.") % move.name)

    def action_mature(self):
        """Catat pencairan pokok investasi syariah saat jatuh tempo kembali ke rekening LKS-PWU."""
        for rec in self:
            if rec.state != "active":
                raise UserError(_("Pencairan jatuh tempo hanya dapat dilakukan dari status Aktif."))
            cash_account, inv_account = rec._resolve_accounts()
            move = rec.env["account.move"].create({
                "journal_id": rec.cash_journal_id.id,
                "date": rec.maturity_date or fields.Date.context_today(rec),
                "ref": _("Pencairan Jatuh Tempo Portofolio: %s") % rec.name,
                "move_type": "entry",
                "company_id": rec.company_id.id,
                "line_ids": [
                    (
                        0,
                        0,
                        {
                            "name": _("Penerimaan Kas Pencairan Pokok - %s") % rec.name,
                            "account_id": cash_account.id,
                            "debit": rec.principal_amount,
                            "credit": 0.0,
                            "company_id": rec.company_id.id,
                        },
                    ),
                    (
                        0,
                        0,
                        {
                            "name": _("Pencairan Portofolio Investasi - %s") % rec.name,
                            "account_id": inv_account.id,
                            "debit": 0.0,
                            "credit": rec.principal_amount,
                            "company_id": rec.company_id.id,
                        },
                    ),
                ],
            })
            move.action_post()
            rec.write({"redemption_move_id": move.id, "state": "matured"})
            rec.message_post(body=_("Portofolio syariah jatuh tempo dan cair ke kas wakaf. Jurnal: %s.") % move.name)

    def action_cancel(self):
        for rec in self:
            if rec.state in ("active", "matured") and rec.placement_move_id:
                raise UserError(_("Penempatan yang sudah dijurnal tidak dapat dibatalkan langsung."))
            rec.write({"state": "cancel"})

    def action_draft(self):
        for rec in self:
            if rec.state == "cancel":
                rec.write({"state": "draft"})

    def action_view_yields(self):
        self.ensure_one()
        return {
            "name": _("Bagi Hasil: %s") % self.name,
            "type": "ir.actions.act_window",
            "res_model": "waqf.cash.yield",
            "view_mode": "list,form",
            "domain": [("placement_id", "=", self.id)],
            "context": {"default_placement_id": self.id, "default_journal_id": self.cash_journal_id.id},
        }
