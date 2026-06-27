from odoo.exceptions import ValidationError
from odoo import models, fields, api

class PropertyBuilding(models.Model):
    _name = 'property.building'
    _description = 'Building Information'
    _rec_name = 'name'
    _inherit = ['mail.thread', 'mail.activity.mixin']

    name = fields.Char(string='Building Name', required=True, tracking=True)
    building_code = fields.Char(string='Building Code', readonly=True, copy=False)
    _sql_constraints = [
        ('building_code_unique', 'unique(building_code)', 'Building code must be unique!')
    ]
    address = fields.Char(string='Address', tracking=True , required=True)
    owner_id = fields.Many2one('res.partner', string='Owner', required=True, tracking=True, domain="[('partner_type', '=', 'owner')]")
    unit_ids = fields.One2many('property.unit', 'building_id', string='Units', tracking=True)
    total_units = fields.Integer(string='Total Units', required=True, tracking=True)
    total_floor = fields.Integer(string='Total Floor', required=True, tracking=True)
    note = fields.Html(string='Notes', tracking=True)
    image_building = fields.Image(string='Image Building')
    has_elevator = fields.Boolean(string='Has Elevator', default=False,tracking=True)
    has_parking = fields.Boolean(string='Has Parking', default=False,tracking=True)
    is_commercial = fields.Boolean(string='مبنى تجاري', default=False, tracking=True,
        help='إذا كان المبنى تجارياً، ستُطبَّق ضريبة القيمة المضافة (15%) على كل دفعة إيجار للوحدات التابعة له.')
    income_account_id = fields.Many2one('account.account', string='Income account',tracking=True)
    expense_account_id = fields.Many2one('account.account', string='Expenses account',tracking=True)
    vat_account_id = fields.Many2one('account.account', string='Tax account',tracking=True)
    owner_payable_account_id = fields.Many2one('account.account', string='Owners dues account',tracking=True)
    
    # 🌟 الخطة التحليلية للمبنى (تُعرِّف البُعد المحاسبي) + مركز تكلفة المبنى ذاته
    analytic_plan_id = fields.Many2one('account.analytic.plan', string='Building Analytic Plan', readonly=True, copy=False)
    analytic_account_id = fields.Many2one('account.analytic.account', string='مركز تكلفة المبنى', readonly=True, copy=False,
        help='مركز تكلفة يُمثل المبنى ككل، يُستخدم في فواتير الصيانة العامة للمبنى')
    
    rented_units = fields.Integer(string="Rented Units", compute="_compute_units_status")
    vacant_units = fields.Integer(string="Available Units", compute="_compute_units_status")
    reserved_units = fields.Integer(string="الوحدات المحجوزة", compute="_compute_units_status")
    maintenance_units = fields.Integer(string="تحت الصيانة", compute="_compute_units_status")
    extra_image_ids = fields.Many2many('ir.attachment', 'building_extra_img_rel', 'building_id', 'attachment_id', string="صور إضافية للمبنى")
    document_ids = fields.Many2many('ir.attachment', 'building_document_rel', 'building_id', 'attachment_id', string="مستندات وعقود متعددة")

    @api.depends('unit_ids', 'unit_ids.state')
    def _compute_units_status(self):
        for building in self:
            building.rented_units = len(building.unit_ids.filtered(lambda u: u.state == 'rented'))
            building.vacant_units = len(building.unit_ids.filtered(lambda u: u.state == 'available'))
            building.reserved_units = len(building.unit_ids.filtered(lambda u: u.state == 'reserved'))
            building.maintenance_units = len(building.unit_ids.filtered(lambda u: u.state == 'maintenance'))

    @api.constrains('total_floor', 'total_units')
    def _check_logical_numbers(self):
        for rec in self:
            if rec.total_floor <= 0:
                raise ValidationError("❌ خطأ غير منطقي: عدد الطوابق يجب أن يكون أكبر من صفر!")
            
            if rec.total_units <= 0:
                raise ValidationError("❌ خطأ غير منطقي: عدد الوحدات يجب أن يكون أكبر من صفر!")


    @api.model
    def create(self, vals):
        if not vals.get('building_code'):
            last_bld = self.search([('building_code', 'ilike', 'BLD-')], order='building_code desc', limit=1)
            last_bld_num = 0
            if last_bld and last_bld.building_code:
                try:
                    last_bld_num = int(last_bld.building_code.split('-')[1])
                except: pass
            vals['building_code'] = f"BLD-{last_bld_num + 1:03d}"

        record = super(PropertyBuilding, self).create(vals)

        # 🚀 إنشاء الخطة التحليلية (Plan) باسم المبنى فور إنشائه
        plan_vals = {
            'name': record.name,
        }
        plan = self.env['account.analytic.plan'].sudo().create(plan_vals)
        record.analytic_plan_id = plan.id

        # 🏢 إنشاء مركز تكلفة للمبنى نفسه (للصيانة العامة) ضمن نفس الخطة
        analytic_account_vals = {
            'name': record.name,
            'plan_id': plan.id,
            'active': True,
            'company_id': record.env.company.id,
        }
        building_account = self.env['account.analytic.account'].sudo().create(analytic_account_vals)
        record.analytic_account_id = building_account.id

        if hasattr(record, '_sync_units'):
            record._sync_units()

        return record

    def write(self, vals):
        res = super(PropertyBuilding, self).write(vals)
        # إذا تغير اسم المبنى، نغير اسم الخطة ومركز التكلفة أيضاً
        if 'name' in vals:
            for rec in self:
                if rec.analytic_plan_id:
                    rec.analytic_plan_id.sudo().write({'name': rec.name})
                if rec.analytic_account_id:
                    rec.analytic_account_id.sudo().write({'name': rec.name})
        if 'total_units' in vals:
            self._sync_units()
        return res

    def action_building_report(self):
        """فتح معالج تقرير هذا المبنى بشكل مباشر"""
        self.ensure_one()
        return {
            'name': f'تقرير مبنى - {self.name}',
            'type': 'ir.actions.act_window',
            'res_model': 'building.status.report.wizard',
            'view_mode': 'form',
            'target': 'new',
            'context': {
                'default_report_type': 'single',
                'default_building_id': self.id,
                'default_include_rented': True,
                'default_include_vacant': True,
                'default_include_maintenance': True,
            },
        }

    def action_view_units(self):
        self.ensure_one()
        return {
            'type': 'ir.actions.act_window',
            'name': 'Units',
            'view_mode': 'kanban,list,form',
            'res_model': 'property.unit',
            'domain': [('building_id', '=', self.id)],
            'context': {'default_building_id': self.id},
        }
    
    # def action_view_analytic_plan(self):
    #     """ زر ذكي لفتح الخطة التحليلية الخاصة بالمبنى """
    #     self.ensure_one()
    #     if self.analytic_plan_id:
    #         return {
    #             'type': 'ir.actions.act_window',
    #             'name': 'الخطة التحليلية للمبنى',
    #             'res_model': 'account.analytic.plan',
    #             'view_mode': 'form',
    #             'res_id': self.analytic_plan_id.id,
    #             'target': 'current',
    #         }
    
    def action_view_building_analytic_accounts(self):
        """ عرض جميع مراكز التكلفة للوحدات التابعة لهذا المبنى """
        self.ensure_one()
        return {
            'type': 'ir.actions.act_window',
            'name': f'مراكز تكلفة وحدات {self.name}',
            'res_model': 'account.analytic.account',
            'view_mode': 'list,form',
            'domain': [('plan_id', '=', self.analytic_plan_id.id)],
            'context': {'create': False},
            'target': 'current',
        }

    def action_open_building_analytic_account(self):
        """ فتح مركز تكلفة المبنى نفسه (للصيانة العامة) """
        self.ensure_one()
        if self.analytic_account_id:
            return {
                'type': 'ir.actions.act_window',
                'name': f'مركز تكلفة المبنى – {self.name}',
                'res_model': 'account.analytic.account',
                'view_mode': 'list,form',
                'domain': [('id', '=', self.analytic_account_id.id)],
                'context': {'create': False},
                'target': 'current',
            }



    def _sync_units(self):
        for record in self:
            if record.total_units <= 0: continue
            existing_units = self.env['property.unit'].search([('building_id', '=', record.id)])
            current_count = len(existing_units)

            if record.total_units > current_count:
                # 🏢 تحديد نوع الوحدة بناءً على حالة المبنى (تجاري أم سكني)
                if record.is_commercial:
                    unit_type = self.env['property.unit.type'].search([('name', '=', 'Commercial')], limit=1)
                    if not unit_type:
                        unit_type = self.env['property.unit.type'].search([('name', '=', 'Apartment')], limit=1)
                else:
                    unit_type = self.env['property.unit.type'].search([('name', '=', 'Apartment')], limit=1)
                new_units = []
                for i in range(current_count + 1, record.total_units + 1):
                    new_units.append({
                        'sequence_number': i,
                        'name': f"{record.name} – {unit_type.name if unit_type else 'Unit'} {i}",
                        'building_id': record.id,
                        'area': 0.0,
                        'rent_price': 1.0,
                        'bed_room': 1.0,
                        'bathroom': 1.0,
                        'unit_type_id': unit_type.id if unit_type else False,
                        'commercial_unit': record.is_commercial,  # ✅ توارث الوحدة لصفة المبنى التجاري
                    })
                self.env['property.unit'].create(new_units)
            elif record.total_units < current_count:
                to_delete = existing_units[record.total_units:]
                to_delete.unlink()
