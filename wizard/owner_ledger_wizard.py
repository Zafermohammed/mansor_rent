from odoo import models, fields, api, _

class OwnerLedgerWizard(models.TransientModel):
    _name = 'owner.ledger.wizard'
    _description = 'Owner Ledger Wizard'

    owner_id = fields.Many2one('res.partner', string="المالك", required=True, domain="[('partner_type', '=', 'owner')]")
    date_from = fields.Date(string="من تاريخ")
    date_to = fields.Date(string="إلى تاريخ")

    def action_print_report(self):
        self.ensure_one()
        data = {
            'ids': self.ids,
            'model': self._name,
            'form': {
                'owner_id': self.owner_id.id,
                'owner_name': self.owner_id.name,
                'date_from': self.date_from,
                'date_to': self.date_to,
            },
        }
        return self.env.ref('mansor_rent.action_report_owner_ledger').report_action(self, data=data)
