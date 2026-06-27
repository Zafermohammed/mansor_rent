# -*- coding: utf-8 -*-
from odoo import models, fields, api
from odoo.exceptions import UserError


class ContractSummaryReportWizard(models.TransientModel):
    """معالج تقرير عقود الإيجار الشامل"""
    _name = 'contract.summary.report.wizard'
    _description = 'Contract Summary Report Wizard'

    state_filter = fields.Selection([
        ('all', 'جميع العقود'),
        ('active', 'العقود السارية'),
        ('expired', 'العقود المنتهية'),
        ('cancelled', 'العقود الملغية'),
        ('draft', 'مسودات'),
    ], string='حالة العقد', default='all', required=True)

    date_from = fields.Date(string='من تاريخ')
    date_to = fields.Date(string='إلى تاريخ')

    building_id = fields.Many2one('property.building', string='المبنى (اختياري)')
    owner_id = fields.Many2one(
        'res.partner', string='المالك (اختياري)',
        domain="[('partner_type', '=', 'owner')]"
    )

    def _get_contracts(self):
        domain = []
        if self.state_filter != 'all':
            domain.append(('state', '=', self.state_filter))
        # Date range: contract overlaps with the selected period
        if self.date_from:
            domain.append(('end_date', '>=', self.date_from))
        if self.date_to:
            domain.append(('start_date', '<=', self.date_to))
        if self.building_id:
            domain.append(('building_id', '=', self.building_id.id))
        # Owner filter via building relationship
        if self.owner_id:
            domain.append(('building_id.owner_id', '=', self.owner_id.id))
        return self.env['property.contract'].search(domain, order='state, start_date desc')

    def action_print_pdf(self):
        contracts = self._get_contracts()
        if not contracts:
            raise UserError("لا توجد عقود تطابق معايير البحث المحددة.")
        return self.env.ref('mansor_rent.action_report_contracts_summary').report_action(self)

    def action_export_excel(self):
        contracts = self._get_contracts()
        if not contracts:
            raise UserError("لا توجد عقود تطابق معايير البحث المحددة.")
        # Build Excel data using xlwt/xlsxwriter via Odoo's built-in mechanism
        return {
            'type': 'ir.actions.act_url',
            'url': f'/web/binary/download_contracts_excel?wizard_id={self.id}',
            'target': 'new',
        }

    def action_preview(self):
        contracts = self._get_contracts()
        if not contracts:
            raise UserError("لا توجد عقود تطابق معايير البحث المحددة.")
        return {
            'name': 'تقرير عقود الإيجار',
            'type': 'ir.actions.act_window',
            'res_model': 'property.contract',
            'view_mode': 'list,form',
            'domain': [('id', 'in', contracts.ids)],
            'context': {'create': False},
        }


class BuildingStatusReportWizard(models.TransientModel):
    """معالج تقرير حالة المباني والوحدات"""
    _name = 'building.status.report.wizard'
    _description = 'Building Status Report Wizard'

    report_type = fields.Selection([
        ('single', 'مبنى واحد'),
        ('all', 'جميع المباني'),
    ], string='نوع التقرير', default='single', required=True)

    building_id = fields.Many2one(
        'property.building', string='المبنى',
    )
    include_maintenance = fields.Boolean(
        string='تضمين مصروفات الصيانة', default=True
    )
    include_vacant = fields.Boolean(
        string='تضمين الوحدات الشاغرة', default=True
    )
    include_rented = fields.Boolean(
        string='تضمين الوحدات المؤجرة', default=True
    )

    @api.onchange('report_type')
    def _onchange_report_type(self):
        if self.report_type == 'all':
            self.building_id = False

    def _validate(self):
        if self.report_type == 'single' and not self.building_id:
            raise UserError("الرجاء اختيار مبنى لإنشاء التقرير.")

    def action_print_pdf(self):
        self._validate()
        return self.env.ref('mansor_rent.action_report_building_status').report_action(self)

    def action_export_excel(self):
        self._validate()
        return {
            'type': 'ir.actions.act_url',
            'url': f'/web/binary/download_buildings_excel?wizard_id={self.id}',
            'target': 'new',
        }

    def _get_buildings(self):
        if self.report_type == 'all':
            return self.env['property.building'].search([], order='name')
        return self.building_id

    def _get_maintenance_data(self, building):
        """جلب بيانات الصيانة لمبنى معين"""
        requests = self.env['maintenance.request'].search([
            '|',
            ('building_id', '=', building.id),
            ('unit_id.building_id', '=', building.id),
        ], order='create_date desc')
        return requests


