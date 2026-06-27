from odoo import models, fields, api, _
from odoo.exceptions import UserError

class PropertyOwnerStatement(models.Model):
    _name = 'property.owner.statement'
    _description = 'Owner Statement'
    _inherit = ['mail.thread', 'mail.activity.mixin']
    _order = 'date desc'

    # =========================
    # Basic Fields
    # =========================

    owner_id = fields.Many2one(
        'res.partner',
        string='Owner',
        required=True,
        tracking=True
    )

    contract_id = fields.Many2one(
        'property.contract',
        string='Contract',
        tracking=True
    )

    invoice_id = fields.Many2one(
        'account.move',
        string='Tenant Invoice',
        required=True,
        domain="[('move_type','=','out_invoice'),('state','=','posted')]",
        tracking=True
    )

    date = fields.Date(
        default=fields.Date.context_today,
        tracking=True
    )

    currency_id = fields.Many2one(
        'res.currency',
        default=lambda self: self.env.company.currency_id,
        required=True
    )

    gross_amount = fields.Monetary(readonly=True)
    commission_amount = fields.Monetary(readonly=True)
    vat_amount = fields.Monetary(readonly=True)
    net_amount = fields.Monetary(readonly=True)
    move_id = fields.Many2one('account.move', string="Journal Entry")

    settlement_move_id = fields.Many2one(
        'account.move',
        string='Settlement Entry',
        copy=False
    )

    residual_amount = fields.Monetary(
        compute="_compute_residual_amount",
        string="Residual",
        store=False
    )

    state = fields.Selection([
        ('draft', 'Open'),
        ('partial', 'Partial'),
        ('paid', 'Paid'),
        ('cancel', 'Canceled'),
    ], string='Status', default='draft', compute='_compute_statement_state', tracking=True)

    move_count = fields.Integer(compute='_compute_move_count')



        # =========================
    # حقول مديونيات المالك والفواتير
    # =========================
    total_maintenance_debts = fields.Monetary(
        compute="_compute_open_maintenance_invoices",
        string="إجمالي مديونيات الصيانة المفتوحة",
    )
    open_maintenance_invoice_ids = fields.Many2many(
        'account.move',
        compute='_compute_open_maintenance_invoices',
        string='فواتير Μדיونیة مفتوحة',
    )
    settled_maintenance_invoice_ids = fields.Many2many(
        'account.move',
        relation='property_owner_stmt_settled_inv_rel',
        string='فواتير الصيانة المستقطعة بهذا الكشف',
        readonly=True,
        copy=False
    )
    is_cancelled = fields.Boolean(string="Cancelled?", default=False, copy=False)


    # حقل مساعد لحساب عدد الفواتير المسددة لكتابته على الزر الذكي
    settled_count = fields.Integer(compute='_compute_settled_count', string='فواتير مسددة')
    
        # ======= حقول إحصاء القيود =======
    related_moves_count = fields.Integer(compute='_compute_related_moves_count', string='عدد القيود')

    # =========================================================
    # دالة لتجميل العنوان في الشريط العلوي بدلاً من اسم الكلاس
    # =========================================================
    @api.depends('owner_id', 'invoice_id')
    def _compute_display_name(self):
        for rec in self:
            if rec.owner_id and rec.invoice_id:
                # سيظهر: كشف (محمد عمر علي) - INV/2026/00054
                rec.display_name = f"كشف {rec.owner_id.name} - {rec.invoice_id.name}"
            elif rec.owner_id:
                rec.display_name = f"كشف مستحقات {rec.owner_id.name}"
            else:
                rec.display_name = "كشف مستحقات جديد"


    def _compute_related_moves_count(self):
        for rec in self:
            if not rec.settlement_move_id:
                rec.related_moves_count = 0
            else:
                # تتبع جميع القيود المرتبطة عبر شجرة حساب المورد (الصادر والوارد والمقاصة)
                payable_lines = rec.settlement_move_id.line_ids.filtered(lambda l: l.account_id.account_type == 'liability_payable')
                partials = payable_lines.matched_debit_ids | payable_lines.matched_credit_ids
                related_moves = rec.settlement_move_id | partials.debit_move_id.move_id | partials.credit_move_id.move_id
                rec.related_moves_count = len(related_moves)

    def action_view_related_moves(self):
        self.ensure_one()
        if not self.settlement_move_id:
            return
            
        payable_lines = self.settlement_move_id.line_ids.filtered(lambda l: l.account_id.account_type == 'liability_payable')
        partials = payable_lines.matched_debit_ids | payable_lines.matched_credit_ids
        related_moves = self.settlement_move_id | partials.debit_move_id.move_id | partials.credit_move_id.move_id
        
        return {
            'name': 'القيود المحاسبية (الاستحقاق والسداد والمقاصة)',
            'view_mode': 'list,form',
            'res_model': 'account.move',
            'domain': [('id', 'in', related_moves.ids)],
            'type': 'ir.actions.act_window',
            'context': {'create': False, 'delete': False}
        }


    @api.depends('settled_maintenance_invoice_ids')
    def _compute_settled_count(self):
        for rec in self:
            rec.settled_count = len(rec.settled_maintenance_invoice_ids)

    @api.depends('residual_amount', 'net_amount', 'settlement_move_id', 'is_cancelled')
    def _compute_statement_state(self):
        for rec in self:
            if rec.is_cancelled:
                rec.state = 'cancel' # هذا سيجبر الكشف على أخذ حالة الإلغاء فوراً
            elif not rec.settlement_move_id:
                rec.state = 'draft'
            elif rec.residual_amount == 0.0:
                rec.state = 'paid'
            elif rec.residual_amount < rec.net_amount:
                rec.state = 'partial'
            else:
                rec.state = 'draft'




    # ==========================================
    # وظائف (أزرار الاختصار - Smart Buttons)
    # ==========================================
    def action_view_open_debts(self):
        self.ensure_one()
        invoices = self.env['account.move'].search([
            ('partner_id', '=', self.owner_id.id),
            ('move_type', '=', 'out_invoice'),
            ('state', '=', 'posted'),
            ('payment_state', 'in', ['not_paid', 'partial'])
        ])
        return {
            'name': 'المديونيات المفتوحة للمالك',
            'view_mode': 'list,form',
            'res_model': 'account.move',
            'domain': [('id', 'in', invoices.ids)],
            'type': 'ir.actions.act_window',
            'context': {'create': False, 'delete': False} # لمنع التعديل العشوائي من قبل المستخدم
        }

    def action_view_settled_debts(self):
        self.ensure_one()
        return {
            'name': 'الفواتير المستقطعة والمسددة بهذا الكشف',
            'view_mode': 'list,form',
            'res_model': 'account.move',
            'domain': [('id', 'in', self.settled_maintenance_invoice_ids.ids)],
            'type': 'ir.actions.act_window',
            'context': {'create': False, 'delete': False}
        }


    @api.depends('owner_id')
    def _compute_open_maintenance_invoices(self):
        for rec in self:
            if rec.owner_id:
                invoices = self.env['account.move'].search([
                    ('partner_id', '=', rec.owner_id.id),
                    ('move_type', '=', 'out_invoice'),
                    ('state', '=', 'posted'),
                    ('payment_state', 'in', ['not_paid', 'partial'])
                ])
                rec.open_maintenance_invoice_ids = invoices.ids
                rec.total_maintenance_debts = sum(invoices.mapped('amount_residual'))
            else:
                rec.open_maintenance_invoice_ids = False
                rec.total_maintenance_debts = 0.0


    def _compute_move_count(self):
        for rec in self:
            rec.move_count = 1 if rec.move_id else 0
    

    # @api.depends('residual_amount', 'net_amount', 'settlement_move_id')
    # def _compute_statement_state(self):
    #     for rec in self:
    #         if not rec.settlement_move_id:
    #             rec.state = 'draft'
    #         elif rec.residual_amount == 0.0:
    #             rec.state = 'paid'
    #         elif rec.residual_amount > 0.0 and rec.residual_amount < rec.net_amount:
    #             rec.state = 'partial'
    #         else:
    #             rec.state = 'draft'



    @api.depends('settlement_move_id.line_ids.amount_residual')
    def _compute_residual_amount(self):
        for rec in self:
            if rec.settlement_move_id:
                payable_line = rec.settlement_move_id.line_ids.filtered(
                    lambda l: l.account_id.account_type == 'liability_payable' and l.partner_id.id == rec.owner_id.id
                )
                rec.residual_amount = abs(sum(payable_line.mapped('amount_residual')))
            else:
                rec.residual_amount = 0.0



    
        # ==============================================================
    # 🌟 1. دالة الدفع البنكي المجمّع (التي تعوض الدفع العادي أيضاً) 
    # ==============================================================
    def action_batch_register_payment(self):
        """ إطلاق ساحر الدفع (Payment Wizard) لكشف أو مجموعة كشوفات """
        owners = self.mapped('owner_id')
        if len(owners) > 1:
            raise UserError("عفواً 🛑! لا يمكنك دمج دفعات أو سداد لكشوفات تخص (مُلاك مختلفين) في عملية واحدة. يرجى التحديد لمالك واحد فقط.")

        payable_lines = self.env['account.move.line']
        for rec in self:
            if rec.settlement_move_id:
                lines = rec.settlement_move_id.line_ids.filtered(
                    lambda l: l.account_id.account_type == 'liability_payable'
                    and l.partner_id.id == rec.owner_id.id
                    and not l.reconciled
                    and abs(l.amount_residual) > 0
                )
                payable_lines |= lines

        if not payable_lines:
            raise UserError("لا توجد مبالغ مستحقة للدفع في المستند/المستندات المحددة (ربما تم تسديدها مسبقاً).")

        return {
            'name': 'تحويل بنكي للمالك',
            'type': 'ir.actions.act_window',
            'res_model': 'account.payment.register',
            'view_mode': 'form',
            'target': 'new',
            'context': {
                'active_model': 'account.move.line',
                'active_ids': payable_lines.ids,
                'default_partner_id': owners[0].id,
            },
        }

    # ==============================================================
    # 🌟 2. دالة التسوية (المدعومة بخاصية الدفع المجمّع)
    # ==============================================================
    def action_deduct_owner_invoices(self):
        """ خصم المديونيات وإقفال الفواتير سواء لكشف واحد أو مجموعة كشوفات """
        owners = self.mapped('owner_id')
        if len(owners) > 1:
            raise UserError("عفواً 🛑! لا يمكن إجراء مقاصة لملاك مختلفين في نفس الوقت. حدد كشوفات مالك واحد.")

        total_offset_global = 0.0

        for rec in self:
            if not rec.settlement_move_id or rec.residual_amount <= 0:
                continue # يتجاوز الكشوفات المسددة سلفاً

            owner_payable_account = rec.contract_id._get_setting_account('property.owner_payable_account_id')
            
            open_invoices = self.env['account.move'].search([
                ('partner_id', '=', rec.owner_id.id),
                ('move_type', '=', 'out_invoice'),
                ('state', '=', 'posted'),
                ('payment_state', 'in', ['not_paid', 'partial'])
            ], order='invoice_date asc')

            if not open_invoices:
                break # نوقف الدائرة لأن هذا المالك انتهت كل فواتيره المفتوحة

            line_ids = []
            remaining_to_offset = rec.residual_amount
            total_offset = 0.0
            ar_lines_to_reconcile = self.env['account.move.line']
            
            for inv in open_invoices:
                if remaining_to_offset <= 0: break
                
                inv_ar_lines = inv.line_ids.filtered(lambda l: l.account_id.account_type == 'asset_receivable')
                if not inv_ar_lines: continue
                inv_ar_line = inv_ar_lines[0]
                
                amount = min(inv.amount_residual, remaining_to_offset)
                
                line_ids.append((0, 0, {
                    'name': f'سداد مقاصة داخلي لفاتورة: {inv.name}',
                    'account_id': inv_ar_line.account_id.id,
                    'partner_id': rec.owner_id.id,
                    'debit': 0.0,
                    'credit': amount,
                }))
                
                ar_lines_to_reconcile |= inv_ar_line
                remaining_to_offset -= amount
                total_offset += amount

            if total_offset == 0: continue

            line_ids.append((0, 0, {
                'name': 'خصم فواتير مستحقة من رصيد الكشف',
                'account_id': owner_payable_account.id,
                'partner_id': rec.owner_id.id,
                'debit': total_offset,
                'credit': 0.0,
            }))

            contra_move = self.env['account.move'].create({
                'move_type': 'entry',
                'date': fields.Date.context_today(rec),
                'ref': f'مقاصة فواتير داخلي - مستند ({rec.id})',
                'line_ids': line_ids
            })
            contra_move.action_post()

            statement_payable_line = rec.settlement_move_id.line_ids.filtered(
                lambda l: l.account_id.id == owner_payable_account.id and l.partner_id.id == rec.owner_id.id and not l.reconciled
            )
            contra_debit_line = contra_move.line_ids.filtered(lambda l: l.debit > 0)
            if statement_payable_line and contra_debit_line:
                (statement_payable_line + contra_debit_line).reconcile()

            ar_accounts = set(ar_lines_to_reconcile.mapped('account_id.id'))
            for acc_id in ar_accounts:
                ar_lines = ar_lines_to_reconcile.filtered(lambda l: l.account_id.id == acc_id)
                credit_lines = contra_move.line_ids.filtered(lambda l: l.account_id.id == acc_id and l.credit > 0)
                (ar_lines + credit_lines).reconcile()

            rec.settled_maintenance_invoice_ids = [(4, inv.id) for inv in open_invoices if inv in ar_lines_to_reconcile.mapped('move_id')]
            total_offset_global += total_offset

        # =============== التعديل المفصلي لتنبيهات النظام ===============
        if total_offset_global == 0:
            raise UserError("لم يتم تنفيذ أي إجراء! إما أن الكشوفات التي حددتها مسددة بالكامل (متبقي 0)، أو لا توجد أي مديونيات فواتير صيانة على هذا المالك.")

        return {
            'type': 'ir.actions.client', 
            'tag': 'display_notification',
            'params': { 
                'title': 'تمت التسوية بنجاح 🎯', 
                'message': f'تم استقطاع مبلغ إجمالي بقيمة ({total_offset_global}) عبر الكشوفات المحددة.', 
                'type': 'success', 
                'sticky': False, 
                'next': {'type': 'ir.actions.client', 'tag': 'reload'} 
            }
        }



    def action_register_payment(self):
        for rec in self:
            if not rec.settlement_move_id:
                raise UserError(_("لا توجد قيود تسوية لنقوم بدفعها!"))

        payable_lines = self.env['account.move.line']
        for rec in self:
            lines = rec.settlement_move_id.line_ids.filtered(
                lambda l: l.account_id.account_type == 'liability_payable'
                and l.partner_id.id == rec.owner_id.id
                and not l.reconciled
                and abs(l.amount_residual) > 0
            )
            payable_lines |= lines

        if not payable_lines:
            raise UserError(_("تم تسديد المالك بالكامل ولا توجد مبالغ مستحقة."))

        return {
            'name': _('تحويل بنكي للمالك'),
            'type': 'ir.actions.act_window',
            'res_model': 'account.payment.register',
            'view_mode': 'form',
            'target': 'new',
            'context': {
                'active_model': 'account.move.line',
                'active_ids': payable_lines.ids,
            },
        }

    



    # def action_register_payment(self):
    #     # 1. التأكد أن جميع فواتير المستأجرين مدفوعة أولاً
    #     for rec in self:
    #         if rec.invoice_id.payment_state != 'paid':
    #             raise UserError(_(f"الفاتورة المرتبطة بالعقد {rec.contract_id.name} لم يتم سدادها بعد من المستأجر."))

    #     payable_lines = self.env['account.move.line']
        
    #     for rec in self:
    #         if not rec.settlement_move_id:
    #             receivable_line = self.env['account.move.line']

    #             # ====== الخطوة 1: إنشاء فاتورة ضريبية رسمية للعمولة على المالك ======
    #             if rec.commission_amount > 0:
    #                 commission_income_account = rec.contract_id._get_setting_account('property.commission_account_id')
    #                 vat_tax = rec.contract_id.vat_d
    #                 sale_journal = self.env['account.journal'].search([('type', '=', 'sale')], limit=1)
                    
    #                 commission_invoice = self.env['account.move'].create({
    #                     'move_type': 'out_invoice',
    #                     'partner_id': rec.owner_id.id,
    #                     'invoice_date': rec.date,
    #                     'invoice_origin': f"عمولة إيجار للمستند - {rec.invoice_id.name}",
    #                     'contract_id': rec.contract_id.id,
    #                     'journal_id': sale_journal.id,
    #                     'invoice_line_ids': [(0, 0, {
    #                         'name': f'عمولة الإدارة - الفاتورة {rec.invoice_id.name}',
    #                         'quantity': 1,
    #                         'price_unit': rec.commission_amount,
    #                         'account_id': commission_income_account.id,
    #                         'tax_ids': [(6, 0, [vat_tax.id])] if vat_tax else False,
    #                     })],
    #                 })
    #                 commission_invoice.action_post()

    #                 # نحتفظ بسطر "العملاء" من هذه الفاتورة لنغلق به الفاتورة لاحقاً
    #                 receivable_line = commission_invoice.line_ids.filtered(
    #                     lambda l: l.account_id.account_type == 'asset_receivable'
    #                 )

    #             # ====== الخطوة 2: قيد التسوية وتصفير الحسابات (Clearing & Offset) ======
    #             rental_clearing = rec.contract_id._get_setting_account('property.rent_clearing_account_id')
    #             owner_payable_account = rec.contract_id._get_setting_account('property.owner_payable_account_id')
    #             total_deduction = rec.commission_amount + rec.vat_amount

    #             line_ids = [
    #                 # مدين: تصفير الحساب الوسيط (بالإجمالي كاملاً 100%) لكي يرصد للصفر بشكل صحيح!
    #                 (0, 0, {
    #                     'name': 'تصفية إيجار مستأجر',
    #                     'account_id': rental_clearing.id,
    #                     'partner_id': rec.invoice_id.partner_id.id, # لتطابق المستأجر
    #                     'debit': rec.gross_amount,
    #                     'credit': 0.0,
    #                 }),
    #                 # دائن: إقفال صافي مستحقات المالك الفعلي (Net Amount)
    #                 (0, 0, {
    #                     'name': 'مستحقات مالك (Ready to Pay)',
    #                     'account_id': owner_payable_account.id,
    #                     'partner_id': rec.owner_id.id,
    #                     'debit': 0.0,
    #                     'credit': rec.net_amount,
    #                 }),
    #             ]

    #             # لو يوجد عمولة، نضيف سطر يخصم قيمة فاتورة العمولة مباشرة في القيد
    #             if rec.commission_amount > 0 and receivable_line:
    #                 line_ids.append((0, 0, {
    #                     'name': 'سداد داخلي وتلقائي لفاتورة العمولة',
    #                     'account_id': receivable_line.account_id.id,
    #                     'partner_id': rec.owner_id.id,
    #                     'debit': 0.0,
    #                     'credit': total_deduction,
    #                 }))

    #             move = self.env['account.move'].create({
    #                 'move_type': 'entry',
    #                 'date': rec.date,
    #                 'ref': f'تسوية مالك للفاتورة - {rec.invoice_id.name}',
    #                 'line_ids': line_ids
    #             })
    #             move.action_post()
    #             rec.settlement_move_id = move.id

    #             # ====== الخطوة 3: سداد فاتورة العمولة آلياً بالمقاصة (Reconciliation) ======
    #             if rec.commission_amount > 0 and receivable_line:
    #                 settlement_credit_line = move.line_ids.filtered(
    #                     lambda l: l.account_id == receivable_line.account_id and l.credit > 0 and l.partner_id.id == rec.owner_id.id
    #                 )
    #                 # هذا السطر الرهيب يجعل فاتورة العمولة "Paid" بالملي دون أن تضطر لسحب أموال من البنك
    #                 (receivable_line + settlement_credit_line).reconcile()

    #         # ====== تجهيز السطور التي ستُسدد عبر البنك ورفعها لمعالج الدفع (الويزارد) ======
    #         stmt_payable_lines = rec.settlement_move_id.line_ids.filtered(
    #             lambda l: l.account_id.account_type == 'liability_payable'
    #             and l.partner_id.id == rec.owner_id.id
    #             and not l.reconciled
    #             and abs(l.amount_residual) > 0
    #         )
    #         payable_lines |= stmt_payable_lines

    #     if not payable_lines:
    #         raise UserError(_("تم تصفية هذا الحساب مسبقاً ولا توجد مستحقات باقية للمالك."))

    #     ctx = {
    #         'active_model': 'account.move.line',
    #         'active_ids': payable_lines.ids,
    #     }

    #     return {
    #         'name': _('سداد المتبقي للمالك'),
    #         'type': 'ir.actions.act_window',
    #         'res_model': 'account.payment.register',
    #         'view_mode': 'form',
    #         'target': 'new',
    #         'context': ctx,
    #     }



    # =========================
    # Open Default Payment Wizard
    # =========================

    # def action_register_payment(self):
    #     self.ensure_one()

    #     # Check if the tenant invoice is paid
    #     if self.invoice_id.payment_state != 'paid':
    #         raise UserError(_("Tenant invoice must be paid first."))

    #     # Create Settlement if not exists
    #     if not self.settlement_move_id:
    #         rental_clearing = self.contract_id._get_setting_account(
    #             'property.rent_clearing_account_id'
    #         )

    #         owner_payable_account = self.contract_id._get_setting_account(
    #             'property.owner_payable_account_id'
    #         )

    #         move_vals = {
    #             'move_type': 'entry',
    #             'date': self.date,
    #             'ref': f'Settlement - {self.invoice_id.name}',
    #             'currency_id': self.currency_id.id or self.env.company.currency_id.id,
    #             'line_ids': [
    #                 (0, 0, {
    #                     'name': 'Clear Owner Net',
    #                     'account_id': rental_clearing.id,
    #                     'debit': self.net_amount,
    #                     'credit': 0.0,
    #                     'currency_id': self.invoice_id.currency_id.id
    #                 }),
    #                 (0, 0, {
    #                     'name': 'Owner Payable',
    #                     'account_id': owner_payable_account.id,
    #                     'partner_id': self.owner_id.id,
    #                     'debit': 0.0,
    #                     'credit': self.net_amount,
    #                     'currency_id': self.invoice_id.currency_id.id
    #                 }),
    #             ]
    #         }

    #         move = self.env['account.move'].create(move_vals)
    #         move.action_post()

    #         self.settlement_move_id = move.id
    #         # self.state = 'confirmed'

    #     # Filter payable lines
    #     payable_lines = self.settlement_move_id.line_ids.filtered(
    #         lambda l: l.account_id.account_type == 'liability_payable'
    #         and l.partner_id.id == self.owner_id.id
    #         and not l.reconciled
    #         and abs(l.amount_residual) > 0
    #     )

    #     for l in self.settlement_move_id.line_ids:
    #         print(
    #             "TYPE:", l.account_id.account_type,
    #             "PARTNER:", l.partner_id.id,
    #             "RESIDUAL:", l.amount_residual,
    #             "RECONCILED:", l.reconciled
    #         )

        

    #     if not payable_lines:
    #         raise UserError(_("There are no payable lines for this owner."))

    #     # Prepare the context for the payment wizard
    #     ctx = {
    #         'active_model': 'account.move.line',
    #         'active_ids': payable_lines.ids,
    #         'default_partner_id': self.owner_id.id,
    #         'default_partner_type': 'supplier',
    #         'default_payment_type': 'outbound',
    #         # 'default_communication': f'Owner Payment - {self.invoice_id.name}',
    #         # 'default_amount': abs(self.residual_amount) or self.net_amount,
    #         'default_currency_id': self.currency_id.id,
    #         # 'allow_partials': True,
    #     }

    #     return {
    #         'name': _('Register Payment'),
    #         'type': 'ir.actions.act_window',
    #         'res_model': 'account.payment.register',
    #         'view_mode': 'form',
    #         'target': 'new',
    #         'context': ctx,
    #     }

    # =========================
    # Residual + State Handling
    # =========================

    @api.depends('settlement_move_id.line_ids.amount_residual')
    def _compute_residual_amount(self):
        for rec in self:
            if rec.settlement_move_id:
                payable_line = rec.settlement_move_id.line_ids.filtered(
                    lambda l: l.account_id.account_type == 'liability_payable'
                )
                rec.residual_amount = abs(sum(payable_line.mapped('amount_residual')))
            else:
                rec.residual_amount = 0.0

            # Update state dynamically
            # if rec.state in ['draft', 'partial', 'paid']:
            #     if rec.residual_amount == 0 and rec.settlement_move_id:
            #         rec.state = 'paid'
            #     elif rec.residual_amount < rec.net_amount:
            #         rec.state = 'partial'
            #     else:
            #         rec.state = 'draft'



