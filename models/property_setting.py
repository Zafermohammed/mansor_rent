from odoo import models, fields

class PropertyConfigSettings(models.TransientModel):
    _inherit = 'res.config.settings'

    
    rent_clearing_account_id = fields.Many2one(
        'account.account',
        string='Rent Clearing Account',
        domain="[('account_type','=','asset_current')]",
        config_parameter='property.rent_clearing_account_id',
        default_model='account.account'

    )

    owner_payable_account_id = fields.Many2one(
        'account.account',
        string='Owner Payable Account',
        domain="[('account_type','=','liability_current')]",
        config_parameter='property.owner_payable_account_id' ,
        default_model='account.account'
    )

    commission_account_id = fields.Many2one(
        'account.account',
        string='Commission Account',
        domain="[('account_type','=','income')]",
        config_parameter='property.commission_account_id' , 
        default_model='account.account'
    )

    vat_account_id = fields.Many2one(
        'account.account',
        string='VAT Account',
        domain="[('account_type','=','liability_current')]",
        config_parameter='property.vat_account_id' , 
        default_model='account.account'
    )

    reservation_income_account_id = fields.Many2one(
        'account.account',
        string='Reservation Income Account',
        domain="[('account_type','=','income')]",
        config_parameter='property.reservation_income_account_id' , 
        default_model='account.account'
    )

    maintenance_income_account_id = fields.Many2one(
        'account.account',
        string='Maintenance Income Account',
        domain="[('account_type','=','income')]",
        config_parameter='property.maintenance_income_account_id' , 
        default_model='account.account'
    )

    settlement_account_id = fields.Many2one(
        'account.account',
        string='Maintenance Income Account',
        domain="[('account_type','=','income_other')]",
        config_parameter='property.settlement_account_id' , 
        default_model='account.account'
    )

    insurance_deposit_payable = fields.Many2one(
        'account.account',
        string='insurance Account',
        domain="[('account_type','=','liability_current')]",
        config_parameter='property.insurance_account_id', 
        default_model='account.account'
    )

    water_payable = fields.Many2one(
        'account.account',
        string='Water Account',
        domain="[('account_type','=','liability_current')]",
        config_parameter='property.water_account_id', 
        default_model='account.account'
    )