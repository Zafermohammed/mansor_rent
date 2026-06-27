
from odoo import models, fields, api
from odoo.exceptions import ValidationError, UserError

class PropertyTenant(models.Model):
    _inherit = 'res.partner'

    is_tenant = fields.Boolean(string="Is Property Tenant", default=True)
    tenant_code = fields.Char(string='Tenant Code', readonly=True, copy=False, unique=True)
    id_number = fields.Char(string='ID Number')
    building_id = fields.Many2one('property.building', string='Building')
    birthdate = fields.Date(string='Birth Date')
    unit_id = fields.Many2one('property.unit', string='Unit')
    nationality = fields.Many2one('res.country', string="Nationality")
    start_date = fields.Date(string='Start Date')
    end_date = fields.Date(string='End Date')
    attachments = fields.Binary(string='Attachments')
    # note = fields.Html(string='Notes')
    # work_place = fields.Char(string='Work Place')
    # other_phone = fields.Char(string='Other Phone')
    contract_ids = fields.One2many('property.contract', 'tenant_id', string='Contracts')
    reservation_ids = fields.One2many('property.reserve', 'tenant_id', string="Reservations")
    total_contracts = fields.Integer(string='Total Contracts', compute='_compute_total_contracts', store=True)

    @api.model
    def create(self, vals):
        if not vals.get('tenant_code'):
            last = self.search([('is_tenant', '=', True)], order='id desc', limit=1)
            last_number = 0
            if last and last.tenant_code and '-' in last.tenant_code:
                try:
                    last_number = int(last.tenant_code.split('-')[1])
                except:
                    last_number = 0
            vals['tenant_code'] = f"TEN-{last_number + 1:03d}"
        return super(PropertyTenant, self).create(vals)


    @api.depends('contract_ids')
    def _compute_total_contracts(self):
        for rec in self:
            rec.total_contracts = len(rec.contract_ids)


    # ⚠️ تنبيه: قم بتغيير 'date_of_birth' إلى الاسم البرمجي الفعلي لحقل تاريخ الميلاد في مشروعك
    @api.constrains('birthdate') 
    def _check_date_of_birth(self):
        today = fields.Date.context_today(self)
        
        for rec in self:
            if rec.birthdate:
                # 1. التأكد أن تاريخ الميلاد ليس في المستقبل
                if rec.birthdate > today:
                    raise ValidationError("❌  تاريخ الميلاد لا يمكن أن يكون في المستقبل (بعد تاريخ اليوم)!")
                
                age = (today - rec.birthdate).days / 365.25
                if age < 18:
                    raise ValidationError("❌ عذراً، لا يمكن تسجيل مستأجر  يقل عمره عن 18 عاماً قانونياً!")


    def action_create_reservation(self):
        """زر لفتح نافذة إنشاء حجز"""
        return {
            'type': 'ir.actions.act_window',
            'name': 'Create Reservation',
            'res_model': 'property.reserve',
            'view_mode': 'form',
            'target': 'current',
            'context': {
                'default_tenant_id': self.id,
            },
        }

    def action_create_contract(self):
        """زر لفتح نافذة إنشاء عقد"""
        return {
            'type': 'ir.actions.act_window',
            'name': 'Create Contract',
            'res_model': 'property.contract',
            'view_mode': 'form',
            'target': 'current',
            'context': {
                'default_tenant_id': self.id,
            },
        }
    





# from odoo import models, fields, api
#
# class PropertyTenant(models.Model):
#     _name = 'property.tenant'
#     _description = 'Property Tenant'
#     _rec_name = 'name'
#     _inherit = ['mail.thread', 'mail.activity.mixin']
#
#
#     name = fields.Char(string='Tenant', required=True, tracking=True)
#     id_number = fields.Char(string='ID Number', required=True, tracking=True)
#     birthdate = fields.Date(string='Birthdate', required=True, tracking=True)
#     phone = fields.Char(string='Phone', required=True, tracking=True)
#     tenant_code = fields.Char(string='Tenant Code', readonly=True, copy=False, unique=True)
#     attachments = fields.Binary(string='Attachments', tracking=True)
#     contract_ids = fields.One2many('property.contract', 'tenant_id', string='Contracts', tracking=True)
#     building_id = fields.Many2one('property.building', string='Building', tracking=True)
#     unit_id = fields.Many2one('property.unit', string='Unit', tracking=True)
#     start_date = fields.Date(string='Start Date', tracking=True)
#     end_date = fields.Date(string='End Date', tracking=True)
#     active = fields.Boolean(default=True, tracking=True)
#     total_contracts = fields.Integer(string='Total Contracts', compute='_compute_total_contracts', store=True, tracking=True)
#     note = fields.Html(string='Notes', tracking=True)
#     partner_id = fields.Many2one('res.partner', string='Partner', required=True, tracking=True)
#     reservation_ids = fields.One2many('property.reserve', 'tenant_id', string="Reservations", tracking=True)
#     work_place = fields.Char(string='Work Place', tracking=True)
#     other_phone = fields.Char(string='Other Phone', tracking=True)
#
#     @api.model
#     def create(self, vals):
#         # إذا لم يكن هناك partner مرتبط
#         if not vals.get('partner_id'):
#             partner_vals = {
#                 'name': vals.get('name', 'Unknown'),
#                 'email': vals.get('email', False),  # إذا كان موجود
#                 'phone': vals.get('phone', False),
#             }
#             partner = self.env['res.partner'].create(partner_vals)
#             vals['partner_id'] = partner.id
#
#         return super(PropertyTenant, self).create(vals)
#
#     @api.model
#     def create(self, vals):
#         if not vals.get('tenant_code'):
#             last = self.search([], order='id desc', limit=1)
#             if last and last.tenant_code and '-' in last.tenant_code:
#                 try:
#                     last_number = int(last.tenant_code.split('-')[1])
#                 except:
#                     last_number = 0
#             else:
#                 last_number = 0
#             vals['tenant_code'] = f"TEN-{last_number + 1:03d}"
#         return super(PropertyTenant, self).create(vals)
#
#
#     @api.depends('contract_ids')
#     def _compute_total_contracts(self):
#         for record in self:
#             record.total_contracts = len(record.contract_ids)
#
#     def action_create_reservation(self):
#         """زر لفتح نافذة إنشاء حجز"""
#         return {
#             'type': 'ir.actions.act_window',
#             'name': 'Create Reservation',
#             'res_model': 'property.reserve',
#             'view_mode': 'form',
#             'target': 'current',
#             'context': {
#                 'default_tenant_id': self.id,
#             },
#         }
#
#     def action_create_contract(self):
#         """زر لفتح نافذة إنشاء عقد"""
#         return {
#             'type': 'ir.actions.act_window',
#             'name': 'Create Contract',
#             'res_model': 'property.contract',
#             'view_mode': 'form',
#             'target': 'current',
#             'context': {
#                 'default_tenant_id': self.id,
#             },
#         }
