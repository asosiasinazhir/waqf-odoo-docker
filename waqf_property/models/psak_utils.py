# Copyright 2026 Amal Produktif, Forum Wakaf Produktif (FWP) & Asosiasi Nazhir Indonesia (ANI)
# License LGPL-3.0 or later (http://www.gnu.org/licenses/lgpl.html).


def find_psak112_account(env, category_code, company):
    """Cari akun PSAK 412/112 dengan dukungan field company_ids (Odoo 18+) maupun company_id."""
    account_model = env["account.account"]
    domain = [("psak112_category", "=", category_code)]
    if "company_ids" in account_model._fields:
        scoped_domain = domain + [("company_ids", "in", [company.id])]
    else:
        scoped_domain = domain + [("company_id", "=", company.id)]
    account = account_model.search(scoped_domain, limit=1)
    if not account:
        account = account_model.search(domain, limit=1)
    return account
