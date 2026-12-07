# Copyright 2026 Amal Produktif, Forum Wakaf Produktif (FWP) & Asosiasi Nazhir Indonesia (ANI)
# License LGPL-3.0 or later (http://www.gnu.org/licenses/lgpl.html).

from odoo import api, fields, models, _
from odoo.exceptions import UserError


class WaqfPledge(models.Model):
    _inherit = "waqf.pledge"

    move_ids = fields.One2many(
        comodel_name="account.move",
        inverse_name="waqf_pledge_id",
        string="Entri Jurnal PSAK 412",
    )
    move_count = fields.Integer(
        string="Jumlah Jurnal",
        compute="_compute_move_count",
    )
    receipt_journal_id = fields.Many2one(
        comodel_name="account.journal",
        string="Jurnal Penerimaan Wakaf",
        domain="[('type', 'in', ('bank', 'cash', 'general'))]",
        help="Jurnal Kas/Bank LKS-PWU (untuk Wakaf Uang) atau Jurnal Umum (untuk aset non-uang).",
    )
    receipt_move_id = fields.Many2one(
        comodel_name="account.move",
        string="Jurnal Pengakuan Pokok",
        readonly=True,
        copy=False,
    )

    @api.depends("move_ids")
    def _compute_move_count(self):
        for rec in self:
            rec.move_count = len(rec.move_ids)

    def _find_psak112_account(self, category_code):
        """Cari akun PSAK 412 sesuai kategori dengan dukungan company_ids (Odoo 18+) dan company_id."""
        self.ensure_one()
        account_model = self.env["account.account"]
        domain = [("psak112_category", "=", category_code)]
        if "company_ids" in account_model._fields:
            scoped_domain = domain + [("company_ids", "in", [self.company_id.id])]
        else:
            scoped_domain = domain + [("company_id", "=", self.company_id.id)]
        account = account_model.search(scoped_domain, limit=1)
        if not account:
            account = account_model.search(domain, limit=1)
        return account

    def _resolve_receipt_journal(self):
        self.ensure_one()
        if self.receipt_journal_id:
            return self.receipt_journal_id
        journal_types = ("bank", "cash") if self.waqf_category == "movable_cash" else ("general",)
        journal = self.env["account.journal"].search(
            [
                ("type", "in", journal_types),
                ("company_id", "=", self.company_id.id),
            ],
            limit=1,
        )
        if not journal:
            journal = self.env["account.journal"].search(
                [("company_id", "=", self.company_id.id)], limit=1
            )
        return journal

    def _resolve_receipt_accounts(self, journal):
        self.ensure_one()
        if self.waqf_category == "movable_cash":
            debit_account = journal.default_account_id or self._find_psak112_account("asset_cash_waqf")
            credit_cat = (
                "receipt_waqf_cash_permanent"
                if self.waqf_nature == "perpetual"
                else "receipt_waqf_cash_temporary"
            )
        elif self.waqf_category == "immovable":
            debit_cat = (
                "asset_building"
                if self.waqf_type_id.code == "WQF-BLD"
                else "asset_land"
            )
            debit_account = self._find_psak112_account(debit_cat)
            credit_cat = "receipt_waqf_noncash"
        else:
            debit_account = (
                self._find_psak112_account("asset_investment")
                or self._find_psak112_account("asset_building")
            )
            credit_cat = "receipt_waqf_noncash"
        credit_account = self._find_psak112_account(credit_cat)
        return debit_account, credit_account

    def action_create_psak112_receipt_move(self):
        """Terbitkan entri jurnal pengakuan penerimaan pokok wakaf standar PSAK 412."""
        self.ensure_one()
        if self.state != "issued":
            raise UserError(_("Jurnal PSAK 412 hanya dapat dibuat setelah AIW/APAIW berstatus Terbit."))
        if self.receipt_move_id:
            raise UserError(_("AIW ini sudah memiliki Jurnal Pengakuan Pokok (%s).") % self.receipt_move_id.name)
        if self.total_asset_value <= 0:
            raise UserError(_("Nilai aset atau nominal wakaf harus lebih dari Rp 0 untuk membentuk jurnal."))

        journal = self._resolve_receipt_journal()
        if not journal:
            raise UserError(_("Tidak ditemukan Jurnal Akuntansi pada perusahaan %s.") % self.company_id.name)

        debit_account, credit_account = self._resolve_receipt_accounts(journal)
        if not debit_account or not credit_account:
            raise UserError(
                _(
                    "Akun PSAK 412 untuk debit/kredit penerimaan wakaf tidak lengkap. "
                    "Pastikan Bagan Akun PSAK 112/412 dan Akun Default Jurnal sudah terkonfigurasi."
                )
            )

        label = _("Pengakuan Pokok Wakaf (%s) - %s") % (
            self.document_number or self.name,
            self.partner_id.name,
        )
        move_vals = {
            "journal_id": journal.id,
            "date": self.issued_date or self.date_pledge,
            "ref": label,
            "move_type": "entry",
            "company_id": self.company_id.id,
            "waqf_pledge_id": self.id,
            "line_ids": [
                (
                    0,
                    0,
                    {
                        "name": label,
                        "account_id": debit_account.id,
                        "partner_id": self.partner_id.id,
                        "debit": self.total_asset_value,
                        "credit": 0.0,
                        "company_id": self.company_id.id,
                    },
                ),
                (
                    0,
                    0,
                    {
                        "name": label,
                        "account_id": credit_account.id,
                        "partner_id": self.partner_id.id,
                        "debit": 0.0,
                        "credit": self.total_asset_value,
                        "company_id": self.company_id.id,
                    },
                ),
            ],
        }
        move = self.env["account.move"].create(move_vals)
        move.action_post()
        self.write({"receipt_move_id": move.id})
        self.message_post(
            body=_("Entri jurnal pengakuan pokok wakaf PSAK 412 berhasil diterbitkan: %s.") % move.name
        )
        return {
            "name": _("Jurnal Pengakuan Pokok PSAK 412"),
            "type": "ir.actions.act_window",
            "res_model": "account.move",
            "res_id": move.id,
            "view_mode": "form",
            "target": "current",
        }

    def action_view_moves(self):
        self.ensure_one()
        return {
            "name": _("Jurnal PSAK 412: %s") % self.name,
            "type": "ir.actions.act_window",
            "res_model": "account.move",
            "view_mode": "list,form",
            "domain": [("waqf_pledge_id", "=", self.id)],
            "context": {"default_waqf_pledge_id": self.id},
        }
