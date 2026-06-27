from odoo import models, fields, api, _
from odoo.exceptions import UserError
from odoo.exceptions import ValidationError, UserError

class PropertyReserve(models.Model):
    _name = 'property.reserve'
    _description = 'Property Reserve'
    _inherit = ['mail.thread', 'mail.activity.mixin']
    _rec_name = 'name'

    name = fields.Char(string='Reserve Reference', required=True, copy=False, default='New', tracking=True)
    tenant_id = fields.Many2one('res.partner', string='Tenant', required=True, tracking=True , domain="[('partner_type', '=', 'tenant')]")
    tenant_image = fields.Image(related='tenant_id.image_1920', string="صورة العميل")
    
    owner_id = fields.Many2one('res.partner', string='Owner', required=True, tracking=True, domain="[('partner_type', '=', 'owner')]")
    building_id = fields.Many2one('property.building', string='Building', required=True, tracking=True)
    unit_id = fields.Many2one('property.unit', string='Unit', required=True) 
    
    start_date = fields.Date(string='Start Date', required=True, default=fields.Date.context_today, tracking=True)
    end_date = fields.Date(string='End Date', required=True, tracking=True)
    booking_fees = fields.Monetary(string='Booking Fees', required=True, tracking=True)
    
    state = fields.Selection([
        ('draft', 'Draft'),
        ('reserved', 'Reserved'),
        ('cancelled', 'Cancelled'),
        ('rented', 'Rented'),
    ], string='Status', default='draft', tracking=True)
    
    is_contract_created = fields.Boolean(string="Contract Created", compute='_compute_is_contract_created', store=True)
    invoice_id = fields.Many2one('account.move', string='Invoice', readonly=True, tracking=True)
    notes = fields.Html(string='Notes')
    contract_ids = fields.One2many('property.contract', 'reserve_id', string='Contracts')
    contract_count = fields.Integer(compute='_compute_contract_count')
    currency_id = fields.Many2one('res.currency', string='العملة', default=lambda self: self.env.company.currency_id, readonly=True)


    @api.depends('contract_ids')
    def _compute_contract_count(self):
        for rec in self:
            rec.contract_count = len(rec.contract_ids)

    @api.depends('contract_ids')
    def _compute_is_contract_created(self):
        for rec in self:
            # إذا كان عدد العقود المحفوظة أكبر من صفر ستكون النتيجة True، وإلا False
            rec.is_contract_created = len(rec.contract_ids) > 0

    @api.constrains('start_date', 'end_date')
    def _check_reservation_dates(self):
        # نجلب تاريخ اليوم حسب المنطقة الزمنية للمستخدم
        today = fields.Date.context_today(self) 
        
        for rec in self:
            if rec.start_date and rec.end_date:
                # 1. التأكد أن تاريخ الانتهاء ليس قبل تاريخ البدء
                if rec.end_date < rec.start_date:
                    raise ValidationError("❌ تاريخ انتهاء الحجز لا يمكن أن يكون قبل تاريخ البدء !")
                
                # 2. التأكد أن تاريخ الانتهاء ليس في الماضي
                if rec.end_date < today:
                    raise ValidationError("❌   تاريخ انتهاء الحجز لا يمكن أن يكون في الماضي!")



    def action_view_contract(self):
        """ الدالة الخاصة بالزر الذكي لفتح العقد من شاشة الحجز """
        self.ensure_one()
        
        # 1. تجهيز الأكشن الأساسي
        action = {
            'name': 'عقد الإيجار',
            'type': 'ir.actions.act_window',
            'res_model': 'property.contract',
            'domain': [('reserve_id', '=', self.id)],
            'context': {
                'create': False, # منع إنشاء عقد من القائمة
            },
        }
        
        # 2. فحص عدد العقود لتحديد طريقة العرض
        if self.contract_count == 1:
            action.update({
                'view_mode': 'form',
                'res_id': self.contract_ids[0].id,
            })
        else:
            action.update({'view_mode': 'list,form'})
            
        return action

    

    # ============ الترابط التلقائي للحقول ============
    # ⚠️ تم مسح جميع أكواد إرجاع الدومين من هنا لأنها لا تتوافق بكفاءة مع أودو 18
    # ونقلنا الذكاء بالكامل إلى ملف الـ XML
    
    @api.onchange('building_id')
    def _onchange_building_id(self):
        for rec in self:
            if rec.building_id:
                rec.owner_id = rec.building_id.owner_id

    @api.onchange('unit_id')
    def _onchange_unit_id(self):
        for rec in self:
            if rec.unit_id:
                rec.building_id = rec.unit_id.building_id
                rec.owner_id = rec.unit_id.building_id.owner_id

    @api.constrains('booking_fees')
    def _check_logical_numbers(self):
        for rec in self:
            if rec.booking_fees <= 0:
                raise ValidationError("❌ خطأ غير منطقي: رسوم السعي يجب أن يكون أكبر من صفر!")
       

    # ============ الإجراءات (Actions) ============
    def action_confirm(self):
        for rec in self:
            if rec.state == 'reserved':
                raise UserError("تم تأكيد هذا الحجز بالفعل.")
            if not rec.unit_id:
                raise UserError("يرجى اختيار الوحدة أولاً.")
            if rec.booking_fees <= 0:
                raise UserError("يرجى إدخال رسوم الحجز قبل التأكيد.")

            # 🛡️ درع الحماية القوي: نمنع تأكيد الحجز إذا تم تأجير الوحدة أو حجزها من مكان آخر
            if rec.unit_id.state != 'available':
                raise ValidationError(
                    f"❌ عذراً، لا يمكنك تأكيد هذا الحجز!\n"
                    f"لقد تم أخذ هذه الوحدة ({rec.unit_id.name}) بواسطة شخص آخر بينما كان حجزك في حالة المسودة (حالتها الحالية: {rec.unit_id.state})."
                )

            rec.unit_id.write({'state': 'reserved'})
            rec.state = 'reserved'

            income_acc_id = self.env['ir.config_parameter'].sudo().get_param('property.reservation_income_account_id')
            if not income_acc_id:
                raise UserError("⚠️ يرجى تحديد 'حساب إيرادات الحجوزات' في إعدادات النظام.")

            partner = rec.tenant_id
            tax = self.env['account.tax'].search([('type_tax_use', '=', 'sale')], limit=1)
            analytic_dict = {str(rec.unit_id.analytic_account_id.id): 100} if rec.unit_id and rec.unit_id.analytic_account_id else False

            line_vals = {
                'name': f'رسوم حجز الوحدة {rec.unit_id.name}',
                'quantity': 1,
                'price_unit': rec.booking_fees,
                'account_id': int(income_acc_id),
                'tax_ids': [(6, 0, [tax.id])] if tax else False,
            }
            if analytic_dict:
                line_vals['analytic_distribution'] = analytic_dict

            invoice_vals = {
                'move_type': 'out_invoice',
                'partner_id': partner.id,
                'invoice_origin': rec.name,
                'invoice_date': fields.Date.context_today(self),
                'invoice_line_ids': [(0, 0, line_vals)],
            }
            
            if hasattr(rec.building_id, 'operating_unit_id') and rec.building_id.operating_unit_id:
                invoice_vals['operating_unit_id'] = rec.building_id.operating_unit_id.id

            invoice = self.env['account.move'].with_context(dynamic_check=True).create(invoice_vals)
            invoice.action_post()
            rec.invoice_id = invoice.id


    def action_create_contract(self):
        self.ensure_one()
        
        # حماية إضافية
        if self.unit_id.state == 'rented':
            raise ValidationError(f"❌ لا يمكنك إنشاء عقد إيجار من هذا الحجز لأن الوحدة ({self.unit_id.name}) تم تأجيرها بالفعل لشخص آخر!")
            
        # self.is_contract_created = True
        return {
            'type': 'ir.actions.act_window',
            'name': 'Create Rental Contract',
            'res_model': 'property.contract',
            'view_mode': 'form',
            'target': 'current',
            'context': {
                'default_tenant_id': self.tenant_id.id,
                'default_owner_id': self.owner_id.id,
                'default_building_id': self.building_id.id,
                'default_unit_id': self.unit_id.id,
                'default_start_date': self.start_date,
                'default_reserve_id': self.id, # 🔗 هنا يتم تمرير الربط السحري!
            }
        }



    def action_cancel(self):
        self.ensure_one()
        return {
            'name': 'معالج إلغاء الحجز',
            'type': 'ir.actions.act_window',
            'res_model': 'property.reserve.cancel.wizard',
            'view_mode': 'form',
            'target': 'new',
            'context': {'default_reserve_id': self.id}
        }

    def action_set_draft(self):
        for rec in self:
            rec.state = 'draft'
            if rec.unit_id and rec.unit_id.state == 'reserved':
                rec.unit_id.state = 'available'


    def action_view_invoice(self):
        self.ensure_one()
        # جلب الفاتورة الأصلية
        invoices = self.invoice_id
        # جلب أي إشعارات دائنة (Credit Notes) مرتبطة بهذه الفاتورة
        credit_notes = self.env['account.move'].search([('reversed_entry_id', '=', self.invoice_id.id)])
        # دمجهم معاً
        all_invoices = invoices | credit_notes
        
        action = {
            'name': 'فواتير الحجز',
            'type': 'ir.actions.act_window',
            'res_model': 'account.move',
            'context': {'create': False},
        }
        
        # إذا كانت فاتورة واحدة تفتح مباشرة، وإذا كانت أكثر من فاتورة تفتح في شكل قائمة (List)
        if len(all_invoices) == 1:
            action.update({
                'view_mode': 'form',
                'res_id': all_invoices.id,
            })
        else:
            action.update({
                'view_mode': 'list,form',
                'domain': [('id', 'in', all_invoices.ids)],
            })
        return action


    @api.model
    def create(self, vals):
        if vals.get('name', 'New') == 'New':
            vals['name'] = self.env['ir.sequence'].next_by_code('property.reserve') or 'New'
        return super(PropertyReserve, self).create(vals)