# from odoo import models, fields, api, _
# from odoo.exceptions import UserError


# class PropertyOwnerStatement(models.Model):
#     _name = 'property.owner.statement'
#     _description = 'Owner Statement'
#     _inherit = ['mail.thread', 'mail.activity.mixin']
#     _order = 'date desc'

#     # =========================
#     # Basic Fields
#     # =========================

#     owner_id = fields.Many2one(
#         'res.partner',
#         string='Owner',
#         required=True,
#         tracking=True
#     )

#     contract_id = fields.Many2one(
#         'property.contract',
#         string='Contract',
#         tracking=True
#     )

#     invoice_id = fields.Many2one(
#         'account.move',
#         string='Tenant Invoice',
#         required=True,
#         domain="[('move_type','=','out_invoice'),('state','=','posted')]",
#         tracking=True
#     )

#     date = fields.Date(
#         default=fields.Date.context_today,
#         tracking=True
#     )

#     currency_id = fields.Many2one(
#         'res.currency',
#         default=lambda self: self.env.company.currency_id
#     )

#     gross_amount = fields.Monetary(readonly=True)
#     commission_amount = fields.Monetary(readonly=True)
#     vat_amount = fields.Monetary(readonly=True)
#     net_amount = fields.Monetary(readonly=True)
#     move_id = fields.Many2one('account.move', string="Journal Entry")

