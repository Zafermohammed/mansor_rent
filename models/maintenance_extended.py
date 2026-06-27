# -*- coding: utf-8 -*-
from odoo import models, fields, api, _
from odoo.exceptions import UserError
from datetime import date

class MaintenanceRequest(models.Model):
    _inherit = 'maintenance.request'

    # ======= الحقول الأساسية =======
    property_target = fields.Selection([('building', 'مبنى'), ('unit', 'وحدة')], string='الهدف', default='unit')
    building_id = fields.Many2one('property.building', string='المبنى')
    unit_id = fields.Many2one('property.unit', string='الوحدة')
    maint_type = fields.Selection([('corrective', 'تصحيحية'), ('comprehensive', 'شاملة')], string='نوع الصيانة', default='corrective')
    
    # ======= حقول التكاليف (تظهر لاحقاً) =======
    cost_responsibility = fields.Selection([('owner', 'المالك'), ('tenant', 'المستأجر'), ('both', 'الطرفين')], string='من يتحمل التكلفة؟', default='owner')
    owner_share = fields.Float(string='نسبة المالك %', default=50)
    tenant_share = fields.Float(string='نسبة المستأجر %', default=50)
    total_cost = fields.Float(string='التكلفة الكلية للعمل')
    invoice_ids = fields.Many2many('account.move', string='فواتير الصيانة', readonly=True)

    # ======= حقول خط سير العمل (Workflow) =======
    is_execution_started = fields.Boolean(string="تم بدء التنفيذ", default=False)
    is_maintenance_done = fields.Boolean(string="تم الإصلاح", default=False)
    done_repairs = fields.Text(string="الإصلاح الذي تم")
    receipt_attachments = fields.Many2many('ir.attachment', string="مرفقات وفواتير خارجية")
    previous_unit_state = fields.Char(string="الحالة السابقة للوحدة", readonly=True, help="تُحفظ تلقائياً عند بدء الصيانة الشاملة للرجوع إليها عند الإغلاق")

    # ======= ⏱️ حقول تتبع الزمن (الجديدة) =======
    date_execution_started = fields.Datetime("تاريخ بدء التنفيذ", readonly=True)
    date_execution_closed = fields.Datetime("تاريخ إغلاق الطلب", readonly=True)
    time_in_new = fields.Float(string="استغرق في (طلب جديد)", readonly=True)
    time_in_progress = fields.Float(string="استغرق في (قيد التنفيذ)", readonly=True)
    invoice_count = fields.Integer(compute='_compute_invoice_count', string='عدد الفواتير')

    @api.depends('invoice_ids')
    def _compute_invoice_count(self):
        for rec in self:
            rec.invoice_count = len(rec.invoice_ids)

    def action_view_maintenance_invoices(self):
        """ فتح فواتير الصيانة من الزر الذكي """
        self.ensure_one()
        return {
            'name': 'فواتير الصيانة',
            'view_mode': 'list,form',
            'res_model': 'account.move',
            'domain': [('id', 'in', self.invoice_ids.ids)],
            'type': 'ir.actions.act_window',
            'context': {'create': False, 'delete': False}
        }


    # ======= اللوجيك والعمليات =======
    @api.onchange('unit_id')
    def _onchange_unit_id(self):
        if self.unit_id:
            self.building_id = self.unit_id.building_id

    @api.onchange('property_target')
    def _onchange_property_target(self):
        """ عند اختيار المبنى كهدف، لا يوجد مستأجر → التكلفة على المالك فقط """
        if self.property_target == 'building':
            self.cost_responsibility = 'owner'
            self.unit_id = False

    @api.constrains('owner_share', 'tenant_share', 'cost_responsibility')
    def _check_shares(self):
        for rec in self:
            if rec.cost_responsibility == 'both':
                if (rec.owner_share + rec.tenant_share) != 100.0:
                    raise UserError("مجموع نسب المالك والمستأجر يجب أن يساوي 100%")

    def action_execute_maintenance(self):
        """ زر بدء التنفيذ، كشف الحقول، وتوثيق زمن المرحلة السابقة """
        for rec in self:
            rec.is_execution_started = True
            rec.date_execution_started = fields.Datetime.now()
            
            # ⏱️ حساب الزمن الذي قضاه الطلب وهو مرمي كـ (جديد) قبل البدء
            if rec.create_date:
                delta = rec.date_execution_started - rec.create_date
                rec.time_in_new = delta.total_seconds() / 3600.0 # تحويله لساعات
            if rec.maint_type == 'comprehensive' and rec.unit_id:
                # ✅ حفظ الحالة السابقة للوحدة قبل تغييرها للصيانة
                rec.previous_unit_state = rec.unit_id.state
                rec.unit_id.state = 'maintenance'
            
            stage = self.env['maintenance.stage'].search([('name', 'ilike', 'قيد التنفيذ')], limit=1)
            if not stage: stage = self.env['maintenance.stage'].search([('name', 'ilike', 'In Progress')], limit=1)
            if stage: rec.stage_id = stage.id
    def action_close_maintenance(self):
        """ إغلاق الطلب وتوثيق زمن التنفيذ كاملاً """
        for rec in self:
            if rec.total_cost > 0 and not rec.invoice_ids:
                raise UserError("لا يمكنك إغلاق الطلب! يجب إصدار فواتير التكاليف أولاً لضمان التسجيل المحاسبي.")
            if not rec.done_repairs:
                raise UserError("الرجاء كتابة (الإصلاح الذي تم) لتوثيق العمل قبل الإغلاق.")
            
            rec.is_maintenance_done = True
            rec.date_execution_closed = fields.Datetime.now()
            # ⏱️ حساب الزمن الذي قضاه الفني في (قيد التنفيذ) للتقييم لاحقاً
            if rec.date_execution_started:
                delta = rec.date_execution_closed - rec.date_execution_started
                rec.time_in_progress = delta.total_seconds() / 3600.0

            # ✅ إرجاع حالة الوحدة للحالة السابقة (الصحيحة) قبل الصيانة الشاملة
            if rec.maint_type == 'comprehensive' and rec.unit_id and rec.unit_id.state == 'maintenance':
                if rec.previous_unit_state:
                    # إرجاع الحالة المحفوظة قبل بدء الصيانة بدقة
                    rec.unit_id.state = rec.previous_unit_state
                else:
                    # لا توجد حالة محفوظة (طلبات قديمة): التخمين الذكي بناءً على وجود عقد نشط
                    active_contract = self.env['property.contract'].search([
                        ('unit_id', '=', rec.unit_id.id),
                        ('state', 'not in', ['cancel', 'expired'])
                    ], limit=1)
                    rec.unit_id.state = 'rented' if active_contract else 'available'

            stage = self.env['maintenance.stage'].search([('name', 'ilike', 'تم الإصلاح')], limit=1)
            if not stage: stage = self.env['maintenance.stage'].search([('name', 'ilike', 'Repaired')], limit=1)
            if stage: rec.stage_id = stage.id

    def action_create_invoices(self):
        """ زر الهندسة المالية: إصدار الفواتير الآلية """
        for rec in self:
            if rec.total_cost <= 0:
                raise UserError("الرجاء إدخال التكلفة الكلية في الطلب قبل إصدار الفواتير.")
            if rec.invoice_ids:
                raise UserError("تم إصدار فواتير لهذه الصيانة مسبقاً! ابحث عنها أسفل الطلب.")
                
            income_account = self.env['account.account'].search(['|', ('name', 'ilike', 'maintenance_incom'), ('code', 'ilike', 'maintenance_incom')], limit=1)
            if not income_account: raise UserError("لم يتم العثور على حساب الإيراد (maintenance_incom). يرجى التأكد من اسم أو كود الحساب في الشجرة.")

            owner = rec.unit_id.building_id.owner_id if rec.unit_id else rec.building_id.owner_id
            tenant = rec.unit_id.tenant_id if rec.unit_id else False

            analytic_acc_id = False
            # الوحدة تملك analytic_account_id مباشرة (مركز تكلفة الوحدة)
            if rec.unit_id and rec.unit_id.analytic_account_id:
                analytic_acc_id = str(rec.unit_id.analytic_account_id.id)
            # المبنى أصبح يملك analytic_account_id خاصاً به (مركز تكلفة المبنى ككل)
            elif rec.building_id and rec.building_id.analytic_account_id:
                analytic_acc_id = str(rec.building_id.analytic_account_id.id)

            invoices_to_create = self.env['account.move']

            def create_invoice(partner, amount, target_type):
                if not partner: raise UserError("لا يوجد شريك (مالك/مستأجر) محدد لإصدار الفاتورة عليه، تأكد من بيانات العقار.")
                
                analytic_dict = {analytic_acc_id: -100.0} if analytic_acc_id else False
                invoice_vals = {
                    'move_type': 'out_invoice',
                    'partner_id': partner.id,
                    'invoice_date': fields.Date.context_today(rec),
                    'invoice_line_ids': [(0, 0, {
                        'name': f'أعمال صيانة للطلب: {rec.name}',
                        'quantity': 1,
                        'price_unit': amount,
                        'account_id': income_account.id,
                        'analytic_distribution': analytic_dict, 
                    })],
                }
                return self.env['account.move'].create(invoice_vals)

            if rec.cost_responsibility == 'owner':
                invoices_to_create |= create_invoice(owner, rec.total_cost, 'owner')
            elif rec.cost_responsibility == 'tenant':
                invoices_to_create |= create_invoice(tenant, rec.total_cost, 'tenant')
            elif rec.cost_responsibility == 'both':
                owner_amt = rec.total_cost * (rec.owner_share / 100.0)
                tenant_amt = rec.total_cost * (rec.tenant_share / 100.0)
                invoices_to_create |= create_invoice(owner, owner_amt, 'owner')
                invoices_to_create |= create_invoice(tenant, tenant_amt, 'tenant')
                
            
            rec.invoice_ids = [(6, 0, invoices_to_create.ids)]
            invoices_to_create.action_post()
