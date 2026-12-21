from __future__ import annotations

import re
from typing import Callable

from PySide6.QtCore import Qt, QTimer
from PySide6.QtWidgets import (
    QDoubleSpinBox,
    QFrame,
    QGridLayout,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QListWidget,
    QListWidgetItem,
    QMessageBox,
    QPushButton,
    QScrollArea,
    QTabWidget,
    QVBoxLayout,
    QWidget,
)

from finances.db.repository import FinanceRepository
from finances.domain.ai_export import format_eur
from finances.domain.analytics import DashboardSnapshot
from finances.domain.models import FuturePlan, Profile, ProjectionResult, UserKPI
from finances.ui.charts import (
    ChartCanvas,
    draw_503020_chart,
    draw_annual_chart,
    draw_evolution_chart,
    draw_projection_chart,
)

YM_RE = re.compile(r"^\d{4}-(0[1-9]|1[0-2])$")


class ProfileConfigTab(QWidget):
    def __init__(self, owner: str, repo: FinanceRepository, on_changed: Callable[[], None]) -> None:
        super().__init__()
        self.owner = owner
        self.repo = repo
        self.on_changed = on_changed
        self._loading = False
        self._save_timer = QTimer(self)
        self._save_timer.setSingleShot(True)
        self._save_timer.setInterval(250)
        self._save_timer.timeout.connect(self._commit_profile)

        layout = QVBoxLayout(self)
        layout.setContentsMargins(14, 14, 14, 14)
        layout.setSpacing(14)

        grid = QGridLayout()
        grid.setSpacing(10)

        self.spin_net_worth = QDoubleSpinBox()
        self.spin_net_worth.setRange(0, 100_000_000)
        self.spin_net_worth.setDecimals(0)
        self.spin_net_worth.setSingleStep(1000)
        self.spin_net_worth.setSuffix(" €")

        self.spin_return = QDoubleSpinBox()
        self.spin_return.setRange(-20, 50)
        self.spin_return.setDecimals(1)
        self.spin_return.setSingleStep(0.5)
        self.spin_return.setSuffix(" %")

        self.spin_goal = QDoubleSpinBox()
        self.spin_goal.setRange(0, 100_000_000)
        self.spin_goal.setDecimals(0)
        self.spin_goal.setSingleStep(10000)
        self.spin_goal.setSuffix(" €")

        self.spin_hours = QDoubleSpinBox()
        self.spin_hours.setRange(1, 80)
        self.spin_hours.setDecimals(1)
        self.spin_hours.setSingleStep(1.0)
        self.spin_hours.setSuffix(" h/sem")

        self.lbl_base_savings = QLabel("0 €/m")
        self.lbl_base_savings.setStyleSheet(
            "background: #ecfdf5; color: #047857; border: 1px solid #a7f3d0; "
            "border-radius: 6px; padding: 6px 10px; font-weight: 800;"
        )

        fields = [
            ("Patrimonio Actual", self.spin_net_worth, 0, 0),
            ("Rentabilidad Anual", self.spin_return, 0, 1),
            ("Meta a Alcanzar", self.spin_goal, 0, 2),
            ("Jornada Semanal", self.spin_hours, 0, 3),
            ("Ahorro Base Medio (CSV)", self.lbl_base_savings, 0, 4),
        ]
        for label, widget, r, c in fields:
            box = QVBoxLayout()
            lbl = QLabel(label)
            lbl.setProperty("kpiLabel", True)
            box.addWidget(lbl)
            box.addWidget(widget)
            grid.addLayout(box, r, c)

        for spin in (self.spin_net_worth, self.spin_return, self.spin_goal, self.spin_hours):
            spin.valueChanged.connect(self._save_profile)

        layout.addLayout(grid)

        # Future expenses & income planners
        plans_row = QHBoxLayout()
        plans_row.setSpacing(14)

        self.exp_widgets = self._build_planner_box("Gastos Futuros", "expense", "#ef4444")
        self.inc_widgets = self._build_planner_box("Ingresos Futuros", "income", "#10b981")
        plans_row.addWidget(self.exp_widgets["frame"])
        plans_row.addWidget(self.inc_widgets["frame"])
        layout.addLayout(plans_row)

    def _build_planner_box(self, title: str, plan_type: str, accent: str) -> dict:
        frame = QFrame()
        frame.setProperty("subcard", True)
        fl = QVBoxLayout(frame)
        fl.setContentsMargins(12, 10, 12, 10)
        fl.setSpacing(8)

        lbl = QLabel(f"{title} ({self.owner})")
        lbl.setStyleSheet(f"font-weight: 700; color: {accent}; background: transparent;")
        fl.addWidget(lbl)

        row1 = QHBoxLayout()
        inp_concept = QLineEdit()
        inp_concept.setPlaceholderText("Concepto (ej. Coche / Subida)")
        inp_amount = QDoubleSpinBox()
        inp_amount.setRange(0, 1_000_000)
        inp_amount.setDecimals(0)
        inp_amount.setSuffix(" €/m")
        row1.addWidget(inp_concept, 2)
        row1.addWidget(inp_amount, 1)
        fl.addLayout(row1)

        row2 = QHBoxLayout()
        inp_start = QLineEdit()
        inp_start.setPlaceholderText("Inicio YYYY-MM")
        inp_end = QLineEdit()
        inp_end.setPlaceholderText("Fin YYYY-MM (Opc)")
        btn_add = QPushButton("Añadir")
        btn_add.setProperty("variant", "danger" if plan_type == "expense" else "success")
        row2.addWidget(inp_start)
        row2.addWidget(inp_end)
        row2.addWidget(btn_add)
        fl.addLayout(row2)

        list_widget = QListWidget()
        list_widget.setMaximumHeight(120)
        fl.addWidget(list_widget)

        btn_del = QPushButton("Eliminar seleccionado")
        fl.addWidget(btn_del)

        btn_add.clicked.connect(
            lambda: self._add_plan(plan_type, inp_concept, inp_amount, inp_start, inp_end)
        )
        btn_del.clicked.connect(lambda: self._delete_selected_plan(list_widget))

        return {
            "frame": frame,
            "list": list_widget,
            "concept": inp_concept,
            "amount": inp_amount,
            "start": inp_start,
            "end": inp_end,
        }

    def _save_profile(self) -> None:
        if self._loading:
            return
        self._save_timer.start()

    def _commit_profile(self) -> None:
        if self._loading:
            return
        profile = Profile(
            name=self.owner,
            weekly_hours=self.spin_hours.value(),
            current_net_worth=self.spin_net_worth.value(),
            expected_return_pct=self.spin_return.value(),
            goal_amount=self.spin_goal.value(),
        )
        self.repo.save_profile(profile)
        self.on_changed()

    def _add_plan(
        self,
        plan_type: str,
        inp_concept: QLineEdit,
        inp_amount: QDoubleSpinBox,
        inp_start: QLineEdit,
        inp_end: QLineEdit,
    ) -> None:
        concept = inp_concept.text().strip()
        amount = inp_amount.value()
        start_ym = inp_start.text().strip()
        end_ym = inp_end.text().strip() or None

        if not concept or amount <= 0 or not YM_RE.match(start_ym):
            QMessageBox.warning(
                self,
                "Datos inválidos",
                "Introduce concepto, importe mayor que 0 y mes de inicio en formato YYYY-MM (ej. 2027-01).",
            )
            return
        if end_ym and (not YM_RE.match(end_ym) or end_ym < start_ym):
            QMessageBox.warning(
                self,
                "Fecha fin inválida",
                "La fecha de fin debe tener formato YYYY-MM y ser igual o posterior al inicio.",
            )
            return

        self.repo.add_future_plan(
            FuturePlan(
                id=None,
                owner=self.owner,
                plan_type=plan_type,
                concept=concept,
                monthly_amount=amount,
                start_ym=start_ym,
                end_ym=end_ym,
            )
        )
        inp_concept.clear()
        inp_amount.setValue(0)
        inp_start.clear()
        inp_end.clear()
        self.on_changed()

    def _delete_selected_plan(self, list_widget: QListWidget) -> None:
        item = list_widget.currentItem()
        if not item:
            return
        plan_id = item.data(Qt.ItemDataRole.UserRole)
        if plan_id is not None:
            self.repo.delete_future_plan(int(plan_id))
            self.on_changed()

    def load_data(self, profile: Profile, kpi: UserKPI | None, plans: list[FuturePlan]) -> None:
        self._loading = True
        self.spin_net_worth.setValue(profile.current_net_worth)
        self.spin_return.setValue(profile.expected_return_pct)
        self.spin_goal.setValue(profile.goal_amount)
        self.spin_hours.setValue(profile.weekly_hours)
        self.lbl_base_savings.setText(f"{format_eur(kpi.avg_savings if kpi else 0.0)} /m")
        self._loading = False

        for ptype, widgets in (("expense", self.exp_widgets), ("income", self.inc_widgets)):
            lw: QListWidget = widgets["list"]
            lw.clear()
            filtered = [p for p in plans if p.owner == self.owner and p.plan_type == ptype]
            for p in filtered:
                sign = "-" if ptype == "expense" else "+"
                period = f"{p.start_ym} al {p.end_ym}" if p.end_ym else f"Desde {p.start_ym}"
                item = QListWidgetItem(f"{p.concept}  |  {sign}{format_eur(p.monthly_amount)}/m  |  {period}")
                item.setData(Qt.ItemDataRole.UserRole, p.id)
                lw.addItem(item)