class FinancialReportWizard(models.TransientModel):
    """معالج تقرير الإيرادات والمصروفات"""
    _name = 'financial.report.wizard'
    _description = 'Financial Report Wizard'

    report_target = fields.Selection([
        ('company', 'تقرير الإيرادات الداخلية (للشركة)'),
        ('owner', 'تقرير تصفية حساب (للمالك)'),
    ], string='الجهة الموجه لها التقرير', default='company', required=True)

    report_level = fields.Selection([
        ('building', 'على مستوى المبنى'),
        ('unit', 'على مستوى الوحدة'),
    ], string='مستوى التقرير', default='building', required=True)

    building_id = fields.Many2one('property.building', string='المبنى', required=True)
    unit_id = fields.Many2one(
        'property.unit', string='الوحدة',
        domain="[('building_id', '=', building_id)]"
    )
    date_from = fields.Date(
        string='من تاريخ',
        default=lambda self: fields.Date.today().replace(month=1, day=1)
    )
    date_to = fields.Date(
        string='إلى تاريخ',
        default=fields.Date.today
    )

    # Computed summary fields for on-screen display
    total_rent = fields.Float(string='إيراد الإيجار', compute='_compute_financials')
    total_insurance = fields.Float(string='رسوم التأمين', compute='_compute_financials')
    total_water = fields.Float(string='رسوم المياه', compute='_compute_financials')
    total_commission = fields.Float(string='رسوم السعي والحجز', compute='_compute_financials')
    total_maintenance_revenue = fields.Float(string='إيرادات الصيانة', compute='_compute_financials')
    total_other = fields.Float(string='إيرادات أخرى', compute='_compute_financials')
    
    total_income = fields.Float(string='إجمالي الإيرادات', compute='_compute_financials')
    total_expense = fields.Float(string='إجمالي المصروفات (الصيانة)', compute='_compute_financials')
    net_profit = fields.Float(string='صافي النتيجة', compute='_compute_financials')

    @api.onchange('report_level')
    def _onchange_report_level(self):
        if self.report_level == 'building':
            self.unit_id = False

    @api.depends('building_id', 'unit_id', 'date_from', 'date_to', 'report_level', 'report_target')
    def _compute_financials(self):
        for rec in self:
            if not rec.building_id:
                rec.total_rent = 0
                rec.total_insurance = 0
                rec.total_water = 0
                rec.total_commission = 0
                rec.total_maintenance_revenue = 0
                rec.total_other = 0
                rec.total_income = 0
                rec.total_expense = 0
                rec.net_profit = 0
                continue

            # Build invoice domain (ONLY PAID OR IN_PAYMENT)
            inv_domain = [
                ('move_type', '=', 'out_invoice'),
                ('state', '=', 'posted'),
                ('payment_state', 'in', ['in_payment', 'paid']),
                ('invoice_date', '>=', rec.date_from),
                ('invoice_date', '<=', rec.date_to),
                ('building_id', '=', rec.building_id.id),
            ]
            if rec.report_level == 'unit' and rec.unit_id:
                inv_domain.append(('unit_id', '=', rec.unit_id.id))

            invoices = rec.env['account.move'].search(inv_domain)
            
            rent = 0.0
            insurance = 0.0
            water = 0.0
            commission = 0.0
            other = 0.0

            for inv in invoices:
                for line in inv.invoice_line_ids:
                    # Only consider lines that contribute to the untaxed amount
                    if line.display_type not in (False, 'product'):
                        continue
                    
                    name = (line.name or '').lower()
                    amt = line.price_subtotal
                    
                    if 'installment' in name or 'إيجار' in name or 'ايجار' in name or 'دفعة' in name:
                        rent += amt
                    elif 'تأمين' in name or 'insurance' in name or 'تامين' in name:
                        insurance += amt
                    elif 'water' in name or 'مياه' in name:
                        water += amt
                    elif 'سعي' in name or 'عمولة' in name or 'حجز' in name or 'booking' in name or 'commission' in name:
                        commission += amt
                    else:
                        other += amt

            # Add commissions from owner statements as well (if any)
            stmt_domain = [
                ('contract_id.building_id', '=', rec.building_id.id),
                ('date', '>=', rec.date_from),
                ('date', '<=', rec.date_to),
            ]
            if rec.report_level == 'unit' and rec.unit_id:
                stmt_domain.append(('contract_id.unit_id', '=', rec.unit_id.id))
            statements = rec.env['property.owner.statement'].search(stmt_domain)
            stmt_commission = sum(statements.mapped('commission_amount'))
            commission += stmt_commission

            total_inc = rent + insurance + water + commission + other

            # Maintenance costs
            maint_domain = [
                ('is_maintenance_done', '=', True),
                ('total_cost', '>', 0),
            ]
            if rec.report_level == 'unit' and rec.unit_id:
                maint_domain.append(('unit_id', '=', rec.unit_id.id))
            else:
                maint_domain += ['|',
                    ('building_id', '=', rec.building_id.id),
                    ('unit_id.building_id', '=', rec.building_id.id),
                ]
            maintenance_reqs = rec.env['maintenance.request'].search(maint_domain)
            total_maint = sum(maintenance_reqs.mapped('total_cost'))

            rec.total_rent = rent
            rec.total_insurance = insurance
            rec.total_water = water
            rec.total_commission = commission
            rec.total_other = other

            if rec.report_target == 'company':
                rec.total_maintenance_revenue = total_maint
                rec.total_income = total_inc + total_maint
                rec.total_expense = 0
                rec.net_profit = rec.total_income
            else: # Owner
                rec.total_maintenance_revenue = 0
                rec.total_income = total_inc
                rec.total_expense = total_maint
                rec.net_profit = total_inc - total_maint

    def action_print_pdf(self):
        if not self.building_id:
            raise UserError("الرجاء اختيار مبنى.")
        return self.env.ref('mansor_rent.action_report_financial').report_action(self)

    def action_export_excel(self):
        if not self.building_id:
            raise UserError("الرجاء اختيار مبنى.")
        return {
            'type': 'ir.actions.act_url',
            'url': f'/web/binary/download_financial_excel?wizard_id={self.id}',
            'target': 'new',
        }
