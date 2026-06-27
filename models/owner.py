import re
from odoo import models, fields, api
from odoo.exceptions import ValidationError, UserError

class PropertyOwner(models.Model):
    _inherit = 'res.partner'

    is_owner = fields.Boolean(string="Is Property Owner", default=True)
    owner_code = fields.Char(string='Owner Code', readonly=True, copy=False, unique=True)
    attachments = fields.Binary(string='Attachments')
    # bank_name = fields.Char(string='Bank Name')
    # bank_number = fields.Char(string='Bank Number')
    nationality = fields.Many2one('res.country', string="Nationality")
    # tax_number = fields.Char(string='Tax Number')
    birthdate = fields.Date(string='Birth Date')
    commission = fields.Float(string='Commission %', required=True)
    water_commission = fields.Boolean(string='Water Commission', default=False)
    insurance_commission = fields.Boolean(string='Insurance Commission', default=False)
    building_ids = fields.One2many('property.building', 'owner_id', string='Owned Buildings')
    total_buildings = fields.Integer(string='Total Buildings', compute='_compute_total_buildings', store=True)
    total_units = fields.Integer(string='Total Units', compute='_compute_total_buildings', store=True)
    unit_ids = fields.One2many('property.unit', compute='_compute_units', string='Units', readonly=True)
    # policy_ids = fields.Many2many('property.owner.policy', string='Policies')
    move_count = fields.Integer(string='عدد القيود', compute='_compute_move_count')
    # income_account_id = fields.Many2one('account.account', string='Office Income Account')
    # commission_account_id = fields.Many2one('account.account', string='Commission Account')
    # vat_account_id = fields.Many2one('account.account', string='VAT Account')
    # owner_payable_account_id = fields.Many2one('account.account', string='Owner Payable Account')

    @api.model
    def create(self, vals):
        if not vals.get('owner_code'):
            last = self.search([('is_owner', '=', True)], order='id desc', limit=1)
            last_number = 0
            if last and last.owner_code and '-' in last.owner_code:
                try:
                    last_number = int(last.owner_code.split('-')[1])
                except:
                    last_number = 0
            vals['owner_code'] = f"OWN-{last_number + 1:03d}"
        return super(PropertyOwner, self).create(vals)

    @api.depends('building_ids', 'building_ids.unit_ids')
    def _compute_total_buildings(self):
        for rec in self:
            rec.total_buildings = len(rec.building_ids)
            rec.total_units = sum(len(b.unit_ids) for b in rec.building_ids)

    @api.depends('building_ids.unit_ids')
    def _compute_units(self):
        for rec in self:
            rec.unit_ids = rec.building_ids.mapped('unit_ids')

    def _compute_move_count(self):
        for rec in self:
            tenant_ids = self.env['property.contract'].search([('owner_id', '=', rec.id)]).mapped('tenant_id.id')
            rec.move_count = self.env['account.move'].search_count([
                ('partner_id', 'in', tenant_ids),
                ('move_type', '=', 'out_invoice')
            ])

    @api.constrains('commission', 'partner_type')
    def _check_owner_commission(self):
        for rec in self:
            # إذا كان العميل "مالك" والعمولة صفر أو أقل، نوقف الحفظ
            if rec.partner_type == 'owner' and rec.commission <= 0:
                raise ValidationError("❌ عذراً، يجب تحديد قيمة العمولة الخاصة بالمالك!")