#     settlement_move_id = fields.Many2one(
#         'account.move',
#         string='Settlement Entry',
#         copy=False
#     )

#     residual_amount = fields.Monetary(
#         compute="_compute_residual_amount",
#         string="Residual",
#         store=False
#     )

#     state = fields.Selection([
#         ('draft', 'Draft'),
#         ('confirmed', 'Confirmed'),
#         ('partial', 'Partial'),
#         ('paid', 'Paid'),
#     ], default='draft', tracking=True)

#     move_count = fields.Integer(compute='_compute_move_count')

#     def _compute_move_count(self):
#         for rec in self:
#             rec.move_count = 1 if rec.move_id else 0

    

#     # =========================
#     # Confirm Settlement
#     # =========================

#     # def action_confirm(self):
#     #     for rec in self:

#     #         if rec.settlement_move_id:
#     #             raise UserError(_("Settlement already created."))

#     #         if rec.invoice_id.payment_state != 'paid':
#     #             raise UserError(_("Tenant invoice must be paid first."))

#     #         rental_clearing = rec.contract_id._get_setting_account(
#     #             'property.rent_clearing_account_id'
#     #         )
#     #         # commission_account = rec.contract_id._get_setting_account(
#     #         #     'property.commission_account_id'
#     #         # )
#     #         # vat_account = rec.contract_id._get_setting_account(
#     #         #     'property.vat_account_id'
#     #         # )
#     #         owner_payable_account = rec.contract_id._get_setting_account(
#     #             'property.owner_payable_account_id'
#     #         )

