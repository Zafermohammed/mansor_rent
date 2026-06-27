from lxml import etree
from odoo import models , fields , api
from odoo.exceptions import ValidationError

# ----------------------------------------------------
# 1. موديل جديد فرعي لحفظ بيانات المكيفات كملحقات للوحدة
# ----------------------------------------------------
class PropertyUnitAc(models.Model):
    _name = 'property.unit.ac'
    _description = 'Air Conditioner Details'

    unit_id = fields.Many2one('property.unit', string="Unit", required=True, ondelete='cascade')
    name = fields.Char(string='AC Brand / Name', required=True)
    ac_type = fields.Selection([('split', 'Split'), ('window', 'Window'), ('central', 'Central')], string="AC Type", default='split')
    serial_number = fields.Char(string='Serial Number')
    status = fields.Selection([('good', 'Good'), ('maintenance', 'Needs Maintenance'), ('bad', 'Bad')], string="Status", default='good')


class PropertyUnit(models.Model):
    _name = 'property.unit'
    _description = 'Unit Building'
    _rec_name = 'name'
    _inherit = ['mail.thread', 'mail.activity.mixin']

    name = fields.Char(string='Unit Name' , required=True)
    building_id = fields.Many2one('property.building', string='Building' , required=True, tracking=True)
    floor = fields.Integer(string='Floor Number')
    area = fields.Float(string=' Area(m²)', required=True,tracking=True)
    rent_price = fields.Monetary(string='Rent Price', required=True , tracking=True)
    has_kitchen = fields.Boolean(string='Has Kitchen', default=False, tracking=True)
    has_ac = fields.Boolean(string='Has Air Conditioner', default=False , tracking=True)
    bed_room = fields.Integer(string='BedRooms',tracking=True)
    bathroom = fields.Integer(string='Bathrooms', required=True, tracking=True)
    hall = fields.Integer(string='Halls', tracking=True)
    saloon = fields.Integer(string='Saloons',tracking=True)
    electricity_meter = fields.Char(string='Electricity Meter', tracking=True)
    is_occupied = fields.Boolean(string='Occupied', compute='_compute_current_tenant')
    tenant_id = fields.Many2one('res.partner', string='Current Tenant', compute='_compute_current_tenant')
    note = fields.Text(string='Note',tracking=True)
    income_account_id = fields.Many2one('account.account', string='Income account (optional)', tracking=True)
    expense_account_id = fields.Many2one('account.account', string='Expenses account (optional)', tracking=True)
    vat_account_id = fields.Many2one('account.account', string='Tax account (optional)', tracking=True)
    owner_payable_account_id = fields.Many2one('account.account', string='Owners dues account (optional)', tracking=True)
    state = fields.Selection([
        ('available', 'Available'),
        ('reserved', 'Reserved'),
        ('rented', 'Rented'),
        ('maintenance', 'Under Maintenance'),
    ], string='Status', default='available', tracking=True)
    commercial_unit = fields.Boolean(string="Is commercial Unit?",default=False)
    state_color = fields.Char(string="State Color", compute="_compute_state_color")
    unit_type_id = fields.Many2one('property.unit.type', string='Unit Type')
    sequence_number = fields.Integer(string="Unit Serial", readonly=True)
    unit_code = fields.Char(string='Unit Code', readonly=True, copy=False, tracking=True)
    analytic_account_id = fields.Many2one('account.analytic.account',string='Cost Center',ondelete='restrict',readonly=True)
    currency_id = fields.Many2one('res.currency', string='العملة', default=lambda self: self.env.company.currency_id, readonly=True)
    
    


    # ----------------------------------------------------
    # 2. الحقول الجديدة الخاصة بالمكيفات والهيستوري
    # ----------------------------------------------------
    ac_ids = fields.One2many('property.unit.ac', 'unit_id', string='Air Conditioners')
    contract_count = fields.Integer(string="Contracts Count", compute="_compute_contract_count")

    # حساب عدد العقود (ملاحظة: إذا كان اسم موديل العقد مختلف استبدل property.contract)
    def _compute_contract_count(self):
        for rec in self:
            rec.contract_count = self.env['property.contract'].search_count([('unit_id', '=', rec.id)])

    # فتح تاريخ العقود الخاصة بالوحدة (Smart Button)
    def action_view_history(self):
        self.ensure_one()
        return {
            'name': 'Unit History (Contracts)',
            'type': 'ir.actions.act_window',
            'res_model': 'property.contract', # ضع اسم الموديل الحقيقي لعقودك هنا
            'view_mode': 'list,form',
            'domain': [('unit_id', '=', self.id)],
            'context': {
                'default_unit_id': self.id,
                'create': False,
            },
        }


    _sql_constraints = [
        ('unique_code', 'unique(unit_code)', 'The Unit Code must be unique!')
    ]

    @api.constrains('analytic_account_id')
    def _check_unique_cost_center(self):
        for rec in self:
            if rec.analytic_account_id:
                domain = [
                    ('analytic_account_id', '=', rec.analytic_account_id.id),
                    ('id', '!=', rec.id)
                    ]
            if self.search_count(domain):
                raise ValidationError("This Cost Center is already linked to another Unit!")
            
    @api.constrains('rent_price')
    def _check_logical_numbers(self):
        for rec in self:
            if rec.rent_price <= 0:
                raise ValidationError("❌ خطأ غير منطقي: سعر الوحدة يجب أن يكون أكبر من صفر!")
            



    def write(self, vals):
        res = super(PropertyUnit, self).write(vals)
        for record in self:
            if 'name' in vals or 'unit_type_id' in vals or 'building_id' in vals :
                if record.analytic_account_id:
                    record.analytic_account_id.sudo().write({'name': record.name})

            if 'unit_type_id' in vals or 'building_id' in vals:
                record._resequence_units()

        return res

    @api.model
    def create(self, vals):
        record = super(PropertyUnit, self).create(vals)
        
        # 🔗 البحث عن الخطة التحليلية للمبنى الأب
        plan_id = False
        if record.building_id and record.building_id.analytic_plan_id:
            plan_id = record.building_id.analytic_plan_id.id
        else:
            # خطة طوارئ لو كان المبنى قديم ولا يملك خطة
            fallback_plan = self.env['account.analytic.plan'].sudo().search([], limit=1)
            plan_id = fallback_plan.id if fallback_plan else False
            
        if plan_id:
            # 🚀 إنشاء المركز التحليلي للوحدة وربطه بخطة المبنى
            analytic_vals = {   
                'name': record.name,
                'plan_id': plan_id,
                'active': True,
                'company_id': record.env.company.id,
            }
            analytic_account = self.env['account.analytic.account'].sudo().create(analytic_vals)
            record.analytic_account_id = analytic_account.id
            
        record._resequence_units()
        return record

    
    @api.constrains('has_ac', 'ac_ids')
    def _check_ac_required(self):
        for rec in self:
            if rec.has_ac and not rec.ac_ids:
                raise ValidationError("لقد قمت بتفعيل خيار (تكييف راكب) ولكنك لم تقم بإضافة أي مكيف للوحدة!\nالرجاء إضافة تفاصيل المكيف، أو إلغاء تفعيل الخيار للحفظ.")
            
    

    def _resequence_units(self):
        for rec in self:
            if not rec.building_id or not rec.unit_type_id:
                continue

            units = self.env['property.unit'].search([
                ('building_id', '=', rec.building_id.id),
                ('unit_type_id', '=', rec.unit_type_id.id)
            ], order='id')

            seq = 1
            for u in units:
                u.sequence_number = seq
                type_prefix = (u.unit_type_id.name or "UNIT")[:3].upper()
                u.unit_code = f"{u.building_id.building_code}-{type_prefix}{seq:03d}"
                u.name = f"{u.building_id.name} – {u.unit_type_id.name} {seq}"
                seq += 1

    @api.onchange('building_id')
    def _onchange_building_commercial(self):
        """عند اختيار المبنى، يتم ضبط الوحدة كتجارية تلقائياً إذا كان المبنى تجارياً"""
        for rec in self:
            if rec.building_id:
                rec.commercial_unit = rec.building_id.is_commercial

    @api.onchange('unit_type_id', 'building_id')
    def _onchange_name(self):
        for rec in self:
            if rec.building_id and rec.unit_type_id:
                units = self.search([
                    ('building_id', '=', rec.building_id.id),
                    ('unit_type_id', '=', rec.unit_type_id.id),
                    ('id', '!=', rec.id)
                ], order='id')

                seq = len(units) + 1
                rec.name = f"{rec.building_id.name} – {rec.unit_type_id.name} {seq}"

    @api.depends('state')
    def _compute_state_color(self):
        for rec in self:
            if rec.state == 'available':
                rec.state_color = 'green'
            elif rec.state == 'reserved':
                rec.state_color = 'yellow'
            elif rec.state == 'rented':
                rec.state_color = 'blue'
            elif rec.state == 'maintenance':
                rec.state_color = 'gray'
            else:
                rec.state_color = 'red'

    def _compute_current_tenant(self):
        for rec in self:
            if rec.state == 'rented':
                # الوحدة ذكية الآن: تقوم بجلب أحدث عقد نشط غير ملغي يخصها من جدول العقود
                contract = self.env['property.contract'].search([
                    ('unit_id', '=', rec.id),
                    ('state', '!=', 'cancel') # استبعاد العقود الملغية
                ], order='id desc', limit=1)
                
                # إذا وجدت عقد، تسحب اسم المستأجر فوراً وتغلق الوحدة
                if contract and contract.tenant_id:
                    rec.tenant_id = contract.tenant_id.id
                    rec.is_occupied = True
                else:
                    rec.tenant_id = False
                    rec.is_occupied = True 
            else:
                # إذا لم تكن مؤجرة، فالمستأجر فارغ
                rec.tenant_id = False
                rec.is_occupied = False


    def action_rent(self):
        self.state = 'rented'

    def action_reserve(self):
        self.state = 'reserved'

    def action_maintenance(self):
        self.state = 'maintenance'

    def action_open_analytic_account(self):
        """ فتح مركز التكلفة الخاص بالوحدة بنظام القائمة (List) لعرض الأرصدة مباشرة """
        self.ensure_one()
        if self.analytic_account_id:
            return {
                'type': 'ir.actions.act_window',
                'name': f'الأرباح والخسائر - {self.name}',
                'res_model': 'account.analytic.account',
                'view_mode': 'list,form', # 🌟 السر هنا: نجبره أن يبدأ بالـ list أولاً ثم الـ form
                'domain': [('id', '=', self.analytic_account_id.id)],
                'context': {'create': False}, # لمنع المستخدم من إنشاء حساب جديد بالخطأ من هذه الشاشة
                'target': 'current',
            }
        else:
            return {
                'type': 'ir.actions.act_window',
                'name': 'Create Cost Center',
                'res_model': 'account.analytic.account',
                'view_mode': 'form',
                'target': 'current',
                'context': {
                    'default_name': self.name,
                }
            }



class PropertyUnitType(models.Model):
    _name = 'property.unit.type'
    _description = 'Property Unit Type'

    name = fields.Char(string="Unit Type", required=True)
