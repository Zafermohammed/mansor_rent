import re
from odoo import models, fields, api
from odoo.exceptions import ValidationError, UserError
class ResPartner(models.Model):
    _inherit = 'res.partner'

    # ----------------------------
    # Partner Type
    # ----------------------------
    partner_type = fields.Selection([
        ('owner', 'Owner'),
        ('tenant', 'Tenant'),
    ], string="Partner Type")

    # ----------------------------
    # Tenant Fields
    # ----------------------------
    tenant_code = fields.Char(string='Tenant Code', readonly=True, copy=False, unique=True)
    total_contracts = fields.Integer(string='Total Contracts', compute='_compute_total_contracts', store=True)
    reservation_ids = fields.One2many('property.reserve', 'tenant_id', string="Reservations")
    contract_ids = fields.One2many('property.contract', 'tenant_id', string='Contracts')

    # ----------------------------
    # Owner Fields
    # ----------------------------
    owner_code = fields.Char(string='Owner Code', readonly=True, copy=False, unique=True)
    attachments = fields.Binary(string='Attachments')
    commission = fields.Float(string='Commission %')
    water_commission = fields.Boolean(string='Water Commission', default=False)
    insurance_commission = fields.Boolean(string='Insurance Commission', default=False)
    building_ids = fields.One2many('property.building', 'owner_id', string='Owned Buildings')
    total_buildings = fields.Integer(string='Total Buildings', compute='_compute_total_buildings', store=True)
    total_units = fields.Integer(string='Total Units', compute='_compute_total_buildings', store=True)
    unit_ids = fields.One2many('property.unit', compute='_compute_units', string='Units', readonly=True)
    move_count = fields.Integer(string='Invoices Count', compute='_compute_move_count')

    # ----------------------------
    # Common Fields
    # ----------------------------
    id_number = fields.Char(string='ID Number')
    birthdate = fields.Date(string='Birth Date')
    nationality = fields.Many2one('res.country', string="Nationality")

    # ----------------------------
    # Create Override
    # ----------------------------
    @api.model
    def create(self, vals):
        # Tenant Code
        if vals.get('partner_type') == 'tenant' and not vals.get("tenant_code"):
            last = self.search([('partner_type', '=', 'tenant')], order="id desc", limit=1)
            last_number = 0
            if last and last.tenant_code:
                try:
                    last_number = int(last.tenant_code.split("-")[1])
                except:
                    pass
            vals["tenant_code"] = f"TEN-{last_number + 1:03d}"

        # Owner Code
        if vals.get('partner_type') == 'owner' and not vals.get("owner_code"):
            last = self.search([('partner_type', '=', 'owner')], order="id desc", limit=1)
            last_number = 0
            if last and last.owner_code:
                try:
                    last_number = int(last.owner_code.split("-")[1])
                except:
                    pass
            vals["owner_code"] = f"OWN-{last_number + 1:03d}"

        return super(ResPartner, self).create(vals)

    # ----------------------------
    # Owner Compute Methods
    # ----------------------------
    @api.depends('building_ids', 'building_ids.unit_ids')
    def _compute_total_buildings(self):
        for rec in self:
            if rec.partner_type == 'owner':
                rec.total_buildings = len(rec.building_ids)
                rec.total_units = sum(len(b.unit_ids) for b in rec.building_ids)
            else:
                rec.total_buildings = 0
                rec.total_units = 0

    @api.depends('building_ids.unit_ids')
    def _compute_units(self):
        for rec in self:
            if rec.partner_type == 'owner':
                rec.unit_ids = rec.building_ids.mapped('unit_ids')
            else:
                rec.unit_ids = False

    def _compute_move_count(self):
        for rec in self:
            if rec.partner_type == 'owner':
                tenant_ids = self.env["property.contract"].search([
                    ('owner_id', '=', rec.id)
                ]).mapped('tenant_id.id')

                rec.move_count = self.env["account.move"].search_count([
                    ('partner_id', 'in', tenant_ids),
                    ('move_type', '=', 'out_invoice'),
                ])
            else:
                rec.move_count = 0

    # ----------------------------
    # Tenant Compute Methods
    # ----------------------------
    @api.depends('contract_ids')
    def _compute_total_contracts(self):
        for rec in self:
            rec.total_contracts = len(rec.contract_ids) if rec.partner_type == 'tenant' else 0

    # ----------------------------
    # Tenant Buttons
    # ----------------------------
    def action_create_reservation(self):
        self.ensure_one()
        if self.partner_type != 'tenant':
            return
        return {
            'type': 'ir.actions.act_window',
            'name': 'Create Reservation',
            'res_model': 'property.reserve',
            'view_mode': 'form',
            'target': 'current',
            'context': {'default_tenant_id': self.id},
        }

    def action_create_contract(self):
        self.ensure_one()
        if self.partner_type != 'tenant':
            return
        return {
            'type': 'ir.actions.act_window',
            'name': 'Create Contract',
            'res_model': 'property.contract',
            'view_mode': 'form',
            'target': 'current',
            'context': {'default_tenant_id': self.id},
        }

    def action_view_buildings(self):
        self.ensure_one()
        return {
            'type': 'ir.actions.act_window',
            'name': 'Buildings',
            'view_mode': 'list,form',
            'res_model': 'property.building',
            'domain': [('owner_id', '=', self.id)],
            'context': {'default_owner_id': self.id},
        }

    def action_view_units(self):
        self.ensure_one()
        return {
            'type': 'ir.actions.act_window',
            'name': 'Units',
            'view_mode': 'list,form',
            'res_model': 'property.unit',
            'domain': [('building_id.owner_id', '=', self.id)],
            'context': {'default_owner_id': self.id},
        }
    
        # ⚠️ استبدل 'national_id' بالاسم البرمجي الفعلي لحقل الهوية الموجود في كودك (مثل id_number)
    @api.constrains('phone', 'mobile', 'national_id') 
    def _check_valid_numbers(self):
        for rec in self:
            # 1. التحقق من الهاتف (يسمح بالأرقام، المسافات، علامة +، والأقواس)
            if rec.phone:
                if not re.match(r'^\+?[\d\s\-\(\)]+$', rec.phone):
                    raise ValidationError("❌ خطأ: حقل الهاتف يجب أن يحتوي على أرقام فقط (يُسمح بعلامة + والمسافات، ولا تُقبل الحروف)!")
            
            # 2. التحقق من الجوال (نفس قواعد الهاتف)
            if rec.mobile:
                if not re.match(r'^\+?[\d\s\-\(\)]+$', rec.mobile):
                    raise ValidationError("❌ خطأ: حقل الجوال يجب أن يحتوي على أرقام فقط!")
                    
            # 3. التحقق من رقم الهوية (أرقام صافية 100% فقط)
            if rec.id_number: 
                # نحوله لـ String أولاً لتجنب أي أخطاء، ثم نتأكد أنه أرقام فقط
                if not str(rec.id_number).isdigit():
                    raise ValidationError("❌ خطأ: رقم الهوية يجب أن يكون أرقاماً فقط بدون أي حروف أو مسافات!")

        