#     #         move_vals = {
#     #             'move_type': 'entry',
#     #             'date': rec.date,
#     #             'ref': f'Settlement - {rec.invoice_id.name}',
#     #             'line_ids': [
#     #                 # 🔹 1. Dr Clearing (FULL AMOUNT)
#     #                 (0, 0, {
#     #                     'name': 'Clear Owner Net',
#     #                     'account_id': rental_clearing.id,
#     #                     'debit': rec.net_amount,
#     #                     'credit': 0.0,
#     #                 }),

#     #                 # 🔹 2. Cr Owner Payable (NET)
#     #                 (0, 0, {
#     #                     'name': 'Owner Payable',
#     #                     'account_id': owner_payable_account.id,
#     #                     'partner_id': rec.owner_id.id,
#     #                     'debit': 0.0,
#     #                     'credit': rec.net_amount,
#     #                 }),

#                     # Dr Rental Clearing
#                     # (0, 0, {
#                     #     'name': 'Clear Rental',
#                     #     'account_id': rental_clearing.id,
#                     #     'debit': rec.gross_amount,
#                     #     'credit': 0.0,
#                     # }),

#                     # # # Cr Commission
#                     # (0, 0, {
#                     #     'name': 'Commission',
#                     #     'account_id': commission_account.id,
#                     #     'debit': 0.0,
#                     #     'credit': rec.commission_amount,
#                     # }),

