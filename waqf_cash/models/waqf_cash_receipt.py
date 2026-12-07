# Copyright 2026 Amal Produktif, Forum Wakaf Produktif (FWP) & Asosiasi Nazhir Indonesia (ANI)
# License LGPL-3.0 or later (http://www.gnu.org/licenses/lgpl.html).

from odoo import api, fields, models, _
from odoo.exceptions import UserError, ValidationError

from .psak_utils import find_psak112_account


class WaqfCashReceipt(models.Model):
    _name = "waqf.cash.receipt"
    _description = "Penerimaan Wakaf Uang & Sertifikat Wakaf Uang (SWU)"
    _inherit = ["mail.thread", "mail.activity.mixin"]
    _order = "date desc, id desc"

    name = fields.Char(
        string="Nomor Registrasi SWU",
        required=True,
        copy=False,
        readonly=True,
        index=True,
        default="/",
        tracking=True,
    )
    swu_number = fields.Char(
        string="Nomor Resmi SWU (LKS-PWU)",
        copy=False,
        tracking=True,
        help="Nomor Sertifikat Wakaf Uang (SWU) resmi yang diterbitkan oleh LKS-PWU.",
    )
    date = fields.Date(
        string="Tanggal Penerimaan",
        required=True,
        default=fields.Date.context_today,
        tracking=True,
    )
    partner_id = fields.Many2one(
        comodel_name="res.partner",
        string="Wakif (Pemberi Wakaf)",
        required=True,
        tracking=True,
    )
    pledge_id = fields.Many2one(
        comodel_name="waqf.pledge",
        string="Rujukan AIW / APAIW",
        domain="[('waqf_category', '=', 'movable_cash'), ('state', '!=', 'cancel')]",
        tracking=True,
    )
    waqf_nature = fields.Selection(
        selection=[
            ("perpetual", "Abadi / Muabbad (Permanen)"),
            ("temporary", "Berjangka / Muaqqat (Temporer)"),
        ],
        string="Sifat Jangka Waktu",
        required=True,
        default="perpetual",
        tracking=True,
    )
    period_years = fields.Integer(
        string="Jangka Waktu (Tahun)",
        help="Lama penempatan wakaf uang berjangka (temporer).",
    )
    maturity_date = fields.Date(
        string="Tanggal Jatuh Tempo Pengembalian",
        tracking=True,
    )
    lks_pwu_name = fields.Char(
        string="LKS-PWU / Bank Syariah Penerima",
        tracking=True,
        help="Nama Lembaga Keuangan Syariah Penerima Wakaf Uang (LKS-PWU) tempat dana diterima.",
    )
    journal_id = fields.Many2one(
        comodel_name="account.journal",
        string="Jurnal Kas/Bank LKS-PWU",
        domain="[('type', 'in', ('bank', 'cash'))]",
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
    amount_gross = fields.Monetary(
        string="Nominal Ikrar Wakaf (Bruto 100%)",
        currency_field="currency_id",
        required=True,
        tracking=True,
        help="Nominal penuh sesuai akad/ikrar wakif yang wajib terjaga keutuhannya 100%.",
    )
    mdr_fee_amount = fields.Monetary(
        string="Potongan Biaya MDR / Payment Gateway",
        currency_field="currency_id",
        default=0.0,
        tracking=True,
        help="Biaya administrasi payment gateway/QRIS yang ditalangi oleh akun operasional Nazhir agar pokok wakaf tetap utuh 100%.",
    )
    mdr_subsidy_account_id = fields.Many2one(
        comodel_name="account.account",
        string="Akun Talangan Subsidi MDR",
        domain="[('is_waqf_account', '=', True), ('waqf_net_asset_type', '=', 'unrestricted'), ('account_type', '=', 'expense')]",
        help="Akun beban operasional/infak tidak terikat untuk menalangi potongan MDR.",
    )
    amount_net_received = fields.Monetary(
        string="Nominal Bersih Masuk Bank",
        compute="_compute_amount_net",
        store=True,
        currency_field="currency_id",
    )
    principal_utuh_verified = fields.Boolean(
        string="Pokok Utuh 100% Terjamin",
        compute="_compute_principal_utuh",
        store=True,
    )
    state = fields.Selection(
        selection=[
            ("draft", "Draf"),
            ("verified", "Terverifikasi LKS-PWU"),
            ("confirmed", "Terkonfirmasi & Dijurnal"),
            ("matured_returned", "Pokok Temporer Dikembalikan"),
            ("cancel", "Dibatalkan"),
        ],
        string="Status",
        default="draft",
        required=True,
        tracking=True,
    )
    move_id = fields.Many2one(
        comodel_name="account.move",
        string="Jurnal Penerimaan PSAK 412",
        readonly=True,
        copy=False,
    )
    return_move_id = fields.Many2one(
        comodel_name="account.move",
        string="Jurnal Pengembalian Pokok",
        readonly=True,
        copy=False,
    )
    notes = fields.Text(string="Catatan Akademis / Akad LKS-PWU")

    @api.model_create_multi
    def create(self, vals_list):
        for vals in vals_list:
            if vals.get("name", "/") == "/":
                vals["name"] = self.env["ir.sequence"].next_by_code("waqf.cash.receipt") or "/"
        return super().create(vals_list)

    @api.depends("amount_gross", "mdr_fee_amount")
    def _compute_amount_net(self):
        for rec in self:
            rec.amount_net_received = rec.amount_gross - rec.mdr_fee_amount

    @api.depends("mdr_fee_amount", "mdr_subsidy_account_id")
    def _compute_principal_utuh(self):
        for rec in self:
            rec.principal_utuh_verified = bool(
                rec.mdr_fee_amount == 0 or rec.mdr_subsidy_account_id
            )

    @api.onchange("pledge_id")
    def _onchange_pledge_id(self):
        if self.pledge_id:
            if not self.partner_id:
                self.partner_id = self.pledge_id.partner_id
            self.waqf_nature = self.pledge_id.waqf_nature
            self.period_years = self.pledge_id.period_years
            self.maturity_date = self.pledge_id.return_date
            if not self.amount_gross and self.pledge_id.amount_nominal:
                self.amount_gross = self.pledge_id.amount_nominal

    @api.constrains("amount_gross", "mdr_fee_amount")
    def _check_amounts(self):
        for rec in self:
            if rec.amount_gross <= 0:
                raise ValidationError(_("Nominal ikrar wakaf uang harus lebih besar dari Rp 0."))
            if rec.mdr_fee_amount < 0:
                raise ValidationError(_("Potongan biaya MDR tidak boleh bernilai negatif."))
            if rec.mdr_fee_amount >= rec.amount_gross:
                raise ValidationError(
                    _("Potongan biaya MDR tidak boleh sama dengan atau melebihi nominal bruto wakaf.")
                )

    @api.constrains("waqf_nature", "period_years", "maturity_date", "date")
    def _check_temporary_terms(self):
        for rec in self:
            if rec.waqf_nature == "temporary":
                if rec.period_years < 1:
                    raise ValidationError(
                        _("Wakaf uang berjangka (temporer) wajib memiliki jangka waktu minimal 1 tahun.")
                    )
                if rec.maturity_date and rec.date and rec.maturity_date <= rec.date:
                    raise ValidationError(
                        _("Tanggal jatuh tempo pengembalian harus lebih besar dari tanggal penerimaan.")
                    )

    def action_verify(self):
        for rec in self:
            if rec.state != "draft":
                raise UserError(_("Hanya penerimaan berstatus Draf yang dapat diverifikasi."))
            rec.write({"state": "verified"})
            rec.message_post(body=_("Mutasi penerimaan wakaf uang telah diverifikasi dengan LKS-PWU."))

    def action_confirm(self):
        """Konfirmasi penerimaan SWU & terbitkan jurnal PSAK 412 dengan prinsip Pokok Utuh 100%."""
        for rec in self:
            if rec.state not in ("draft", "verified"):
                raise UserError(_("Penerimaan hanya dapat dikonfirmasi dari status Draf atau Terverifikasi."))
            if rec.move_id:
                raise UserError(_("Penerimaan ini sudah memiliki entri jurnal (%s).") % rec.move_id.name)
            if rec.mdr_fee_amount > 0 and not rec.mdr_subsidy_account_id:
                raise ValidationError(
                    _(
                        "[PROTOKOL KEUTUHAN POKOK WAKAF 100% ANI]\n\n"
                        "Terdapat potongan biaya MDR/Payment Gateway sebesar %s, namun Akun Talangan Subsidi MDR belum diisi.\n"
                        "Sesuai ketentuan syariah & PSAK 412, pokok wakaf uang wajib diakui utuh 100%% dan "
                        "biaya MDR harus ditalangi dari akun infak/operasional tidak terikat."
                    ) % rec.currency_id.format(rec.mdr_fee_amount)
                )

            cash_account = rec.journal_id.default_account_id
            if not cash_account:
                raise UserError(
                    _("Jurnal '%s' belum memiliki Akun Default.") % rec.journal_id.name
                )

            credit_category = (
                "receipt_waqf_cash_permanent"
                if rec.waqf_nature == "perpetual"
                else "receipt_waqf_cash_temporary"
            )
            credit_account = find_psak112_account(rec.env, credit_category, rec.company_id)
            if not credit_account:
                raise UserError(
                    _("Akun penerimaan wakaf uang PSAK 412 (%s) tidak ditemukan.") % credit_category
                )

            ref_label = _("SWU %s - %s") % (rec.swu_number or rec.name, rec.partner_id.name)
            lines = [
                (
                    0,
                    0,
                    {
                        "name": _("Kas Masuk LKS-PWU - %s") % rec.name,
                        "account_id": cash_account.id,
                        "partner_id": rec.partner_id.id,
                        "debit": rec.amount_net_received,
                        "credit": 0.0,
                        "company_id": rec.company_id.id,
                    },
                )
            ]
            if rec.mdr_fee_amount > 0:
                lines.append(
                    (
                        0,
                        0,
                        {
                            "name": _("Subsidi Talangan MDR - %s") % rec.name,
                            "account_id": rec.mdr_subsidy_account_id.id,
                            "partner_id": rec.partner_id.id,
                            "debit": rec.mdr_fee_amount,
                            "credit": 0.0,
                            "company_id": rec.company_id.id,
                        },
                    )
                )
            lines.append(
                (
                    0,
                    0,
                    {
                        "name": _("Pengakuan Pokok Wakaf Uang 100%% Utuh - %s") % rec.name,
                        "account_id": credit_account.id,
                        "partner_id": rec.partner_id.id,
                        "debit": 0.0,
                        "credit": rec.amount_gross,
                        "company_id": rec.company_id.id,
                    },
                )
            )

            move_vals = {
                "journal_id": rec.journal_id.id,
                "date": rec.date,
                "ref": ref_label,
                "move_type": "entry",
                "company_id": rec.company_id.id,
                "line_ids": lines,
            }
            if rec.pledge_id:
                move_vals["waqf_pledge_id"] = rec.pledge_id.id

            move = rec.env["account.move"].create(move_vals)
            move.action_post()
            rec.write({"move_id": move.id, "state": "confirmed"})
            rec.message_post(
                body=_("Penerimaan SWU dikonfirmasi 100%% utuh. Entri jurnal: %s.") % move.name
            )

    def action_return_principal(self):
        """Kembalikan pokok wakaf uang berjangka (temporer) saat jatuh tempo."""
        for rec in self:
            if rec.waqf_nature == "perpetual":
                raise ValidationError(
                    _(
                        "[PELANGGARAN UU NO. 41/2004 & PSAK 412]\n\n"
                        "Wakaf uang Abadi (Muabbad/Permanen) haram dikembalikan pokoknya kepada siapapun!"
                    )
                )
            if rec.state != "confirmed":
                raise UserError(_("Pengembalian pokok hanya dapat dilakukan dari status Terkonfirmasi."))
            cash_account = rec.journal_id.default_account_id
            if not cash_account:
                raise UserError(_("Jurnal '%s' belum memiliki Akun Default.") % rec.journal_id.name)

            debit_account = (
                find_psak112_account(rec.env, "liability_temporary_due", rec.company_id)
                or find_psak112_account(rec.env, "net_asset_temporary", rec.company_id)
            )
            if not debit_account:
                raise UserError(_("Akun Liabilitas / Aset Neto Wakaf Temporer PSAK 412 tidak ditemukan."))

            move_vals = {
                "journal_id": rec.journal_id.id,
                "date": rec.maturity_date or fields.Date.context_today(rec),
                "ref": _("Pengembalian Pokok Wakaf Temporer - %s") % rec.name,
                "move_type": "entry",
                "company_id": rec.company_id.id,
                "line_ids": [
                    (
                        0,
                        0,
                        {
                            "name": _("Pelunasan Pokok Wakaf Temporer - %s") % rec.name,
                            "account_id": debit_account.id,
                            "partner_id": rec.partner_id.id,
                            "debit": rec.amount_gross,
                            "credit": 0.0,
                            "company_id": rec.company_id.id,
                        },
                    ),
                    (
                        0,
                        0,
                        {
                            "name": _("Pengeluaran Kas Pengembalian Pokok - %s") % rec.name,
                            "account_id": cash_account.id,
                            "partner_id": rec.partner_id.id,
                            "debit": 0.0,
                            "credit": rec.amount_gross,
                            "company_id": rec.company_id.id,
                        },
                    ),
                ],
            }
            if rec.pledge_id:
                move_vals["waqf_pledge_id"] = rec.pledge_id.id
            move = rec.env["account.move"].create(move_vals)
            move.action_post()
            rec.write({"return_move_id": move.id, "state": "matured_returned"})
            rec.message_post(
                body=_("Pokok wakaf berjangka telah dikembalikan kepada Wakif/Ahli Waris. Jurnal: %s.") % move.name
            )

    def action_cancel(self):
        for rec in self:
            if rec.state in ("confirmed", "matured_returned") and (rec.move_id or rec.return_move_id):
                raise UserError(
                    _("Penerimaan SWU yang sudah dijurnal tidak dapat langsung dibatalkan. Balik jurnal terlebih dahulu.")
                )
            rec.write({"state": "cancel"})

    def action_draft(self):
        for rec in self:
            if rec.state == "cancel":
                rec.write({"state": "draft"})

    def action_view_move(self):
        self.ensure_one()
        move_ids = [m.id for m in (self.move_id, self.return_move_id) if m]
        action = {
            "name": _("Jurnal SWU: %s") % self.name,
            "type": "ir.actions.act_window",
            "res_model": "account.move",
            "target": "current",
        }
        if len(move_ids) == 1:
            action.update({"view_mode": "form", "res_id": move_ids[0]})
        else:
            action.update({"view_mode": "list,form", "domain": [("id", "in", move_ids)]})
        return action
