from odoo import models, api

class PropertyDashboard(models.AbstractModel):
    _name = 'property.dashboard'
    _description = 'Property Dashboard Statistics'

    @api.model
    def get_statistics(self):
        # 1. العقود (نشطة، ملغية، منتهية)
        Contract = self.env['property.contract']
        contracts_active = Contract.search_count([('state', '=', 'active')]) # عدل 'active' حسب الحالة الفعلية عندك
        contracts_cancelled = Contract.search_count([('state', '=', 'cancelled')])
        contracts_expired = Contract.search_count([('state', '=', 'expired')])
        contracts_draft = Contract.search_count([('state', '=', 'draft')])
        contracts_total = contracts_active + contracts_cancelled + contracts_expired + contracts_draft
        
        # 2. الوحدات (مؤجرة، شاغرة، محجوزة)
        Unit = self.env['property.unit']
        units_rented = Unit.search_count([('state', '=', 'rented')]) # عدل الحالات حسب الموديل
        units_available = Unit.search_count([('state', '=', 'available')])
        units_reserved = Unit.search_count([('state', '=', 'reserved')])
        units_maintenance = Unit.search_count([('state', '=', 'maintenance')])
        units_total = units_rented + units_available + units_reserved + units_maintenance

        # 3. فواتير العملاء (مدفوعة، غير مدفوعة)
        Move = self.env['account.move']
        cust_inv_paid = Move.search_count([('move_type', '=', 'out_invoice'), ('payment_state', 'in', ['paid', 'in_payment'])])
        cust_inv_unpaid = Move.search_count([('move_type', '=', 'out_invoice'), ('payment_state', 'in', ['not_paid', 'partial']), ('state', '=', 'posted')])
        cust_inv_total = cust_inv_paid + cust_inv_unpaid

        # 4. فواتير الملاك (مدفوعة، غير مدفوعة) 
        OwnerStatement = self.env['property.owner.statement']
        all_owner_statements = OwnerStatement.search([])
        owner_stat_total = len(all_owner_statements)
        owner_stat_paid = len(all_owner_statements.filtered(lambda s: s.state == 'paid'))
        owner_stat_unpaid = len(all_owner_statements.filtered(lambda s: s.state in ['draft', 'partial']))

        # باقي الإحصائيات العادية
        buildings_count = self.env['property.building'].search_count([])
        owners_count = self.env['res.partner'].search_count([('partner_type', '=', 'owner')])
        tenants_count = self.env['res.partner'].search_count([('partner_type', '=', 'tenant')])
        reservations_count = self.env['property.reserve'].search_count([])
        maintenance_count = self.env['maintenance.request'].search_count([]) if 'maintenance.request' in self.env else 0

        return {
            'buildings': buildings_count,
            'owners': owners_count,
            'tenants': tenants_count,
            'reservations': reservations_count,
            'maintenance': maintenance_count,
            # الحقول المحدثة
            'contracts': {
                'total': contracts_total,
                'active': contracts_active,
                'cancelled': contracts_cancelled,
                'expired': contracts_expired,
                'draft' : contracts_draft
            },
            'units': {
                'total': units_total,
                'rented': units_rented,
                'available': units_available,
                'reserved': units_reserved,
                'maintenance' : units_maintenance 
            },
            'customer_invoices': {
                'total': cust_inv_total,
                'paid': cust_inv_paid,
                'unpaid': cust_inv_unpaid,
            },
            'owner_statements': {
                'total': owner_stat_total,
                'paid': owner_stat_paid,
                'unpaid': owner_stat_unpaid,
            }
        }
    
    @api.model
    def get_reports_data(self, filters=None):
        """ الإصدار الاحترافي V4: ذكاء الأعمال المتقدم (الطباعة الذكية والماليات) """
        filters = filters or {}
        building_id = filters.get('building_id', 'all')
        unit_id = filters.get('unit_id', 'all')
        tenant_id = filters.get('tenant_id', 'all')
        owner_id = filters.get('owner_id', 'all')

        Contract = self.env['property.contract']
        Unit = self.env['property.unit']
        Building = self.env['property.building']
        OwnerStatement = self.env['property.owner.statement']
        Partner = self.env['res.partner']
        Maintenance = self.env.get('maintenance.request')

        # 1. سحب بيانات القوائم المنسدلة
        buildings_list = Building.search_read([], ['id', 'name'])
        units_list = Unit.search_read([], ['id', 'name'])
        
        tenant_ids = Contract.search([]).mapped('tenant_id.id')
        tenants_list = Partner.search_read([('id', 'in', tenant_ids)], ['id', 'name']) if tenant_ids else []
        
        owner_ids = OwnerStatement.search([]).mapped('owner_id.id')
        owners_list = Partner.search_read([('id', 'in', owner_ids)], ['id', 'name']) if owner_ids else []

        # 2. قواعد التصفية المتقاطعة (Cross-Filtering Domains)
        domain_contract = []
        domain_unit = []
        domain_owner = []
        
        if building_id != 'all':
            b_id = int(building_id)
            domain_contract.append(('building_id', '=', b_id))
            domain_unit.append(('building_id', '=', b_id))
            domain_owner.append(('contract_id.building_id', '=', b_id))
            
        if unit_id != 'all':
            u_id = int(unit_id)
            domain_contract.append(('unit_id', '=', u_id))
            domain_unit.append(('id', '=', u_id))
            domain_owner.append(('contract_id.unit_id', '=', u_id))
            
        if tenant_id != 'all':
            t_id = int(tenant_id)
            domain_contract.append(('tenant_id', '=', t_id))
            domain_owner.append(('contract_id.tenant_id', '=', t_id))
            t_units = Contract.search([('tenant_id', '=', t_id)]).mapped('unit_id.id')
            domain_unit.append(('id', 'in', t_units if t_units else [0]))
            
        if owner_id != 'all':
            o_id = int(owner_id)
            domain_owner.append(('owner_id', '=', o_id))
            o_statements = OwnerStatement.search([('owner_id', '=', o_id)])
            
            o_contracts = o_statements.mapped('contract_id.id')
            domain_contract.append(('id', 'in', o_contracts if o_contracts else [0]))
            o_units = o_statements.mapped('contract_id.unit_id.id')
            domain_unit.append(('id', 'in', o_units if o_units else [0]))

        # 3. حسابات الإحصائيات مع الفلترة

        # --- إحصائيات العقود ---
        contracts_active = Contract.search_count(domain_contract + [('state', '=', 'active')])
        contracts_expired = Contract.search_count(domain_contract + [('state', '=', 'expired')])
        contracts_cancelled = Contract.search_count(domain_contract + [('state', '=', 'cancelled')])
        contracts_draft = Contract.search_count(domain_contract + [('state', '=', 'draft')])
        
        fin_domain = domain_contract + [('state', '!=', 'cancelled')]
        financials = Contract.read_group(fin_domain, ['rent_amount', 'commission_amount', 'vat_amount'], [])
        total_rent = financials[0]['rent_amount'] if financials else 0
        total_commission = financials[0]['commission_amount'] if financials else 0
        total_vat = financials[0]['vat_amount'] if financials else 0

        # --- إحصائيات الوحدات (نسب الإشغال + سجل التأجير) ---
        units_available = Unit.search_count(domain_unit + [('state', '=', 'available')])
        units_rented = Unit.search_count(domain_unit + [('state', '=', 'rented')])
        units_reserved = Unit.search_count(domain_unit + [('state', '=', 'reserved')])
        units_maintenance = Unit.search_count(domain_unit + [('state', '=', 'maintenance')])

        unit_contracts = Contract.read_group(domain_contract, ['unit_id'], ['unit_id'])
        unit_contracts = sorted(unit_contracts, key=lambda x: x['unit_id_count'], reverse=True)[:5]
        unit_history_labels = [u['unit_id'][1] if u['unit_id'] else 'غير محدد' for u in unit_contracts]
        unit_history_counts = [u['unit_id_count'] for u in unit_contracts]

        # --- إحصائيات المستأجرين ---
        active_tenants = Contract.search(domain_contract + [('state', '=', 'active')]).mapped('tenant_id')
        expired_tenants = Contract.search(domain_contract + [('state', '=', 'expired')]).mapped('tenant_id')

        # --- إحصائيات الملاك (ماليات حقيقية + حالات) ---
        owner_stmts = OwnerStatement.search(domain_owner)
        paid_statements = len(owner_stmts.filtered(lambda s: s.state == 'paid'))
        draft_statements = len(owner_stmts.filtered(lambda s: s.state == 'draft'))
        partial_statements = len(owner_stmts.filtered(lambda s: s.state == 'partial'))
        
        total_net = sum(owner_stmts.mapped('net_amount'))
        total_residual = sum(owner_stmts.mapped('residual_amount'))
        total_paid = total_net - total_residual

        # --- إحصائيات المباني (عدد المستأجرين النشطين في كل مبنى) ---
        active_contracts_for_b = Contract.search(domain_contract + [('state', '=', 'active')])
        b_tenants = {}
        for c in active_contracts_for_b:
            b_name = c.building_id.name if c.building_id else 'مباني غير محددة'
            if b_name not in b_tenants:
                b_tenants[b_name] = set()
            b_tenants[b_name].add(c.tenant_id.id)
            
        building_labels = list(b_tenants.keys())
        building_counts = [len(v) for v in b_tenants.values()]

        # --- إحصائيات الصيانة الديناميكية ---
        maintenance_labels = []
        maintenance_counts = []
        if Maintenance is not None:
            m_groups = Maintenance.read_group([], ['stage_id'], ['stage_id'])
            for m in m_groups:
                maintenance_labels.append(m['stage_id'][1] if m['stage_id'] else 'طلب جديد')
                maintenance_counts.append(m['stage_id_count'])

        # 4. إرجاع البيانات + الـ Active IDs للطباعة الذكية
        return {
            'active_ids': {
                'contracts': Contract.search(domain_contract).ids,
                'units': Unit.search(domain_unit).ids,
                'tenants': Contract.search(domain_contract).mapped('tenant_id.id'),
                'owners': owner_stmts.mapped('owner_id.id'),
                'buildings': Building.search([]).ids,
                'maintenance': Maintenance.search([]).ids if Maintenance else []
            },
            'dropdowns': {
                'buildings': buildings_list,
                'units': units_list,
                'tenants': tenants_list,
                'owners': owners_list
            },
            'contracts': {
                'states': [contracts_active, contracts_expired, contracts_draft, contracts_cancelled],
                'financials': [total_rent, total_commission, total_vat]
            },
            'units': {
                'states': [units_rented, units_available, units_reserved, units_maintenance],
                'history_labels': unit_history_labels,
                'history_data': unit_history_counts
            },
            'tenants': {
                'states': [len(active_tenants), len(expired_tenants)]
            },
            'owners': {
                'states': [paid_statements, partial_statements, draft_statements],
                'financials': [total_net, total_paid, total_residual]
            },
            'buildings': {
                'labels': building_labels,
                'data': building_counts
            },
            'maintenance': {
                'labels': maintenance_labels,
                'data': maintenance_counts
            }
        }