#                     # # # Cr VAT
#                     # (0, 0, {
#                     #     'name': 'VAT on Commission',
#                     #     'account_id': vat_account.id,
#                     #     'debit': 0.0,
#                     #     'credit': rec.vat_amount,
#                     # }),

#                     # Cr Owner Payable
#                     # (0, 0, {
#                     #     'name': 'Owner Payable',
#                     #     'account_id': owner_payable_account.id,
#                     #     'partner_id': rec.owner_id.id,
#                     #     'debit': 0.0,
#                     #     'credit': rec.net_amount,
#                     # }),
#             #     ]
#             # }

#             # move = self.env['account.move'].create(move_vals)
#             # move.action_post()

#             # rec.settlement_move_id = move.id
#             # rec.state = 'confirmed'

#     # =========================
#     # Open Default Payment Wizard
#     # =========================

#     def action_register_payment(self):
#         self.ensure_one()

#         if self.invoice_id.payment_state != 'paid':
#             raise UserError(_("Tenant invoice must be paid first."))

#         # ✅ إنشاء Settlement لو ما موجود
#         if not self.settlement_move_id:
#             rental_clearing = self.contract_id._get_setting_account(
#                 'property.rent_clearing_account_id'
#             )

#             owner_payable_account = self.contract_id._get_setting_account(
#                 'property.owner_payable_account_id'
#             )