class PropertyReserveCancelWizard(models.TransientModel):
    _name = 'property.reserve.cancel.wizard'
    _description = 'Reserve Cancellation Wizard'

    reserve_id = fields.Many2one('property.reserve', required=True)
    cancel_reason = fields.Text(string='سبب الإلغاء', required=True)
    refund_type = fields.Selection([
        ('refund', 'استرداد المبلغ (إلغاء الفاتورة نهائياً)'),
        ('no_refund', 'عدم استرداد (مصادرة رسوم الحجز كمبيعات)')
    ], string='طريقة التعامل مع الفاتورة', default='refund', required=True)

    def action_confirm_cancel(self):
        self.ensure_one()
        reserve = self.reserve_id
        
        # 1. التعامل مع الفاتورة وحماية الضرائب
        if reserve.invoice_id:
            if self.refund_type == 'refund':
                if reserve.invoice_id.state == 'posted':
                    # إنشاء إشعار دائن (Credit Note) للفاتورة المُرحلة
                    reversal = self.env['account.move.reversal'].with_context(
                        active_model="account.move", 
                        active_ids=reserve.invoice_id.ids, 
                        dynamic_check=True
                    ).create({
                        'date': fields.Date.context_today(self),
                        'reason': self.cancel_reason,
                        'journal_id': reserve.invoice_id.journal_id.id,
                    })
                    reversal.reverse_moves()
                else:
                    # إذا كانت مسودة فقط، نلغيها بأمان
                    reserve.invoice_id.with_context(dynamic_check=True).button_cancel()

        # 2. تحرير الوحدة (التعديل الذكي هنا 🛡️)
        # لا نلمس حالة الوحدة أبداً إلا إذا كان الحجز نفسه في حالة "مؤكد/محجوز"
        # وحتى حينها، نتأكد أن الوحدة لا تزال "محجوزة" وليست مؤجرة قبل تحريرها
        if reserve.unit_id and reserve.state == 'reserved':
            if reserve.unit_id.state == 'reserved':
                reserve.unit_id.with_context(dynamic_check=True).write({'state': 'available'})
            
        # 3. إلغاء الحجز
        reserve.with_context(dynamic_check=True).write({
            'state': 'cancelled',
            'notes': f"{reserve.notes or ''}<br/><b>سبب الإلغاء:</b> {self.cancel_reason}"
        })
