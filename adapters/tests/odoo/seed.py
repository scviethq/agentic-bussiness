"""Chạy trong `odoo shell`: hai công ty, một tài khoản đọc, vài đơn và công nợ bịa. In ra một dòng JSON."""
import json
from datetime import datetime, timedelta

from odoo import Command

me = env.ref("base.user_admin")
main = env.company
other = env["res.company"].create({"name": "Cong ty hai"})
env["account.chart.template"].try_loading("generic_coa", other, install_demo=False)
if not env["stock.warehouse"].search_count([("company_id", "=", other.id)]):
    env["stock.warehouse"].create({"name": "Kho hai", "code": "K2", "company_id": other.id})
me.company_ids = [Command.link(other.id)]
groups = "groups_id" if "groups_id" in env["res.users"]._fields else "group_ids"
wanted = ["base.group_user", "sales_team.group_sale_salesman_all_leads", "stock.group_stock_user", "account.group_account_readonly"]
reader = env["res.users"].create({"name": "Doc", "login": "doc@example.vn", "password": "mat-khau-thu-dai", "company_id": main.id,
                                  "company_ids": [Command.set([main.id, other.id])], groups: [Command.set([env.ref(g).id for g in wanted])]})
seller = env["res.users"].create({"name": "Lan", "login": "lan@example.vn", "company_id": main.id, "company_ids": [Command.set([main.id, other.id])],
                                  groups: [Command.set([env.ref(g).id for g in wanted[:2]])]})
customer = env["res.partner"].create({"name": "Dai ly A", "phone": "0900000000"})
tracked = {"is_storable": True} if "is_storable" in env["product.product"]._fields else {"type": "product"}
product = env["product.product"].create({"name": "Hang A", "default_code": "A1", "list_price": 100000, "taxes_id": False, "invoice_policy": "order", **tracked})
warehouse = env["stock.warehouse"].search([("company_id", "=", main.id)], limit=1)
env["stock.quant"].with_context(inventory_mode=True).create({"product_id": product.id, "location_id": warehouse.lot_stock_id.id, "inventory_quantity": 10}).action_apply_inventory()


def order(company, quantity, confirm=True):
    made = env["sale.order"].with_company(company).create({"partner_id": customer.id, "user_id": seller.id, "company_id": company.id,
                                                          "order_line": [Command.create({"product_id": product.id, "product_uom_qty": quantity})]})
    if confirm:
        made.action_confirm()
    return made


first, second, draft = order(main, 3), order(other, 2), order(main, 1, confirm=False)
bill = first._create_invoices()
bill.invoice_date = datetime.now().date() - timedelta(days=40)
bill.invoice_date_due = bill.invoice_date + timedelta(days=30)
bill.action_post()
start = datetime.now().replace(hour=2, minute=0, second=0, microsecond=0)
env["calendar.event"].create({"name": "Tham", "start": start, "stop": start + timedelta(hours=1), "user_id": seller.id,
                              "partner_ids": [Command.set([seller.partner_id.id, customer.id])]})
keys = env["res.users.apikeys"].with_user(reader)
try:
    key = keys._generate(None, "thu", datetime.now() + timedelta(days=1))
except TypeError:
    key = keys._generate(None, "thu")
env.cr.commit()
print("SEED " + json.dumps({"key": key, "seller": str(seller.id), "customer": str(customer.id), "product": str(product.id), "orders": [first.name, second.name, draft.name],
                            "amounts": [first.amount_total, second.amount_total, draft.amount_total], "owed": bill.amount_residual}))
