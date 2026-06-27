/** @odoo-module **/
import { registry } from "@web/core/registry";
import { useService } from "@web/core/utils/hooks";
import { Component, onWillStart, useState } from "@odoo/owl";

export class EstateDashboard extends Component {
    setup() {
        this.orm = useService("orm");
        this.actionService = useService("action");
        this.state = useState({
            statistics: {
                contracts: {}, units: {}, customer_invoices: {}, owner_statements: {}
            }
        });

        onWillStart(async () => {
            await this.fetchStatistics();
        });
    }

    async fetchStatistics() {
        const result = await this.orm.call(
            "property.dashboard",
            "get_statistics",
            []
        );
        this.state.statistics = result;
    }

    // دالة فتح الشاشة، تم تعديلها لتفتح الـ Kanban أولاً!
    openView(model, title, domain = []) {
        this.actionService.doAction({
            type: "ir.actions.act_window",
            name: title,
            res_model: model,
            // وضعنا الـ kanban في البداية ليفتح كخيار افتراضي
            views: [[false, "kanban"], [false, "list"], [false, "form"]],
            domain: domain,
            target: "current",
        });
    }
    
    // دوال الضغط
    openBuildings() { this.openView('property.building', 'المباني'); }
    openUnits() { this.openView('property.unit', 'الوحدات'); }
    openContracts() { this.openView('property.contract', 'العقود'); }
    openReservations() { this.openView('property.reserve', 'الحجوزات'); }
    openOwnerStatements() { this.openView('property.owner.statement', 'فواتير الملاك'); }
    openCustomerInvoices() { this.openView('account.move', 'فواتير العملاء', [['move_type', '=', 'out_invoice']]); }

    // هذه الدوال تفتح الـ Actions الجاهزة الخاصة بك، إذا كانت تفتح على List يمكنك تعديل الـ Action من إعدادات أودو
    openOwners() { this.actionService.doAction("mansor_rent.action_property_owners"); }
    openTenants() { this.actionService.doAction("mansor_rent.action_property_renters"); }
    openMaintenance() { this.openView('maintenance.request', 'طلبات الصيانة'); }
    // openReportsWizard() {this.actionService.doAction("mansor_rent.action_reports_dashboard_client");}


}

EstateDashboard.template = "mansor_rent.DashboardTemplate";
registry.category("actions").add("estate_dashboard_action", EstateDashboard);