#             move_vals = {
#                 'move_type': 'entry',
#                 'date': self.date,
#                 'ref': f'Settlement - {self.invoice_id.name}',
#                 'line_ids': [
#                     (0, 0, {
#                         'name': 'Clear Owner Net',
#                         'account_id': rental_clearing.id,
#                         'debit': self.net_amount,
#                         'credit': 0.0,
#                     }),
#                     (0, 0, {
#                         'name': 'Owner Payable',
#                         'account_id': owner_payable_account.id,
#                         'partner_id': self.owner_id.id,
#                         'debit': 0.0,
#                         'credit': self.net_amount,
#                     }),
#                 ]
#             }

#             move = self.env['account.move'].create(move_vals)
#             move.action_post()

#             self.settlement_move_id = move.id
#             self.state = 'confirmed'

#         # ✅ فلترة payable lines
#         payable_lines = self.settlement_move_id.line_ids.filtered(
#             lambda l: l.account_id.account_type == 'liability_payable'
#             and l.partner_id.id == self.owner_id.id
#             and not l.reconciled
#             # and l.balance < 0
#         )

#         if not payable_lines:
#             raise UserError(_("Nothing to pay."))

#         # 🔥 أهم جزء (context الصحيح)
#         ctx = {
#             'active_model': 'account.move.line',
#             'active_ids': payable_lines.ids,

