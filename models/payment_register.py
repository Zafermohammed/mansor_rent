from odoo import models

class AccountMoveLine(models.Model):
    _inherit = 'account.move.line'
    def reconcile(self):
        res = super(AccountMoveLine, self).reconcile()
        # التقاط الفواتير التي دفعها المستأجر للتو
        invoices = self.mapped('move_id').filtered(lambda m:
            m.move_type == 'out_invoice'
            and m.payment_state in ('paid', 'in_payment')
            and m.contract_id
            and m.owner_id
            and m.partner_id.id == m.contract_id.tenant_id.id
            and not m.owner_statement_id
        )
        for invoice in invoices:
            invoice._create_owner_statement_and_commission()
        return res

# class AccountMoveLine(models.Model):
#     _inherit = 'account.move.line'

#     def reconcile(self):
#         # 1. تنفيذ أوامر أودو الأصلية لدفع وتسديد الفاتورة
#         res = super(AccountMoveLine, self).reconcile()

#         # 2. التقاط جميع الفواتير التي اشتركت في الدفع وأصبحت "مدفوعة" الآن
#         invoices = self.mapped('move_id').filtered(lambda m:
#             m.move_type == 'out_invoice'
#             and m.payment_state in ('paid', 'in_payment')
#             and m.contract_id
#             and m.owner_id
#             and m.partner_id.id == m.contract_id.tenant_id.id  # شرط حاسم: التأكد أنها فاتورة مستأجر وليست فاتورة عمولة
#             and not m.owner_statement_id
#         )

#         # 3. بمجرد التقاط الفاتورة.. يتم إطلاق الانفجار (إنشاء مستند المالك + فاتورة العمولة آلياً)
#         for invoice in invoices:
#             invoice._create_owner_statement_and_commission()

#         return res


# # class AccountMoveLine(models.Model):
# #     _inherit = 'account.move.line'

# #     def reconcile(self):
# #         res = super().reconcile()

# #         # بعد أي reconciliation
# #         moves = self.mapped('move_id').filtered(
# #             lambda m: m.move_type == 'out_invoice'
# #                       and m.amount_residual == 0
# #                       and m.contract_id
# #                       and m.contract_id.owner_id
# #                     #   and not m.owner_statement_id
# #         )

# #         moves.create_owner_statement_and_commission()
# #         for move in moves:
# #             # 1️⃣ إنشاء كشف المالك
# #             if not move.owner_statement_id:
# #                 move.create_owner_statement_and_commission()

# #             # 2️⃣ إنشاء فاتورة عمولة المكتب
# #             move._create_commission_invoice()

# #         return res
