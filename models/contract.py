import logging
from dateutil.relativedelta import relativedelta
from odoo import models, fields, api, _
from datetime import date
from odoo.exceptions import ValidationError, UserError

_logger = logging.getLogger(__name__)

# -----------------------------
# Extend res.partner (owner fields)
# -----------------------------
class ResPartner(models.Model):
    _inherit = 'res.partner'

    # نسبة العمولة إن وجدت (تستخدم لحساب صافي المالك)
    commission = fields.Float(string='Commission %', default=0.0)


# -----------------------------
# Extend account.move (add contract/payment link)
# -----------------------------
class AccountMove(models.Model):
    _inherit = 'account.move'

    contract_id = fields.Many2one('property.contract', string='Related Contract', help="Linked contract (if this invoice comes from a contract).")
    owner_id = fields.Many2one('res.partner', string='Owner')
    payment_id = fields.Many2one('account.payment', string='Related Payment')
    installment_no = fields.Integer(string='Installment No', readonly=True)
    building_id = fields.Many2one('property.building', string='Building')
    unit_id = fields.Many2one('property.unit', string='Unit')
    tenant_id = fields.Many2one('res.partner', string='Tenant')
    period_from = fields.Date(string='Period From')
    period_to = fields.Date(string='Period To')
    owner_bill_id = fields.Many2one('account.move', string="Owner Bill", help="The vendor bill created for the owner from this invoice.")
    invoice_source_id = fields.Many2one('account.move', string="Source Invoice", help="The invoice based on which this bill was created.")
    owner_statement_id = fields.Many2one(
    'property.owner.statement',
    string='Owner Statement',
    copy=False)
    commission_invoice_id = fields.Many2one(
    'account.move',
    string='Commission Invoice',
    copy=False)


    def _create_owner_statement_and_commission(self):
        Statement = self.env['property.owner.statement']
        for move in self:
            contract = move.contract_id
            owner = move.owner_id
            
            rent_clearing = contract._get_setting_account('property.rent_clearing_account_id')
            rent_lines = move.invoice_line_ids.filtered(lambda l: l.account_id.id == rent_clearing.id)
            rent_gross_amount = sum(rent_lines.mapped('price_subtotal'))
            
            if rent_gross_amount <= 0:
                continue
            
            commission_percent = owner.commission or 0.0
            commission_amount = move.currency_id.round(rent_gross_amount * (commission_percent / 100.0))
            
            vat_tax = contract.vat_d
            vat_amount = 0.0
            total_deduction = 0.0
            clean_context = dict(self.env.context)
            clean_context.pop('skip_account_move_synchronization', None)
            safe_env = self.env['account.move'].with_context(clean_context)
            receivable_line = self.env['account.move.line']
            if commission_amount > 0:
                vat_amount = move.currency_id.round(commission_amount * 0.15)
                total_deduction = commission_amount + vat_amount
                # 🔥 المعادل الرياضي لحل مشكلة الضريبة الشاملة (Included Tax)
                invoice_price = commission_amount
                if vat_tax and vat_tax.price_include:
                    invoice_price = total_deduction
                commission_income_account = contract._get_setting_account('property.commission_account_id')
                
                tax_account_id = commission_income_account.id 
                tax_rep_id = False
                if vat_tax:
                    rep_lines = vat_tax.invoice_repartition_line_ids.filtered(lambda x: x.repartition_type == 'tax')
                    if rep_lines:
                        if rep_lines[0].account_id:
                            tax_account_id = rep_lines[0].account_id.id
                        tax_rep_id = rep_lines[0].id
                sale_journal = self.env['account.journal'].search([('type', '=', 'sale')], limit=1)
                receivable_account_id = owner.property_account_receivable_id.id
                if not receivable_account_id:
                    receivable_account_id = self.env['ir.property']._get('property_account_receivable_id', 'res.partner').id
                if not receivable_account_id:
                    raise UserError("لا يوجد حساب ذمم (Receivable) للشركة أو للمالك!")
                
                commission_invoice = safe_env.create({
                    'move_type': 'out_invoice',
                    'partner_id': owner.id,
                    'invoice_date': fields.Date.context_today(move),
                    'invoice_origin': f"عمولة من الفاتورة {move.name}",
                    'contract_id': contract.id,
                    'journal_id': sale_journal.id,
                    'currency_id': move.currency_id.id,
                    'line_ids': [
                        (0, 0, {
                            'name': f'عمولة الإدارة - الفاتورة {move.name}',
                            'account_id': commission_income_account.id,
                            'quantity': 1,
                            'price_unit': invoice_price, # هنا يتدخل المعادل الرياضي العبقري للحفاظ على شاشتك
                            'credit': commission_amount,
                            'debit': 0.0,
                            'display_type': 'product',
                            'currency_id': move.currency_id.id,
                            'tax_ids': [(6, 0, [vat_tax.id])] if vat_tax else False,
                        }),
                        (0, 0, {
                            'name': f'ضريبة القيمة المضافة لعمولة الإدارة',
                            'account_id': tax_account_id,
                            'credit': vat_amount,
                            'debit': 0.0,
                            'display_type': 'tax', 
                            'currency_id': move.currency_id.id,
                            'tax_line_id': vat_tax.id if vat_tax else False,
                            'tax_repartition_line_id': tax_rep_id,
                        }),
                        (0, 0, {
                            'name': f"إجمالي المستحق لعمولة الإدارة",
                            'account_id': receivable_account_id,
                            'credit': 0.0,
                            'debit': total_deduction,
                            'display_type': 'payment_term', 
                            'currency_id': move.currency_id.id,
                        })
                    ]
                })
                
                commission_invoice.action_post()
                move.commission_invoice_id = commission_invoice.id
                receivable_line = commission_invoice.line_ids.filtered(
                    lambda l: l.account_id.id == receivable_account_id and l.debit > 0
                )
            owner_payable_account = contract._get_setting_account('property.owner_payable_account_id')
            net_owner_amount = move.currency_id.round(rent_gross_amount - total_deduction)
            line_ids = [
                (0, 0, {
                    'name': 'تصفية إيجار المستأجر',
                    'account_id': rent_clearing.id,
                    'partner_id': move.partner_id.id, 
                    'debit': rent_gross_amount,
                    'credit': 0.0,
                    'currency_id': move.currency_id.id, 
                }),
                (0, 0, {
                    'name': 'صافي مستحقات المالك',
                    'account_id': owner_payable_account.id,
                    'partner_id': owner.id,
                    'debit': 0.0,
                    'credit': net_owner_amount,
                    'currency_id': move.currency_id.id, 
                }),
            ]
            if total_deduction > 0:
                fallback_account = receivable_line.account_id.id if receivable_line else commission_income_account.id
                line_ids.append((0, 0, {
                    'name': 'سداد وتسوية فاتورة العمولة',
                    'account_id': fallback_account,
                    'partner_id': owner.id,
                    'debit': 0.0,
                    'credit': total_deduction,
                    'currency_id': move.currency_id.id, 
                }))
            settlement_entry = safe_env.create({
                'move_type': 'entry',
                'date': fields.Date.context_today(move),
                'ref': f'تسوية مالك للفاتورة - {move.name}',
                'journal_id': move.journal_id.id,
                'currency_id': move.currency_id.id, 
                'line_ids': line_ids
            })
            settlement_entry.action_post()
            if total_deduction > 0 and receivable_line:
                settlement_credit_line = settlement_entry.line_ids.filtered(
                    lambda l: l.account_id == receivable_line.account_id and l.credit > 0 and l.partner_id.id == owner.id
                )
                if settlement_credit_line:
                    (receivable_line + settlement_credit_line).reconcile()
            statement = Statement.create({
                'owner_id': owner.id,
                'contract_id': contract.id,
                'invoice_id': move.id,
                'gross_amount': rent_gross_amount,
                'commission_amount': commission_amount,
                'vat_amount': vat_amount,
                'net_amount': net_owner_amount,
                'settlement_move_id': settlement_entry.id,
                'currency_id': move.currency_id.id, 
            })
            move.owner_statement_id = statement.id