class ProjectionsView(QScrollArea):
    def __init__(self, repo: FinanceRepository, on_changed: Callable[[], None]) -> None:
        super().__init__()
        self.setWidgetResizable(True)
        self.repo = repo
        self.on_changed = on_changed

        container = QWidget()
        self.setWidget(container)
        root = QVBoxLayout(container)
        root.setContentsMargins(20, 20, 20, 20)
        root.setSpacing(16)

        # 1. Profile & Future Plans Tabs
        self.tabs = QTabWidget()
        self.tab_pau = ProfileConfigTab("Pau", repo, on_changed)
        self.tab_alba = ProfileConfigTab("Alba", repo, on_changed)
        self.tabs.addTab(self.tab_pau, "Configuración Pau")
        self.tabs.addTab(self.tab_alba, "Configuración Alba")
        root.addWidget(self.tabs)

        # 2. Net Worth Projection Card
        proj_card = QFrame()
        proj_card.setProperty("card", True)
        pl = QVBoxLayout(proj_card)
        pl.setContentsMargins(16, 14, 16, 14)

        p_head = QHBoxLayout()
        ph = QLabel("Proyección del Patrimonio")
        ph.setProperty("heading", True)
        self.lbl_years = QLabel("-- años")
        self.lbl_years.setStyleSheet("font-size: 24px; font-weight: 900; color: #2563eb; background: transparent;")
        p_head.addWidget(ph)
        p_head.addStretch()
        p_head.addWidget(QLabel("Tiempo estimado a Meta:"))
        p_head.addWidget(self.lbl_years)
        pl.addLayout(p_head)

        self.proj_canvas = ChartCanvas(width=8.5, height=3.8, dpi=100)
        self.proj_canvas.setMinimumHeight(320)
        pl.addWidget(self.proj_canvas)
        root.addWidget(proj_card)

        # 3. 50/30/20 + Annual Balance
        row_mid = QHBoxLayout()
        row_mid.setSpacing(16)

        c50 = QFrame()
        c50.setProperty("card", True)
        l50 = QVBoxLayout(c50)
        l50.setContentsMargins(16, 14, 16, 14)
        h50 = QLabel("Análisis Regla 50/30/20")
        h50.setProperty("heading", True)
        l50.addWidget(h50)
        self.canvas_503020 = ChartCanvas(width=4.2, height=3.0, dpi=100)
        self.canvas_503020.setMinimumHeight(250)
        l50.addWidget(self.canvas_503020)

        c_ann = QFrame()
        c_ann.setProperty("card", True)
        l_ann = QVBoxLayout(c_ann)
        l_ann.setContentsMargins(16, 14, 16, 14)
        h_ann = QLabel("Balance General por Año")
        h_ann.setProperty("heading", True)
        l_ann.addWidget(h_ann)
        self.canvas_annual = ChartCanvas(width=4.2, height=3.0, dpi=100)
        self.canvas_annual.setMinimumHeight(250)
        l_ann.addWidget(self.canvas_annual)

        row_mid.addWidget(c50)
        row_mid.addWidget(c_ann)
        root.addLayout(row_mid)

        # 4. Monthly Evolution
        evo_card = QFrame()
        evo_card.setProperty("card", True)
        el = QVBoxLayout(evo_card)
        el.setContentsMargins(16, 14, 16, 14)
        eh = QLabel("Evolución Mensual Detallada")
        eh.setProperty("heading", True)
        el.addWidget(eh)
        self.canvas_evo = ChartCanvas(width=8.5, height=3.4, dpi=100)
        self.canvas_evo.setMinimumHeight(280)
        el.addWidget(self.canvas_evo)
        root.addWidget(evo_card)
        root.addStretch()

    def update_data(
        self,
        profiles: dict[str, Profile],
        kpis: dict[str, UserKPI],
        plans: list[FuturePlan],
        snapshot: DashboardSnapshot,
        projection: ProjectionResult,
    ) -> None:
        if "Pau" in profiles:
            self.tab_pau.load_data(profiles["Pau"], kpis.get("Pau"), plans)
        if "Alba" in profiles:
            self.tab_alba.load_data(profiles["Alba"], kpis.get("Alba"), plans)

        if projection.years_to_goal is None:
            self.lbl_years.setText("-- años")
        elif not projection.reached_goal:
            self.lbl_years.setText("+50 años")
        else:
            self.lbl_years.setText(f"{projection.years_to_goal:.1f} años")

        draw_projection_chart(self.proj_canvas, projection)
        draw_503020_chart(self.canvas_503020, snapshot.budget)
        draw_annual_chart(
            self.canvas_annual,
            snapshot.annual_years,
            snapshot.annual_income,
            snapshot.annual_expenses,
            snapshot.annual_savings,
        )
        draw_evolution_chart(
            self.canvas_evo,
            snapshot.all_months,
            snapshot.evolution_income,
            snapshot.evolution_expenses,
            snapshot.evolution_savings,
        )
