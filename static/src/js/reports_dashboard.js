// /** @odoo-module **/

// import { Component, onWillStart, onMounted, useState, useRef, onPatched } from "@odoo/owl";
// import { registry } from "@web/core/registry";
// import { useService } from "@web/core/utils/hooks";
// import { loadJS } from "@web/core/assets";

// export class ReportsDashboard extends Component {
//     setup() {
//         this.orm = useService("orm");
//         this.actionService = useService("action");
        
//         this.state = useState({
//             activeTab: 'contracts',
//             data: {},
//             filters: { building_id: 'all', unit_id: 'all', tenant_id: 'all', owner_id: 'all' }
//         });

//         this.contractsStateChartRef = useRef("contractsStateChart");
//         this.contractsFinancialsChartRef = useRef("contractsFinancialsChart");
//         this.unitsStateChartRef = useRef("unitsStateChart");
//         this.unitsHistoryChartRef = useRef("unitsHistoryChart");
//         this.tenantsChartRef = useRef("tenantsChart");
//         this.ownersChartRef = useRef("ownersChart");
//         this.ownersFinancialsChartRef = useRef("ownersFinancialsChart");
//         this.buildingsChartRef = useRef("buildingsChart");
//         this.maintenanceChartRef = useRef("maintenanceChart");
        
//         this.chartInstances = {};

//         onWillStart(async () => {
//             await loadJS("/web/static/lib/Chart/Chart.js"); 
//             await this.loadData();
//         });

//         onMounted(() => this.renderOrUpdateCharts());
//         onPatched(() => this.renderOrUpdateCharts());
//     }

//     async loadData() {
//         this.state.data = await this.orm.call("property.dashboard", "get_reports_data", [this.state.filters]);
//     }

//     async onChangeFilter(ev) {
//         this.state.filters[ev.target.name] = ev.target.value;
//         await this.loadData();
//     }

//     switchTab(tabName) {
//         this.state.activeTab = tabName;
//         Object.values(this.chartInstances).forEach(chart => { if (chart) chart.destroy(); });
//         this.chartInstances = {};
//     }

//     exitDashboard() {
//         // العودة خطوة للوراء في تاريخ المتصفح (سيعيدك للوحة التحكم الرئيسية مباشرة)
//         window.history.back();
//     }



//     renderOrUpdateCharts() {
//         if (!this.state.data || !this.state.data.contracts) return;

//         if (this.state.activeTab === 'contracts') {
//             if (this.contractsStateChartRef.el) {
//                 if (!this.chartInstances.cState) {
//                     this.chartInstances.cState = new Chart(this.contractsStateChartRef.el, {
//                         type: 'doughnut',
//                         data: {
//                             labels: ['نشط', 'منتهي', 'مسودة', 'ملغي'],
//                             datasets: [{
//                                 data: this.state.data.contracts.states,
//                                 backgroundColor: ['#22c55e', '#f59e0b', '#0ea5e9', '#ef4444']
//                             }]
//                         },
//                         options: { responsive: true, maintainAspectRatio: false }
//                     });
//                 } else {
//                     this.chartInstances.cState.data.datasets[0].data = this.state.data.contracts.states;
//                     this.chartInstances.cState.update();
//                 }
//             }

//             if (this.contractsFinancialsChartRef.el) {
//                 if (!this.chartInstances.cFin) {
//                     this.chartInstances.cFin = new Chart(this.contractsFinancialsChartRef.el, {
//                         type: 'bar',
//                         data: {
//                             labels: ['الإيجارات', 'العمولات', 'الضرائب'],
//                             datasets: [{ label: 'القيمة', data: this.state.data.contracts.financials, backgroundColor: ['#0ea5e9', '#8b5cf6', '#f43f5e'] }]
//                         },
//                         options: { responsive: true, maintainAspectRatio: false }
//                     });
//                 } else {
//                     this.chartInstances.cFin.data.datasets[0].data = this.state.data.contracts.financials;
//                     this.chartInstances.cFin.update();
//                 }
//             }
//         }