#             # ✅ مهم جداً
#             'default_partner_id': self.owner_id.id,
#             'default_partner_type': 'supplier',

#             # يخلي Odoo يستخدم Payable
#             'default_payment_type': 'outbound',

#             # optional
#             'default_communication': f'Owner Payment - {self.invoice_id.name}',
#         }

#         return {
#             'name': _('Register Payment'),
#             'type': 'ir.actions.act_window',
#             'res_model': 'account.payment.register',
#             'view_mode': 'form',
#             'target': 'new',
#             'context': ctx,
#         }

#     # =========================
#     # Residual + State Handling
#     # =========================

#     @api.depends('settlement_move_id.line_ids.amount_residual')
#     def _compute_residual_amount(self):
#         for rec in self:
#             if rec.settlement_move_id:
#                 payable_line = rec.settlement_move_id.line_ids.filtered(
#                     lambda l: l.account_id.account_type == 'liability_payable'
#                 )
#                 rec.residual_amount = sum(payable_line.mapped('amount_residual'))
#             else:
#                 rec.residual_amount = 0.0

#             # Update state dynamically
#             if rec.state in ['confirmed', 'partial', 'paid']:
#                 if rec.residual_amount == 0 and rec.settlement_move_id:
#                     rec.state = 'paid'
#                 elif rec.residual_amount < rec.net_amount:
#                     rec.state = 'partial'
#                 else:
#                     rec.state = 'confirmed'
    
    


