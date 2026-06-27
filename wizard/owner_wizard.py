from odoo import models, fields, _
from odoo.exceptions import UserError


class OwnerPaymentWizard(models.TransientModel):
    _name = 'owner.payment.wizard'
    _description = 'Owner Payment Wizard'

    statement_id = fields.Many2one(
        'property.owner.statement',
        required=True
    )

    owner_id = fields.Many2one(
        related='statement_id.owner_id',
        store=True
    )

    amount = fields.Monetary(
        string='Payment Amount',
        required=True
    )

    journal_id = fields.Many2one(
        'account.journal',
        domain="[('type','in',('cash','bank'))]",
        required=True
    )

    currency_id = fields.Many2one(
        related='statement_id.currency_id'
    )

    def action_confirm_payment(self):
        self.ensure_one()
        statement = self.statement_id 

        

        if self.amount <= 0:
            raise UserError(_("Payment amount must be greater than zero."))

        if self.amount > statement.amount_residual:
            raise UserError(_("Amount exceeds remaining balance."))
        
        owner_payable_account = statement.contract_id._get_setting_account('property.owner_payable_account_id')

        # Create payment entry
        move = self.env['account.move'].create({
            'move_type': 'entry',
            'date': fields.Date.context_today(self),
            'journal_id': self.journal_id.id,
            'line_ids': [
                # Owner Payable
                (0, 0, {
                    'partner_id': statement.owner_id.id,
                    'account_id': owner_payable_account.id,
                    'debit': self.amount,
                    'credit': 0.0,
                }),
                # Cash / Bank
                (0, 0, {
                    'account_id': self.journal_id.default_account_id.id,
                    'credit': self.amount,
                    # 'debit': 0.0,
                }),
            ]
        })

        move.action_post()

        owner_payable_account = statement.contract_id._get_setting_account('property.owner_payable_account_id')

        payable_lines = move.line_ids.filtered(lambda l: l.account_id.id == owner_payable_account.id)

        settlement_move = statement.invoice_id.owner_bill_id

        if settlement_move:
            settlement_lines = settlement_move.line_ids.filtered(lambda l: l.account_id.id == owner_payable_account.id)

        (payable_lines + settlement_lines).reconcile()


        # statement.credit += self.amount
        # statement.payment_move_id = move.id
