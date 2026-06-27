from odoo import models, fields, api, _
from odoo.exceptions import UserError

class ContractCancelWizard(models.TransientModel):
    _name = 'property.contract.cancel.wizard'
    _description = 'Contract Cancellation Wizard'

    contract_id = fields.Many2one('property.contract', string='العقد', required=True)
    has_paid_invoices = fields.Boolean(compute='_compute_has_paid_invoices', string='يحتوي فواتير مدفوعة؟')
    cancel_reason = fields.Text(string='سبب الإلغاء', required=True)
    
    cancel_type = fields.Selection([
        ('cancel_all', 'إلغاء كلي (عكس فواتير مسددة + استرداد آلي للتأمين)'),
        ('keep_paid', 'حفظ المدفوعات (إلغاء المعلق فقط + استرداد آلي للتأمين)'),
        ('settlement', 'تسوية جزائية (خصم غرامة من التأمين)')
    ], string='طريقة الإلغاء', default='cancel_all')
    
    settlement_desc = fields.Char(string='وصف التسوية (يظهر في القيد)', default='رسوم إلغاء مبكر')
    settlement_amount = fields.Float(string='مبلغ التسوية (يُخصم من المستأجر)')
    settlement_account_id = fields.Many2one(
        'account.account', 
        string='حساب التسوية', 
        domain=[('account_type', 'in', ['income', 'income_other'])], 
        default=lambda self: self._default_settlement_account()
    )

    @api.model
    def _default_settlement_account(self):
        acc = self.env['account.account'].search([
            ('account_type', 'in', ['income', 'income_other']),
            '|', ('name', 'ilike', 'settlement'), ('name', 'ilike', 'stelment')
        ], limit=1)
        return acc.id if acc else False

    @api.depends('contract_id')
    def _compute_has_paid_invoices(self):
        for rec in self:
            paid_inv = rec.contract_id.invoice_ids.filtered(lambda inv: inv.payment_state in ['paid', 'in_payment', 'partial'] and inv.move_type == 'out_invoice')
            rec.has_paid_invoices = bool(paid_inv)

    def action_confirm_cancel(self):
        self.ensure_one()
        contract = self.contract_id
        contract.with_context(dynamic_check=True).write({'cancel_reason': self.cancel_reason})
        
        draft_invoices = contract.invoice_ids.filtered(lambda inv: inv.state == 'draft' and inv.move_type == 'out_invoice')
        for inv in draft_invoices:
            try:
                inv.with_context(dynamic_check=True).button_cancel()
            except Exception as e:
                raise UserError(f"حدث خطأ أثناء إلغاء الفاتورة المسودة {inv.name}:\n{str(e)}")
            
        posted_invoices = contract.invoice_ids.filtered(lambda inv: inv.state == 'posted' and inv.move_type == 'out_invoice')

        self.with_context(dynamic_check=True)._execute_cancellation_type(contract, posted_invoices)

        try:
            if contract.unit_id:
                contract.unit_id.with_context(dynamic_check=True).write({'state': 'available'})
            contract.with_context(dynamic_check=True).write({'state': 'cancelled'}) 
        except Exception as e:
            raise UserError(f"حدث خطأ أثناء تحديث حالة العقد أو الوحدة:\n{str(e)}")

        return {'type': 'ir.actions.act_window_close'}


    def _execute_cancellation_type(self, contract, posted_invoices):
        insurance_invoices = posted_invoices.filtered(lambda inv: 'تأمين' in (inv.invoice_origin or '') or 'تأمين' in inv.name)
        unpaid_invoices = posted_invoices.filtered(lambda inv: inv.payment_state == 'not_paid')

        invoices_to_reverse = self.env['account.move']
        
        if self.cancel_type == 'cancel_all':
            invoices_to_reverse = posted_invoices
        elif self.cancel_type in ['keep_paid', 'settlement']:
            invoices_to_reverse = unpaid_invoices | insurance_invoices

        # 1. عكس فواتير المستأجر
        for inv in invoices_to_reverse:
            try:
                reversal_wizard = self.env['account.move.reversal'].with_context(
                    active_model="account.move", 
                    active_ids=inv.ids,
                    dynamic_check=True 
                ).create({
                    'date': fields.Date.context_today(self),
                    'reason': f"إلغاء عقد رقم: {contract.name} - {self.cancel_reason}",
                    'journal_id': inv.journal_id.id,
                })
                res = reversal_wizard.reverse_moves()
                
                # قمنا بإيقاف الترحيل التلقائي للإشعار الدائن هنا لكي نتجنب أي فك ارتباط بالدفعات (والذي يسبب الخطأ)
                # ستبقى الإشعارات الدائنة كـ Draft، ويمكنك مراجعتها وترحيلها يدوياً بأمان.
                
            except Exception as e:
                raise UserError(f"🛑 خطأ من أودو أثناء عمل إشعار دائن للفاتورة {inv.name}:\n{str(e)}\nهذه الفاتورة محمية بالضرائب أو مسددة بطريقة تمنع عكسها.")
                
            # 2. عكس كشف المالك
            self._reverse_owner_statements(inv)

        if self.cancel_type == 'settlement' and self.settlement_amount > 0:
            self._create_settlement_entry(contract, self.settlement_amount, self.settlement_desc)


    def _reverse_owner_statements(self, tenant_invoice):
        linked_statements = self.env['property.owner.statement'].search([('invoice_id', '=', tenant_invoice.id)])
        for stmt in linked_statements:
            try:
                if stmt.settlement_move_id and stmt.settlement_move_id.state == 'posted':
                    reversal = self.env['account.move.reversal'].with_context(
                        active_model="account.move", 
                        active_ids=stmt.settlement_move_id.ids,
                        dynamic_check=True
                    ).create({
                        'date': fields.Date.context_today(self),
                        'reason': f"عكس مستحقات المالك بسبب إلغاء الفاتورة",
                        'journal_id': stmt.settlement_move_id.journal_id.id,
                    })
                    res = reversal.reverse_moves()
                    # إيقاف الترحيل التلقائي أيضاً لحماية القيود
                stmt.write({'is_cancelled': True})
            except Exception as e:
                raise UserError(f"🛑 خطأ أثناء عكس كشف المالك المرتبط بالفاتورة {tenant_invoice.name}:\n{str(e)}")


    def _create_settlement_entry(self, contract, amount, desc):
        if not self.settlement_account_id:
            raise UserError("⚠️ يرجى تحديد حساب التسوية من الشاشة أولاً.")

        try:
            # 1. البحث عن دفتر المبيعات المناسب لإصدار الفاتورة
            sale_journal = self.env['account.journal'].search([('type', '=', 'sale')], limit=1)
            if not sale_journal:
                raise UserError("لا يوجد دفتر يومية للمبيعات (Sales Journal) لإصدار الفاتورة.")

            # 2. إنشاء الفاتورة وربطها بالعقد والمستأجر
            invoice = self.env['account.move'].with_context(dynamic_check=True).create({
                'move_type': 'out_invoice',
                'partner_id': contract.tenant_id.id,
                'invoice_date': fields.Date.context_today(self),
                'invoice_origin': f"تسوية وإنهاء عقد: {contract.name}",
                'contract_id': contract.id, # لكي تظهر داخل الأزرار الذكية للعقد
                'journal_id': sale_journal.id,
                'invoice_line_ids': [
                    (0, 0, {
                        'name': desc,
                        'quantity': 1,
                        'price_unit': amount,
                        'account_id': self.settlement_account_id.id,
                        # يمكنك تفعيل السطر التالي مستقبلاً إذا أردت تطبيق ضريبة القيمة المضافة على الغرامة
                        # 'tax_ids': [(6, 0, [contract.vat_d.id])] if contract.vat_d else False,
                    })
                ]
            })
            
            # 3. حفظ الفاتورة كمسودة (Draft) لكي تقوم بمراجعتها وطباعتها أو ترحيلها لاحقاً
            # invoice.with_context(dynamic_check=True).action_post()
            
        except Exception as e:
            raise UserError(f"🛑 خطأ أثناء إنشاء فاتورة التسوية:\n{str(e)}")