//         if (this.state.activeTab === 'units') {
//             if (this.unitsStateChartRef.el) {
//                 if (!this.chartInstances.uState) {
//                     this.chartInstances.uState = new Chart(this.unitsStateChartRef.el, {
//                         type: 'pie',
//                         data: {
//                             labels: ['مؤجرة', 'شاغرة', 'محجوزة', 'تحت الصيانة'],
//                             datasets: [{ data: this.state.data.units.states, backgroundColor: ['#0ea5e9', '#22c55e', '#f59e0b', '#64748b'] }]
//                         },
//                         options: { responsive: true, maintainAspectRatio: false }
//                     });
//                 } else {
//                     this.chartInstances.uState.data.datasets[0].data = this.state.data.units.states;
//                     this.chartInstances.uState.update();
//                 }
//             }
//             if (this.unitsHistoryChartRef.el) {
//                 if (!this.chartInstances.uHist) {
//                     this.chartInstances.uHist = new Chart(this.unitsHistoryChartRef.el, {
//                         type: 'bar',
//                         data: {
//                             labels: this.state.data.units.history_labels,
//                             datasets: [{ label: 'عدد مرات التأجير', data: this.state.data.units.history_data, backgroundColor: '#f59e0b' }]
//                         },
//                         options: { responsive: true, maintainAspectRatio: false }
//                     });
//                 } else {
//                     this.chartInstances.uHist.data.labels = this.state.data.units.history_labels;
//                     this.chartInstances.uHist.data.datasets[0].data = this.state.data.units.history_data;
//                     this.chartInstances.uHist.update();
//                 }
//             }
//         }

//         if (this.state.activeTab === 'tenants' && this.tenantsChartRef.el) {
//             if (!this.chartInstances.tState) {
//                 this.chartInstances.tState = new Chart(this.tenantsChartRef.el, {
//                     type: 'doughnut',
//                     data: {
//                         labels: ['مستأجرين نشطين', 'سابقين (منتهي)'],
//                         datasets: [{ data: this.state.data.tenants.states, backgroundColor: ['#22c55e', '#64748b'] }]
//                     },
//                     options: { responsive: true, maintainAspectRatio: false }
//                 });
//             } else {
//                 this.chartInstances.tState.data.datasets[0].data = this.state.data.tenants.states;
//                 this.chartInstances.tState.update();
//             }
//         }

//         if (this.state.activeTab === 'owners') {
//             if (this.ownersChartRef.el) {
//                 if (!this.chartInstances.oState) {
//                     this.chartInstances.oState = new Chart(this.ownersChartRef.el, {
//                         type: 'bar',
//                         data: {
//                             labels: ['مسدد بالكامل', 'تسوية جزئية', 'مسودة'],
//                             datasets: [{ label: 'العدد', data: this.state.data.owners.states, backgroundColor: ['#22c55e', '#f59e0b', '#94a3b8'] }]
//                         },
//                         options: { responsive: true, maintainAspectRatio: false }
//                     });
//                 } else {
//                     this.chartInstances.oState.data.datasets[0].data = this.state.data.owners.states;
//                     this.chartInstances.oState.update();
//                 }
//             }
//             if (this.ownersFinancialsChartRef.el) {
//                 if (!this.chartInstances.oFin) {
//                     this.chartInstances.oFin = new Chart(this.ownersFinancialsChartRef.el, {
//                         type: 'doughnut',
//                         data: {
//                             labels: ['إجمالي المستحقات', 'المبالغ المسددة', 'المبالغ المتبقية'],
//                             datasets: [{ data: this.state.data.owners.financials, backgroundColor: ['#0ea5e9', '#22c55e', '#ef4444'] }]
//                         },
//                         options: { responsive: true, maintainAspectRatio: false }
//                     });
//                 } else {
//                     this.chartInstances.oFin.data.datasets[0].data = this.state.data.owners.financials;
//                     this.chartInstances.oFin.update();
//                 }
//             }
//         }