class AccountPayment(models.Model):
    _inherit = 'account.payment'


# -----------------------------
# Building & Unit fields (accounting)
# -----------------------------
class PropertyBuilding(models.Model):
    _inherit = 'property.building'

    income_account_id = fields.Many2one('account.account', string='حساب الدخل')
    expense_account_id = fields.Many2one('account.account', string='حساب المصروف')
    vat_account_id = fields.Many2one('account.account', string='حساب الضريبة')
    owner_payable_account_id = fields.Many2one('account.account', string='حساب مستحقات المالك')


class PropertyUnit(models.Model):
    _inherit = 'property.unit'

    custom_accounting = fields.Boolean(string='تخصيص حسابات لهذه الوحدة', default=False)
    income_account_id = fields.Many2one('account.account', string='حساب الدخل (اختياري)')
    expense_account_id = fields.Many2one('account.account', string='حساب المصروف (اختياري)')
    vat_account_id = fields.Many2one('account.account', string='حساب الضريبة (اختياري)')
    owner_payable_account_id = fields.Many2one('account.account', string='حساب مستحقات المالك (اختياري)')


# -----------------------------
# Main: Property Contract
# -----------------------------
class PropertyContract(models.Model):
    _name = 'property.contract'
    _description = 'Property Rental Contract'
    _rec_name = 'name'
    _inherit = ['mail.thread', 'mail.activity.mixin']

    # ======== FIELDS ========
    name = fields.Char(string='Contract Reference', required=True, copy=False, default='New', tracking=True)
    tenant_id = fields.Many2one('res.partner', string='Tenant', required=True, tracking=True, domain="[('partner_type', '=', 'tenant')]")
    owner_id = fields.Many2one('res.partner', string='Owner', required=True, tracking=True, domain="[('partner_type', '=', 'owner')]")
    building_id = fields.Many2one('property.building', string='Building', required=True, tracking=True)
    unit_id = fields.Many2one('property.unit', string='Unit', domain="[('state', '=', 'available')]", required=True, tracking=True)
    start_date = fields.Date(string='Start Date', required=True, tracking=True)
    end_date = fields.Date(string='End Date', required=True, tracking=True)
    rent_amount = fields.Monetary(string='Rent Amount', required=True, tracking=True)
    number_of_amount = fields.Integer(string='Number of Installments', required=True, default=1, tracking=True)
    state = fields.Selection([
        ('draft', 'Draft'),
        ('active', 'Active'),
        ('expired', 'Expired'),
        ('cancelled', 'Cancelled'),
        ('invoiced', 'Invoiced'),
    ], string='Status', default='draft', tracking=True)
    notes = fields.Html(string='Notes', tracking=True)
    commission_amount = fields.Float(string='Commission Amount', compute='_compute_financials', store=True, tracking=True)
    net_rent = fields.Float(string='Net Rent', compute='_compute_financials', store=True, tracking=True)
    vat_amount = fields.Float(string='VAT Amount', compute='_compute_financials', store=True, tracking=True)
    owner_net_income = fields.Float(string='Owner Net Income', compute='_compute_financials', store=True, tracking=True)
    invoice_ids = fields.One2many('account.move', 'contract_id', string='Invoices', readonly=True, tracking=True, domain="[('move_type','=','out_invoice')]")
    insurance_amount = fields.Monetary(string='Insurance Amount', tracking=True , required=True)
    water_amount = fields.Monetary(string='Water Amount', tracking=True)
    include_water = fields.Boolean(string='Included Water', default=False, tracking=True)
    # owner_bill_ids = fields.One2many('account.move', 'contract_id', string="Owner Bills", Store=True, domain=[('move_type', '=', 'in_invoice')])
    vat_d = fields.Many2one('account.tax', string='VAT',
        domain=[
            ('type_tax_use', '=', 'sale'),
            ('amount_type', '=', 'percent'),
            ('amount', '=', 15),
        ],
        help="ضريبة القيمة المضافة 15% - تُستخدم في حسابات العمولة والضريبة العامة للعقد.")
    cancel_reason = fields.Text(string='سبب الإلغاء الفعلي', readonly=True, tracking=True)
    reserve_id = fields.Many2one('property.reserve', string='Related Reservation', copy=False)
    currency_id = fields.Many2one('res.currency', string='العملة', default=lambda self: self.env.company.currency_id, readonly=True)

    paid_duration_text = fields.Char(
        string='الفترة المغطاة بالدفع', 
        compute='_compute_paid_duration', 
        store=False,
        help='يوضح الفترة الزمنية التي يغطيها إجمالي المبالغ المسددة.'
    )
    paid_until_date = fields.Date(
        string='مدفوع حتى تاريخ',
        compute='_compute_paid_duration',
        store=False,
        help='تاريخ نهاية التغطية الإيجارية بناءً على المبالغ المسددة.'
    )
    total_paid_amount = fields.Float(
        string='إجمالي المسدد للإيجار',
        compute='_compute_paid_duration',
        store=False,
    )


    # ======== دورة حياة العقد (Lifecycle Fields) ========
    is_expiring_soon = fields.Boolean(
        string="Expiring Soon", 
        compute="_compute_is_expiring_soon", 
        store=False,
        help="هل تبقى 30 يوماً أو أقل على الانتهاء؟"
    )
    previous_contract_id = fields.Many2one(
        'property.contract', 
        string='تم تجديده من العقد', 
        readonly=True, 
        copy=False
    )

    @api.depends('end_date', 'state')
    def _compute_is_expiring_soon(self):
        today = fields.Date.context_today(self)
        warning_date = today + relativedelta(days=30)
        for rec in self:
            if rec.state == 'active' and rec.end_date and today <= rec.end_date <= warning_date:
                rec.is_expiring_soon = True
            else:
                rec.is_expiring_soon = False

    @api.depends('invoice_ids.payment_state', 'invoice_ids.amount_residual', 'invoice_ids.amount_total', 'start_date')
    def _compute_paid_duration(self):
        for rec in self:
            total_paid = 0.0
            total_covered_days = 0.0
            
            # فلترة فواتير الإيجار المعتمدة فقط (استبعاد فاتورة التأمين وغيرها)
            rent_invoices = rec.invoice_ids.filtered(lambda inv: inv.installment_no > 0 and inv.state == 'posted' and inv.move_type == 'out_invoice')
            
            for inv in rent_invoices:
                # المبلغ المسدد من هذه الفاتورة = الإجمالي - المتبقي
                paid_amount = inv.amount_total - inv.amount_residual
                total_paid += paid_amount
                
                if inv.amount_total > 0 and inv.period_from and inv.period_to:
                    # نسبة السداد في هذه الفاتورة
                    paid_ratio = paid_amount / inv.amount_total
                    
                    # عدد أيام الفترة التي تغطيها هذه الفاتورة
                    invoice_days = (inv.period_to - inv.period_from).days + 1
                    
                    # الأيام المغطاة من هذه الفاتورة
                    total_covered_days += (invoice_days * paid_ratio)
            
            rec.total_paid_amount = total_paid
            
            if total_covered_days > 0 and rec.start_date:
                # تحديد التاريخ النهائي المغطى
                # يتم خصم 1 لأن بداية التغطية تبدأ من نفس اليوم
                paid_until = rec.start_date + relativedelta(days=int(total_covered_days) - 1)
                rec.paid_until_date = paid_until
                
                # تحويل الأيام المغطاة إلى أشهر وأيام للنص
                months = int(total_covered_days // 30)
                days = int(total_covered_days % 30)
                
                text_parts = []
                if months > 0:
                    text_parts.append(f"{months} شهر")
                if days > 0:
                    text_parts.append(f"{days} يوم")
                    
                rec.paid_duration_text = " و ".join(text_parts) if text_parts else "أقل من يوم"
            else:
                rec.paid_until_date = False
                rec.paid_duration_text = "لم يتم سداد دفعات"

    # ======== دالة المهمة المجدولة (Cron Job) ========
    @api.model
    def _cron_check_contract_expiration(self):
        """ تعمل يومياً آلياً لتفقد العقود الموشكة على الانتهاء والمنتهية """
        today = fields.Date.context_today(self)
        warning_date = today + relativedelta(days=30)

        # 1. إيقاف العقود التي انتهى تاريخها
        expired_contracts = self.search([('state', '=', 'active'), ('end_date', '<=', today)])
        for rec in expired_contracts:
            rec.action_expire()
            rec.message_post(body="🔴 [نظام الأتمتة]: تم تحويل حالة العقد إلى (منتهي) وإتاحة الوحدة للإيجار بسبب انتهاء المدة الزمنية.")

        # 2. إرسال تنبيهات (To-Do) للعقود التي قاربت على الانتهاء (أقل من 30 يوماً)
        expiring_contracts = self.search([
            ('state', '=', 'active'), 
            ('end_date', '<=', warning_date),
            ('end_date', '>', today)
        ])
        for rec in expiring_contracts:
            # نتحقق حتى لا يتم إنشاء مهمة مكررة كل يوم لنفس العقد
            existing_activity = self.env['mail.activity'].search([
                ('res_model', '=', 'property.contract'),
                ('res_id', '=', rec.id),
                ('summary', '=', 'تجديد العقد')
            ])
            if not existing_activity:
                rec.activity_schedule(
                    'mail.mail_activity_data_todo',
                    summary='تجديد العقد',
                    note='⚠️ هذا العقد ينتهي خلال أقل من 30 يوماً، يرجى التواصل مع المستأجر لسؤاله عن رغبته في التجديد.',
                    user_id=rec.create_uid.id or self.env.user.id
                )

    # ======== دالة زر (تجديد العقد) ========
    def action_renew_contract(self):
        self.ensure_one()
        today = fields.Date.context_today(self)
        new_end_date = today + relativedelta(years=1)
        
        # إنشاء نسخة من العقد تبدأ من تاريخ اليوم ولمدة سنة كاملة
        new_contract = self.copy({
            'name': f'تجديد - {self.name}',
            'state': 'draft',
            'start_date': today,
            'end_date': new_end_date,
            'previous_contract_id': self.id,
            'invoice_ids': False,
            # الفواتير ومبالغها ستكون تابعة للعقد الجديد، العقد القديم يظل كأرشيف
        })
        
        # إذا قمنا بتجديد عقد وهو لا يزال نشطاً، ننهي القديم
        if self.state == 'active':
            self.action_expire()
            
        self.message_post(body=f"✅ تم إنشاء عقد تجديد بنجاح: {new_contract.name}")
        
        return {
            'name': 'العقد المجدد',
            'view_mode': 'form',
            'res_model': 'property.contract',
            'res_id': new_contract.id,
            'type': 'ir.actions.act_window',
        }


    @api.constrains('unit_id', 'state', 'start_date', 'end_date')
    def _check_double_renting(self):
        """ درع الحماية الأقوى لمنع تأجير الوحدة مرتين """
        for rec in self:
            # نتحقق فقط إذا كان العقد سيصبح "نشط"
            if rec.state == 'active' and rec.unit_id and rec.start_date and rec.end_date:
                # نبحث عن أي عقود أخرى (نشطة) لنفس الوحدة تتقاطع في التواريخ
                domain = [
                    ('id', '!=', rec.id),
                    ('unit_id', '=', rec.unit_id.id),
                    ('state', '=', 'active'),
                    ('start_date', '<=', rec.end_date),  # تاريخ بداية العقد الآخر يقع قبل أو مع نهاية عقدنا
                    ('end_date', '>=', rec.start_date),  # تاريخ نهاية العقد الآخر يقع بعد أو مع بداية عقدنا
                ]
                overlapping_contracts = self.search(domain)
                if overlapping_contracts:
                    raise ValidationError(
                        f"🚨 كارثة تشغيلية تم إحباطها!\n"
                        f"الوحدة ({rec.unit_id.name}) مأخوذة بالفعل ومؤجرة في هذه الفترة عبر العقد ({overlapping_contracts[0].name}).\n"
                        f"لا يُسمح بتأجير نفس الوحدة مرتين لتجنب تداخل الحسابات والمستأجرين."
                    )
                
    @api.constrains('start_date', 'end_date')
    def _check_contract_dates(self):
        today = fields.Date.context_today(self)
        
        for rec in self:
            if rec.start_date and rec.end_date:
                if rec.end_date < rec.start_date:
                    raise ValidationError("❌ تاريخ انتهاء العقد لا يمكن أن يكون قبل تاريخ البدء !")
                    
                if rec.end_date < today:
                    raise ValidationError("❌  تاريخ انتهاء العقد لا يمكن أن يكون في الماضي !")




    # ======== COMPUTE ========
    @api.depends('rent_amount', 'owner_id')
    def _compute_financials(self):
        VAT_PERCENTAGE = 15.0
        for rec in self:
            owner_comm_perc = rec.owner_id.commission if rec.owner_id else 0.0
            rec.commission_amount = rec.rent_amount * owner_comm_perc / 100.0 if owner_comm_perc else 0.0
            rec.vat_amount = rec.commission_amount * VAT_PERCENTAGE / 100.0
            rec.net_rent = rec.rent_amount - rec.commission_amount
            rec.owner_net_income = rec.net_rent - rec.vat_amount

    # ======== ONCHANGE ========
    def action_set_draft(self):
        for rec in self:
            if rec.state != 'draft':
                rec.write({'state': 'draft'})



        # ======== ONCHANGE ========
    # 1. عند اختيار المبنى، يجلب المالك تلقائياً (ويمسح الوحدة القديمة ليجهزك لاختيار وحدة جديدة)
    @api.onchange('building_id')
    def _onchange_building_id(self):
        for rec in self:
            if rec.building_id:
                rec.owner_id = rec.building_id.owner_id
                # تفريغ الوحدة لو كانت القديمة لا تتبع المبنى الجديد
                if rec.unit_id and rec.unit_id.building_id != rec.building_id:
                    rec.unit_id = False

    # 2. عند اختيار الوحدة، يجلب المبنى والمالك والسعر تلقائياً
    @api.onchange('unit_id')
    def _onchange_unit_id(self):
        for rec in self:
            if rec.unit_id:
                rec.building_id = rec.unit_id.building_id
                rec.owner_id = rec.unit_id.building_id.owner_id
                rec.rent_amount = rec.unit_id.rent_price
    
     # 3. تحديث سعر الوحدة تلقائياً من العقد (عند الإنشاء 최초)
    @api.model
    def create(self, vals):
        if vals.get('tenant_id'):
            tenant = self.env['res.partner'].browse(vals['tenant_id'])
            vals['name'] = f'Contract - {tenant.name} - {date.today().year}'
        
        contract = super(PropertyContract, self).create(vals)
        # 🔗 السحر: نقل السعر للوحدة فور الحفظ
        if contract.unit_id and contract.rent_amount:
            contract.unit_id.rent_price = contract.rent_amount
        return contract
    
    # 4. تحديث السعر تلقائياً إذا قمت بتعديل العقد لاحقاً
    @api.model
    def create(self, vals):
        if vals.get('tenant_id'):
            tenant = self.env['res.partner'].browse(vals['tenant_id'])
            from datetime import date
            vals['name'] = f'Contract - {tenant.name} - {date.today().year}'
        
        contract = super(PropertyContract, self).create(vals)
        
        # التحديث الإجباري للوحدة عند إنشاء العقد
        if contract.unit_id and contract.rent_amount:
            contract.unit_id.sudo().write({'rent_price': contract.rent_amount})
            
        return contract

    def write(self, vals):
        res = super(PropertyContract, self).write(vals)
        
        # التحديث المطلق: نسخ السعر للوحدة في كل مرة يتم فيها حفظ العقد
        for rec in self:
            if rec.unit_id and rec.rent_amount:
                rec.unit_id.sudo().write({'rent_price': rec.rent_amount})
                
        return res



    @api.onchange('start_date')
    def _onchange_start_date(self):
        for rec in self:
            if rec.start_date:
                rec.end_date = rec.start_date + relativedelta(years=1)

    @api.onchange('include_water')
    def _onchange_include_water(self):
        for rec in self:
            if rec.include_water:
                rec.water_amount = 0.0

    # ======== CREATE ========
    @api.model
    def create(self, vals):
        if vals.get('tenant_id'):
            tenant = self.env['res.partner'].browse(vals['tenant_id'])
            vals['name'] = f'Contract - {tenant.name} - {date.today().year}'
        return super(PropertyContract, self).create(vals)


        # ======== BUTTON VISIBILITY ========

    show_activate_btn = fields.Boolean(compute='_compute_show_buttons')
    show_expire_btn = fields.Boolean(compute='_compute_show_buttons')
    show_cancel_btn = fields.Boolean(compute='_compute_show_buttons')

    @api.depends('state')
    def _compute_show_buttons(self):
        for rec in self:
            rec.show_activate_btn = rec.state == 'draft'
            rec.show_expire_btn = rec.state == 'active'
            rec.show_cancel_btn = rec.state not in ['cancelled']

    @api.constrains('rent_amount', 'insurance_amount')
    def _check_logical_numbers(self):
        for rec in self:
            if rec.rent_amount <= 0:
                raise ValidationError("❌ عذراً , الرجاء ادخال قيمة الايجار !")
            
            if rec.insurance_amount <= 0:
                raise ValidationError("❌ عذراً , الرجاء إدخال قيمة التأمين !")




        # return created
    # ======== INVOICE CREATION (installments) ========
    def create_installment_invoices(self):
        """Create tenant invoices (out_invoice) split by installments, 
        and create a separate invoice for insurance."""
        self.ensure_one()

        AccountMove = self.env['account.move']

        rent_account = self._get_setting_account('property.rent_clearing_account_id')
        insurance_account = self._get_setting_account('property.insurance_account_id')
        water_account = self._get_setting_account('property.water_account_id')

        if self.start_date and self.end_date:
            total_months = (self.end_date.year - self.start_date.year) * 12 + (
                        self.end_date.month - self.start_date.month)
            total_months = max(1, total_months)
        else:
            total_months = 12

        installment_amount = round(self.rent_amount / max(self.number_of_amount, 1), 2)
        water_share = 0.0 if self.include_water else round(self.water_amount / max(self.number_of_amount, 1), 2)
        months_interval = max(1, total_months // max(self.number_of_amount, 1))
        current_date = self.start_date or fields.Date.context_today(self)

        created = self.env['account.move']
        
        # 🔥 الإضافة السحرية: جلب مركز التكلفة بشكل آمن ووضعه في متغير
        analytic_dict = {str(self.unit_id.analytic_account_id.id): 100} if self.unit_id and self.unit_id.analytic_account_id else False

        # ==========================================
        # 🔥 1. إنشاء فاتورة التأمين بشكل منفصل أولاً
        # ==========================================
        if self.insurance_amount and self.insurance_amount > 0:
            insurance_invoice_vals = {
                'move_type': 'out_invoice',
                'partner_id': self.tenant_id.id,
                'tenant_id': self.tenant_id.id,
                'owner_id': self.owner_id.id if self.owner_id else False,
                'building_id': self.building_id.id if self.building_id else False,
                'unit_id': self.unit_id.id if self.unit_id else False,
                'invoice_date': current_date,
                'invoice_origin': f"{self.name} - تأمين مسترد",
                'contract_id': self.id,
                'period_from': current_date,
                'period_to': self.end_date,
                'invoice_line_ids': [
                    (0, 0, {
                        'name': f'مبلغ التأمين - {self.name}',
                        'quantity': 1,
                        'price_unit': self.insurance_amount,
                        'account_id': insurance_account.id,
                        'analytic_distribution': analytic_dict, # ✅ تطبيق مركز التكلفة على التأمين
                    })
                ],
            }
            insurance_invoice = AccountMove.create(insurance_invoice_vals)
            try:
                insurance_invoice.action_post()
            except Exception:
                # استخدمنا _logger كما في كودك الأصلي
                _logger.warning("Could not post insurance invoice (left draft).")
            created |= insurance_invoice

        # ==========================================
        # 🔥 2. إنشاء فواتير الدفعات (الإيجار والمياه)
        # ==========================================
        
        # 🏢 التحقق إذا كانت الوحدة تجارية لتطبيق ضريبة القيمة المضافة (غير شاملة السعر)
        is_commercial_unit = self.unit_id.commercial_unit if self.unit_id else False
        commercial_vat_tax = False
        if is_commercial_unit:
            # نبحث تحديداً عن ضريبة 15% غير شاملة السعر (price_include=False) للوحدات التجارية فقط
            # هذا مستقل تماماً عن حقل vat_d المستخدم للعمولة وحسابات المالك
            commercial_vat_tax = self.env['account.tax'].search([
                ('type_tax_use', '=', 'sale'),
                ('amount_type', '=', 'percent'),
                ('amount', '=', 15),
                ('price_include', '=', True),
                ('company_id', '=', self.env.company.id),
            ], limit=1)
            if not commercial_vat_tax:
                _logger.warning(
                    "الوحدة (%s) تجارية ولكن لا توجد ضريبة 15%% شاملة السعر (price_include=True) "
                    "في النظام. يرجى إنشاء ضريبة مبيعات 15%% بخيار (السعر يشمل الضريبة).",
                    self.unit_id.name
                )

        for i in range(self.number_of_amount):
            period_start = current_date
            next_period = current_date + relativedelta(months=months_interval)
            period_end = next_period - relativedelta(days=1)

            # Lines for tenant invoice
            rent_line = {
                'name': f'Installment {i + 1} - {self.name}',
                'quantity': 1,
                'price_unit': installment_amount,
                'account_id': rent_account.id,
                'analytic_distribution': analytic_dict, # ✅ تطبيق مركز التكلفة على الإيجار        
            }
            
            # 🏢 تطبيق ضريبة القيمة المضافة (غير شاملة) على الوحدات التجارية فقط
            # هذا مستقل عن vat_d الخاص بحسابات العمولة والمالك
            if is_commercial_unit and commercial_vat_tax:
                rent_line['tax_ids'] = [(6, 0, [commercial_vat_tax.id])]
            
            lines = [(0, 0, rent_line)]
            
            # water share (if applicable)
            if water_share > 0:
                lines.append((0, 0, {
                    'name': f'Water - {self.name}',
                    'quantity': 1,
                    'price_unit': water_share,
                    'account_id': water_account.id,
                    'analytic_distribution': analytic_dict, # ✅ وتطبيقه على رسوم المياه
                }))

            # create tenant invoice
            invoice_vals = {
                'move_type': 'out_invoice',
                'partner_id': self.tenant_id.id,
                'tenant_id': self.tenant_id.id,
                'owner_id': self.owner_id.id if self.owner_id else False,
                'building_id': self.building_id.id if self.building_id else False,
                'unit_id': self.unit_id.id if self.unit_id else False,
                'invoice_date': period_start,
                'invoice_origin': self.name,
                'contract_id': self.id,
                'installment_no': i + 1,
                'period_from': period_start,
                'period_to': period_end,
                'invoice_line_ids': lines,
            }

            tenant_invoice = AccountMove.create(invoice_vals)
            try:
                tenant_invoice.action_post()
            except Exception:
                _logger.warning("Could not post tenant invoice %s (left draft).", tenant_invoice.name)
            created |= tenant_invoice
            current_date = next_period

        return created


    # helper
    def _get_setting_account(self, key):
        param = self.env['ir.config_parameter'].sudo().get_param(key)
        if not param:
            raise UserError(f"⚠️ لم يتم تعريف الحساب في الإعدادات: {key}")
        return self.env['account.account'].browse(int(param))
    
    # ======== ACTIONS ========
    def action_activate_contract(self):
        for rec in self:
            # إضافة سد منيع للتأكد أن الوحدة ليست مؤجرة قبل أن يتم التفعيل
            if rec.unit_id.state == 'rented':
                raise ValidationError(f"❌ لا يمكنك تفعيل العقد! الوحدة ({rec.unit_id.name}) مؤجرة حالياً لمستأجر آخر.")
            
            if not rec.tenant_id or not rec.unit_id or not rec.start_date or not rec.end_date:
                raise UserError("Please set Tenant, Unit, Start Date and End Date before activating.")
            if rec.number_of_amount <= 0:
                raise UserError("Number of Installments must be greater than 0.")
            
            rec.state = 'active'
            if rec.unit_id:
                rec.unit_id.state = 'rented'
            
            # إنشاء الفواتير (تتضمن التأمين ثم الدفعات)
            created_invoices = rec.create_installment_invoices()

            # compute display fields
            VAT_PERCENTAGE = 15.0
            owner_comm_perc = rec.owner_id.commission if rec.owner_id else 0.0
            rec.commission_amount = rec.rent_amount * owner_comm_perc / 100.0 if owner_comm_perc else 0.0
            rec.vat_amount = rec.commission_amount * VAT_PERCENTAGE / 100.0
            rec.net_rent = rec.rent_amount - rec.commission_amount
            rec.owner_net_income = rec.net_rent - rec.vat_amount
            
            rec.message_post(body=f'✅ تم تفعيل العقد وإنشاء {len(created_invoices)} فاتورة بنجاح (شاملة فاتورة التأمين).')

    def action_expire(self):
        for rec in self:
            rec.state = 'expired'
            if rec.unit_id:
                rec.unit_id.state = 'available'

    def action_cancel(self):
        self.ensure_one()
        return {
            'name': 'معالج إلغاء وتصفية العقد',
            'type': 'ir.actions.act_window',
            'res_model': 'property.contract.cancel.wizard',
            'view_mode': 'form',
            'target': 'new',  # ستفتح كنافذة منبثقة صغيرة ذكية Pop-up
            'context': {'default_contract_id': self.id}
        }


    def unlink(self):
        for rec in self:
            if rec.unit_id and rec.state == 'active':
                rec.unit_id.state = 'available'
        return super(PropertyContract, self).unlink()
    
        # ================= الأزرار الذكية للفواتير =================
    def action_view_tenant_invoices(self):
        """ زر لعرض فواتير المستأجر فقط للإيجار """
        self.ensure_one()
        return {
            'name': 'فواتير المستأجر',
            'type': 'ir.actions.act_window',
            'res_model': 'account.move',
            'view_mode': 'list,form',
            # جلب الفواتير المرتبطة بهذا العقد وبالمستأجر فقط
            'domain': [('contract_id', '=', self.id), ('partner_id', '=', self.tenant_id.id)],
            'context': {
                'default_contract_id': self.id,
                'default_partner_id': self.tenant_id.id,
                'default_move_type': 'out_invoice'
            },
        }

    def action_view_owner_invoices(self):
        """ زر لعرض فواتير الضرائب، العمولة، ومسيرات المالك """
        self.ensure_one()
        return {
            'name': 'الضرائب وفواتير المالك',
            'type': 'ir.actions.act_window',
            'res_model': 'account.move',
            'view_mode': 'list,form',
            # جلب الفواتير المرتبطة بهذا العقد ولكن للمالك فقط
            'domain': [('contract_id', '=', self.id), ('partner_id', '=', self.owner_id.id)],
            'context': {
                'default_contract_id': self.id,
                'default_partner_id': self.owner_id.id,
            },
        }

    