# from odoo import models , fields , api
#
# class Owner(models.Model):
#     _name = 'property.owner'
#     _description = 'Property Owner'
#     _rec_name = 'name'
#     _inherit = ['mail.thread', 'mail.activity.mixin']
#
#
#     name = fields.Char(string='Name' , required=True, tracking=True)
#     id_number = fields.Char(string='ID Number', required=True, tracking=True)
#     birthdate = fields.Date(string='Birthdate',tracking=True)
#     phone = fields.Char(string='Phone',tracking=True)
#     owner_code = fields.Char(string='Owner Code', readonly=True, copy=False, unique=True)
#     attachments = fields.Binary(string='Attachments', tracking=True)
#     bank_name = fields.Char(string='Bank Name', tracking=True)
#     bank_number = fields.Char(string='Bank Number', tracking=True)
#     nationality = fields.Char(string='Nationality', tracking=True)
#     tax_number = fields.Char(string='Tax Number', tracking=True)
#     building_ids = fields.One2many('property.building', 'owner_id', string='Owned Buildings', tracking=True)
#     total_buildings = fields.Integer(string='Total Buildings' , compute = '_compute_total_buildings' , store=True, tracking=True)
#     note = fields.Html(string='Notes')
#     commission = fields.Float(string='Commission %',required=True,tracking=True)
#     water_commission = fields.Boolean(string='Water Commission',default=False,tracking=True)
#     insurance_commission = fields.Boolean(string='Insurance Commission', default=False , tracking=True)
#     # apply_method = fields.Selection([
#     #     ('immediate', 'Immediate'),
#     #     ('end_period', 'At End of Period')
#     # ], string="Policy Application Method", default='immediate')immediate
#     unit_ids = fields.One2many('property.unit', compute='_compute_units', string='Units', readonly=True, store=False , tracking=True)
#     total_units = fields.Integer(string='Total Units', compute='_compute_total_buildings' , store=True, tracking=True)
#     policy_ids = fields.Many2many('property.owner.policy', string='Policies', tracking=True)
#     # total_financial_moves = fields.Integer(string='Total Financial Moves', compute='_compute_total_financial_moves', store=False)
#     move_count = fields.Integer(string='عدد القيود', compute='_compute_move_count', tracking=True)
#     income_account_id = fields.Many2one('account.account', string='Office Income Account', tracking=True)
#     commission_account_id = fields.Many2one('account.account', string='Commission Account', tracking=True)
#     vat_account_id = fields.Many2one('account.account', string='VAT Account', tracking=True)
#     owner_payable_account_id = fields.Many2one('account.account', string='Owner Payable Account', tracking=True)
#     partner_id = fields.Many2one('res.partner', string='Related Partner', tracking=True)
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
#         return super(PropertyOwner, self).create(vals)
#
#     @api.model
#     def create(self, vals):
#         if not vals.get('owner_code'):
#             last = self.search([], order='id desc', limit=1)
#             if last and last.owner_code and '-' in last.owner_code:
#                 try:
#                     last_number = int(last.owner_code.split('-')[1])
#                 except:
#                     last_number = 0
#             else:
#                 last_number = 0
#             vals['owner_code'] = f"OWN-{last_number + 1:03d}"
#         return super(Owner, self).create(vals)
#
#     def _compute_move_count(self):
#         for rec in self:
#             # جلب كل المستأجرين المرتبطين بعقود مع هذا المالك
#             tenant_ids = self.env['property.contract'].search([
#                 ('owner_id', '=', rec.id)
#             ]).mapped('tenant_id.id')
#
#             # البحث عن الفواتير لهؤلاء المستأجرين
#             rec.move_count = self.env['account.move'].search_count([
#                 ('partner_id', 'in', tenant_ids),
#                 ('move_type', '=', 'out_invoice')
#             ])
#
#     def action_view_owner_moves(self):
#         """فتح صفحة الفواتير الخاصة بالمستأجرين التابعين لهذا المالك."""
#         tenant_ids = self.env['property.contract'].search([
#             ('owner_id', '=', self.id)
#         ]).mapped('tenant_id.id')
#
#         return {
#             'type': 'ir.actions.act_window',
#             'name': 'فواتير المالك',
#             'view_mode': 'list,form',
#             'res_model': 'account.move',
#             'domain': [('partner_id', 'in', tenant_ids), ('move_type', '=', 'out_invoice')],
#             'context': {'default_owner_id': self.id},
#         }
#
#     # def _compute_total_financial_moves(self):
#     #     for rec in self:
#     #         moves = self.env['account.move'].search_count([('owner_id', '=', rec.id)])
#     #         rec.total_financial_moves = moves
#     #
#     # def action_view_owner_moves(self):
#     #     self.ensure_one()
#     #     return {
#     #         'type': 'ir.actions.act_window',
#     #         'name': 'Owner Financial Transactions',
#     #         'view_mode': 'list,form',
#     #         'res_model': 'account.move',
#     #         'domain': [('owner_id', '=', self.id)],
#     #         'context': {'default_owner_id': self.id},
#     #     }
#
#     @api.depends('building_ids','building_ids.unit_ids')
#     def _compute_total_buildings(self):
#         for record in self:
#             record.total_buildings = len(record.building_ids)
#             record.total_units = sum(len(b.unit_ids) for b in record.building_ids)
#
#     @api.depends( 'building_ids.unit_ids')
#     def _compute_units(self):
#         for record in self:
#             record.unit_ids = record.building_ids.mapped('unit_ids')
#
    # def action_view_buildings(self):
    #     self.ensure_one()
    #     return {
    #         'type': 'ir.actions.act_window',
    #         'name': 'Buildings',
    #         'view_mode': 'list,form',
    #         'res_model': 'property.building',
    #         'domain': [('owner_id', '=', self.id)],
    #         'context': {'default_owner_id': self.id},
    #     }
    #
    # def action_view_units(self):
    #     self.ensure_one()
    #     return {
    #         'type': 'ir.actions.act_window',
    #         'name': 'Units',
    #         'view_mode': 'list,form',
    #         'res_model': 'property.unit',
    #         'domain': [('building_id.owner_id', '=', self.id)],
    #         'context': {'default_owner_id': self.id},
    #     }
#
#
# class PropertyOwnerPolicy(models.Model):
#     _name = 'property.owner.policy'
#     _description = 'Property Owner Policy'
#     _rec_name = 'name'
#
#     name = fields.Char(string="Policy Name" , required=True)
#     owner_ids = fields.Many2many('property.owner', string='Owners')
#     policy_type = fields.Selection([
#         ('percentage', 'Percentage'),
#         ('fixed', 'Fixed Amount'),
#     ], string='Policy Type', required=True, default='percentage')
#     value = fields.Float(string='Value (percentage or fixed amount)', required=True, default=0.0)
#     apply_tax = fields.Boolean(string='Apply Tax', default=True)
#     tax_rate = fields.Float(string='Tax Rate (%)', default=15.0)
#     expense_account_id = fields.Many2one('account.account', string='Expense / Commission Account', required=True)
#     owner_account_id = fields.Many2one('account.account', string='Owner Account (liability/receivable)', required=True)
#     note = fields.Text(string="Notes")
#
#
#
#
