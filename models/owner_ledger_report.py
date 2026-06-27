from odoo import models, api, _

class OwnerLedgerReport(models.AbstractModel):
    _name = 'report.mansor_rent.report_owner_ledger_template'
    _description = 'Owner Ledger Report Model'

    @api.model
    def _get_report_values(self, docids, data=None):
        owner_id = False
        date_from = False
        date_to = False
        
        if data and data.get('form'):
            owner_id = data['form'].get('owner_id')
            date_from = data['form'].get('date_from')
            date_to = data['form'].get('date_to')
        elif docids:
            docs = self.env['owner.ledger.wizard'].browse(docids)
            if docs and docs.exists():
                wizard = docs[0]
                owner_id = wizard.owner_id.id
                date_from = wizard.date_from
                date_to = wizard.date_to
        
        # Ensure owner_id is an integer (in case it is [id, name])
        if isinstance(owner_id, list) or isinstance(owner_id, tuple):
            owner_id = owner_id[0]
            
        if getattr(owner_id, 'id', False):
            owner_id = owner_id.id
            
        if getattr(owner_id, '_name', False):
            owner_id = owner_id.id

        if not owner_id:
            raise ValueError("لا يوجد مالك محدد لطباعة كشف الحساب.")
        
        domain = [
            ('partner_id', '=', owner_id),
            ('parent_state', '=', 'posted'),
            ('account_id.account_type', 'in', ['liability_payable', 'asset_receivable']),
        ]
        
        # Calculate initial balance
        init_domain = domain.copy()
        if date_from:
            init_domain.append(('date', '<', date_from))
        
        init_lines = self.env['account.move.line'].search(init_domain)
        init_balance = sum(init_lines.mapped('credit')) - sum(init_lines.mapped('debit'))
        
        # Get lines for the period
        period_domain = domain.copy()
        if date_from:
            period_domain.append(('date', '>=', date_from))
        if date_to:
            period_domain.append(('date', '<=', date_to))
            
        lines = self.env['account.move.line'].search(period_domain, order='date asc, id asc')
        
        report_lines = []
        running_balance = init_balance
        
        for line in lines:
            running_balance += (line.credit - line.debit)
            move = line.move_id
            
            # Safe string extraction
            try:
                line_name = str(line.name) if line.name else ''
                move_name = str(move.name) if move.name else ''
                desc = line_name or move_name or ''
                
                # كلمات مفتاحية لتصنيف العمولة والصيانة
                commission_keywords = ['عمولة', 'إدارة', 'commission', 'management fee', 'رسوم إدارة', 'استقطاع إدارة']
                maintenance_keywords = ['صيانة', 'إصلاح', 'maintenance', 'تصليح', 'أعمال صيانة', 'طلب صيانة']
                
                def has_keyword(text, keywords):
                    text_lower = text.lower() if text else ''
                    return any(kw.lower() in text_lower for kw in keywords)
                
                # استخراج الوصف الكامل من أسطر الفاتورة
                full_invoice_desc = ""
                if move.invoice_line_ids:
                    all_names = []
                    for il in move.invoice_line_ids:
                        if il.name:
                            all_names.append(str(il.name))
                    full_invoice_desc = " | ".join(all_names)
                
                if move.move_type in ['out_invoice', 'in_invoice', 'out_refund', 'in_refund']:
                    # تحديد نوع الفاتورة بناءً على محتواها
                    check_text = full_invoice_desc or desc or move_name
                    
                    if has_keyword(check_text, commission_keywords):
                        # فاتورة عمولة إدارة
                        desc = "استقطاع عمولة إدارة الأملاك - " + move_name
                    elif has_keyword(check_text, maintenance_keywords):
                        # فاتورة صيانة - نجيب وصف العمل
                        work_desc = full_invoice_desc[:70] + "..." if len(full_invoice_desc) > 70 else full_invoice_desc
                        desc = "رسوم صيانة: " + (work_desc or move_name)
                    else:
                        # فاتورة عامة
                        invoice_text = full_invoice_desc[:60] + "..." if len(full_invoice_desc) > 60 else full_invoice_desc
                        desc = "فاتورة إيراد: " + (invoice_text or move_name)
                    
                elif move.move_type == 'entry':
                    # إذا كانت دفعة أو قيد تسوية
                    if line.journal_id.type in ['bank', 'cash']:
                        if line.debit > 0:
                            desc = "سداد دفعة للمالك (صرف) - " + move_name
                        else:
                            desc = "استلام دفعة (قبض) - " + move_name
                    else:
                        # قيود يومية عامة (تسويات)
                        if has_keyword(desc, commission_keywords):
                            desc = "تسوية عمولة إدارة الأملاك - " + move_name
                        elif has_keyword(desc, maintenance_keywords) or 'مقاصة' in desc:
                            desc = "تسوية أعمال الصيانة - " + move_name
                        elif 'صافي مستحقات المالك' in desc or 'تسوية مالك للفاتورة' in desc:
                            ref = str(move.ref) if move.ref else move_name
                            desc = "إثبات مستحقات المالك - " + ref
                        elif 'سداد وتسوية فاتورة العمولة' in desc:
                            desc = "تسوية عمولة الإدارة من رصيد المالك"
                        elif 'حسم فواتير مستحقة' in desc or 'خصم' in desc:
                            desc = "خصم من رصيد المالك - " + move_name
                        elif 'Manual Payment' in desc or 'دفعة' in desc:
                            desc = "سداد دفعة للمالك (صرف) - " + move_name
                
                # تنظيف: إذا كان الوصف لا يزال مجرد رقم فاتورة
                if desc == move_name and move_name.startswith('INV/'):
                    desc = "فاتورة رقم " + move_name
                    
            except Exception:
                desc = "حركة مالية - " + str(line.id)

            report_lines.append({
                'date': line.date,
                'name': desc,
                'ref': move.ref or '',
                'debit': line.debit,
                'credit': line.credit,
                'balance': running_balance,
            })
            
        total_debit = sum(l['debit'] for l in report_lines)
        total_credit = sum(l['credit'] for l in report_lines)
        closing_balance = report_lines[-1]['balance'] if report_lines else init_balance

        return {
            'doc_ids': docids,
            'doc_model': 'owner.ledger.wizard',
            'docs': self.env['res.partner'].browse(owner_id),
            'data': data,
            'init_balance': init_balance,
            'report_lines': report_lines,
            'total_debit': total_debit,
            'total_credit': total_credit,
            'closing_balance': closing_balance,
        }
