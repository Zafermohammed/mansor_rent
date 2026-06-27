{
    'name' : "Property Management",
    'category' : "",
    'depends' : ['base', 'account', 'maintenance', 'mail'],
    'summary' : "",
    'description' : "",
    'data' : [
        'security/ir.model.access.csv',
        'data/cron.xml',
        
        'reports/report_contract.xml',
        'reports/property_reports.xml',
        'reports/property_reports_extra.xml',
        'reports/report_owner_ledger.xml',
        'reports/report_contracts_summary.xml',
        'reports/report_building_status.xml',
        'reports/report_financial.xml',
        'reports/report_tenant_payments.xml',
        
        'views/menu_root.xml',
        'views/dashboard_action.xml',
        
        'views/reservation_sequence.xml',
        'views/property_analytics.xml',
        
        'views/tenant_view.xml',
        'views/contract_view.xml',
        'views/building_view.xml',
        'views/unit_view.xml',
        'views/reserve_views.xml',
        'views/setting_view.xml',
        
        'views/owner_statement_views.xml',
        'views/owner_wizard_views.xml',
        'views/maintenance_views.xml',
        'views/contract_cancel_wizard.xml',
        'views/property_report_wizard_views.xml',

        'views/report_wizards_views.xml',
        'views/owner_ledger_wizard_views.xml',
        'views/owner_view.xml',
        
        'views/menus.xml',
    ],

    'assets' : {
        'web.assets_backend' : [
            'mansor_rent/static/src/css/style.scss',

            'mansor_rent/static/src/js/dashboard.js',
            'mansor_rent/static/src/xml/dashboard.xml',
            'mansor_rent/static/src/css/dashboard.css',
            
            # 'mansor_rent/static/src/js/reports_dashboard.js',
            # 'mansor_rent/static/src/xml/reports_dashboard.xml',
            # 'mansor_rent/static/src/css/reports_dashboard.scss',

            
            
            
        ],
    },

    'application' : True
}

