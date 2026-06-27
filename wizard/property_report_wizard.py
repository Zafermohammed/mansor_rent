from odoo import models, fields, api

class PropertyReportWizard(models.TransientModel):
    _name = 'property.report.wizard'
    _description = 'Property Report Wizard'

    report_type = fields.Selection([
        ('contracts', 'تقرير العقود الإيجارية'),
        ('units', 'تقرير الوحدات العقارية'),
        ('tenant_payments', 'تقرير سداد وتغطية المستأجرين'),
    ], string='نوع التقرير المطلوب', required=True, default='contracts')

    building_id = fields.Many2one('property.building', string='تصفية بالمبنى (اختياري)')
    
    contract_state = fields.Selection([
        ('all', 'جميع الحالات'),
        ('active', 'نشط فقط'),
        ('expired', 'منتهي فقط'),
        ('draft', 'مسودة'),
        ('cancelled', 'ملغي')
    ], string='حالة العقد', default='all')

    unit_state = fields.Selection([
        ('all', 'جميع الحالات'),
        ('available', 'شاغرة فقط'),
        ('rented', 'مؤجرة فقط'),
        ('reserved', 'محجوزة'),
        ('maintenance', 'تحت الصيانة')
    ], string='حالة الوحدة', default='all')

    def action_print_report(self):
        """الدالة المسؤولة عن تجميع البيانات وطباعة ملف الـ PDF"""
        domain = []
        # إذا اختار مبنى معين، نفلتر النتائج بناءً عليه
        if self.building_id:
            domain.append(('building_id', '=', self.building_id.id))

        if self.report_type == 'contracts':
            if self.contract_state != 'all':
                domain.append(('state', '=', self.contract_state))
            
            records = self.env['property.contract'].search(domain)
            # استدعاء ملف الـ XML الخاص بطباعة العقود الذي صممناه سابقاً
            return self.env.ref('mansor_rent.action_report_contracts_list').report_action(records)
            
        elif self.report_type == 'units':
            if self.unit_state != 'all':
                domain.append(('state', '=', self.unit_state))
            
            records = self.env['property.unit'].search(domain)
            # استدعاء ملف الـ XML الخاص بطباعة الوحدات الذي صممناه سابقاً
            return self.env.ref('mansor_rent.action_report_units_list').report_action(records)
            
        elif self.report_type == 'tenant_payments':
            if self.contract_state != 'all':
                domain.append(('state', '=', self.contract_state))
            
            # جلب العقود لطباعة التقرير الجديد للسداد
            records = self.env['property.contract'].search(domain)
            return self.env.ref('mansor_rent.action_report_tenant_payments').report_action(records)