# # from odoo import models, fields, api, _
# # from odoo.exceptions import UserError

# # # ============================
# # # Owner Statement
# # # ============================
# # class PropertyOwnerStatement(models.Model):
# #     _name = 'property.owner.statement'
# #     _description = 'Owner Statement'
# #     _inherit = ['mail.thread', 'mail.activity.mixin']
# #     _order = 'date desc'

# #     owner_id = fields.Many2one(
# #         'res.partner',
# #         string='Owner',
# #         required=True,
# #         tracking=True
# #     )

# #     contract_id = fields.Many2one(
# #         'property.contract',
# #         string='Contract',
# #         tracking=True
# #     )

# #     invoice_id = fields.Many2one(
# #         'account.move',
# #         string='Tenant Invoice',
# #         required=True,
# #         domain="[('move_type','=','out_invoice'),('state','=','posted')]",
# #         tracking=True
# #     )

# #     date = fields.Date(
# #         default=fields.Date.context_today,
# #         tracking=True
# #     )

# #     currency_id = fields.Many2one(
# #         'res.currency',
# #         default=lambda self: self.env.company.currency_id
# #     )

# #     gross_amount = fields.Monetary(
# #         string="Gross Rent",
# #         readonly=True
# #     )

# #     commission_amount = fields.Monetary(
# #         string="Commission",
# #         readonly=True
# #     )

# #     vat_amount = fields.Monetary(
# #         string="VAT on Commission",
# #         readonly=True
# #     )

# #     net_amount = fields.Monetary(
# #         string="Net Payable to Owner",
# #         readonly=True
# #     )

# #     vendor_bill_id = fields.Many2one(
# #         'account.move',
# #         string="Vendor Bill",
# #         copy=False
# #     )

# #     state = fields.Selection([
# #         ('draft', 'Draft'),
# #         ('confirmed', 'Confirmed'),
# #         ('paid', 'Paid'),
# #     ], default='draft', tracking=True)

# #     payment_move_id = fields.Many2one(
# #     'account.move',
# #     string='Payment Entry',
# #     copy=False)



# #     def action_confirm(self):
# #         for rec in self:
# #             if rec.vendor_bill_id:
# #                 raise UserError(_("Vendor Bill already created."))

# #         owner_payable_account = rec.contract_id._get_setting_account(
# #             'property.owner_payable_account_id'
# #         )

# #         bill = self.env['account.move'].create({
# #             'move_type': 'in_invoice',
# #             'partner_id': rec.owner_id.id,
# #             'invoice_origin': rec.invoice_id.name,
# #             'invoice_line_ids': [(0, 0, {
# #                 'name': f'Owner Settlement - {rec.invoice_id.name}',
# #                 'quantity': 1,
# #                 'price_unit': rec.net_amount,
# #                 'account_id': owner_payable_account.id,
# #             })]
# #         })

# #         rec.vendor_bill_id = bill.id
# #         rec.state = 'confirmed'

#     # def action_check_paid(self):
# #         for rec in self:
# #             if rec.vendor_bill_id and rec.vendor_bill_id.payment_state == 'paid':
# #                 rec.state = 'paid'