//         if (this.state.activeTab === 'buildings' && this.buildingsChartRef.el) {
//             if (!this.chartInstances.bState) {
//                 this.chartInstances.bState = new Chart(this.buildingsChartRef.el, {
//                     type: 'bar',
//                     data: {
//                         labels: this.state.data.buildings.labels,
//                         datasets: [{ label: 'عدد المستأجرين النشطين', data: this.state.data.buildings.data, backgroundColor: '#8b5cf6' }]
//                     },
//                     options: { responsive: true, maintainAspectRatio: false }
//                 });
//             } else {
//                 this.chartInstances.bState.data.labels = this.state.data.buildings.labels;
//                 this.chartInstances.bState.data.datasets[0].data = this.state.data.buildings.data;
//                 this.chartInstances.bState.update();
//             }
//         }

//         if (this.state.activeTab === 'maintenance' && this.maintenanceChartRef.el) {
//             if (!this.chartInstances.mState) {
//                 this.chartInstances.mState = new Chart(this.maintenanceChartRef.el, {
//                     type: 'pie',
//                     data: {
//                         labels: this.state.data.maintenance.labels,
//                         datasets: [{ data: this.state.data.maintenance.data, backgroundColor: ['#ef4444', '#f59e0b', '#22c55e'] }]
//                     },
//                     options: { responsive: true, maintainAspectRatio: false }
//                 });
//             } else {
//                 this.chartInstances.mState.data.labels = this.state.data.maintenance.labels;
//                 this.chartInstances.mState.data.datasets[0].data = this.state.data.maintenance.data;
//                 this.chartInstances.mState.update();
//             }
//         }
//     }

//     // ==========================================
//     // الطباعة الذكية (Smart Print)
//     // ==========================================
//     async printContractsReport() {
//         const ids = this.state.data.active_ids.contracts;
//         this.actionService.doAction({ type: 'ir.actions.report', report_type: 'qweb-pdf', report_name: 'mansor_rent.report_contracts_template', context: { active_ids: ids.length ? ids : [0] }});
//     }

//     async printUnitsReport() {
//         const ids = this.state.data.active_ids.units;
//         this.actionService.doAction({ type: 'ir.actions.report', report_type: 'qweb-pdf', report_name: 'mansor_rent.report_units_template', context: { active_ids: ids.length ? ids : [0] }});
//     }

//     async printTenantsReport() {
//         const ids = this.state.data.active_ids.tenants;
//         this.actionService.doAction({ type: 'ir.actions.report', report_type: 'qweb-pdf', report_name: 'mansor_rent.report_tenants_template', context: { active_ids: ids.length ? ids : [0] }});
//     }

//     async printOwnersReport() {
//         const ids = this.state.data.active_ids.owners;
//         this.actionService.doAction({ type: 'ir.actions.report', report_type: 'qweb-pdf', report_name: 'mansor_rent.report_owners_template', context: { active_ids: ids.length ? ids : [0] }});
//     }

//     async printBuildingsReport() {
//         const ids = this.state.data.active_ids.buildings;
//         this.actionService.doAction({ type: 'ir.actions.report', report_type: 'qweb-pdf', report_name: 'mansor_rent.report_buildings_template', context: { active_ids: ids.length ? ids : [0] }});
//     }

//     async printMaintenanceReport() {
//         const ids = this.state.data.active_ids.maintenance;
//         this.actionService.doAction({ type: 'ir.actions.report', report_type: 'qweb-pdf', report_name: 'mansor_rent.report_maintenance_template', context: { active_ids: ids.length ? ids : [0] }});
//     }
// }

// ReportsDashboard.template = "mansor_rent.ReportsDashboardTemplate";
// registry.category("actions").add("mansor_rent.action_reports_dashboard", ReportsDashboard);
