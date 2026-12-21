from __future__ import annotations

from PySide6.QtCore import Qt
from PySide6.QtWidgets import (
    QApplication,
    QComboBox,
    QDialog,
    QFileDialog,
    QFrame,
    QHBoxLayout,
    QLabel,
    QMainWindow,
    QMessageBox,
    QPushButton,
    QStackedWidget,
    QTextEdit,
    QVBoxLayout,
    QWidget,
)

from finances.db.database import Database
from finances.db.repository import FinanceRepository
from finances.domain.ai_export import build_ai_export_prompt
from finances.domain.analytics import (
    DashboardSnapshot,
    MonthOutliers,
    compute_dashboard_snapshot,
    compute_month_outliers,
    compute_user_kpis,
)
from finances.domain.models import Adjustment, CategoryRule, FuturePlan, Profile, ProjectionResult, Transaction, UserKPI
from finances.domain.projections import run_net_worth_projection
from finances.domain.rules_engine import RuleClassifier, apply_adjustments
from finances.ui.styles import CategoryColorRegistry
from finances.ui.views.categories import CategoriesView
from finances.ui.views.ledger import LedgerView
from finances.ui.views.mortgage import MortgageView
from finances.ui.views.overview import OverviewView
from finances.ui.views.projections import ProjectionsView
from finances.ui.views.rules import RulesAndAdjustmentsView


class AIExportDialog(QDialog):
    def __init__(self, prompt_text: str, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.prompt_text = prompt_text
        self.setWindowTitle("Exportar Resumen para IA (Gemini / LLM)")
        self.resize(720, 520)

        layout = QVBoxLayout(self)
        info = QLabel("Copia el texto al portapapeles o guárdalo en un archivo .txt para analizarlo con tu IA.")
        info.setProperty("subheading", True)
        layout.addWidget(info)

        editor = QTextEdit()
        editor.setReadOnly(True)
        editor.setPlainText(prompt_text)
        layout.addWidget(editor)

        btns = QHBoxLayout()
        btn_copy = QPushButton("Copiar al portapapeles")
        btn_copy.setProperty("variant", "primary")
        btn_copy.clicked.connect(self._copy)
        btn_save = QPushButton("Guardar como .txt...")
        btn_save.clicked.connect(self._save)
        btn_close = QPushButton("Cerrar")
        btn_close.clicked.connect(self.accept)
        btns.addWidget(btn_copy)
        btns.addWidget(btn_save)
        btns.addStretch()
        btns.addWidget(btn_close)
        layout.addLayout(btns)

    def _copy(self) -> None:
        QApplication.clipboard().setText(self.prompt_text)
        QMessageBox.information(self, "Copiado", "Resumen copiado al portapapeles.")

    def _save(self) -> None:
        path, _ = QFileDialog.getSaveFileName(
            self, "Guardar reporte para IA", "analisis_financiero_prompt_gemini.txt", "Texto (*.txt)"
        )
        if path:
            with open(path, "w", encoding="utf-8") as f:
                f.write(self.prompt_text)
            QMessageBox.information(self, "Guardado", f"Archivo guardado en:\n{path}")


class MainWindow(QMainWindow):
    def __init__(self, db: Database | None = None) -> None:
        super().__init__()
        self.db = db or Database()
        self.repo = FinanceRepository(self.db)
        self.color_registry = CategoryColorRegistry()

        self._profiles: dict[str, Profile] = {}
        self._raw_txs: list[Transaction] = []
        self._plans: list[FuturePlan] = []
        self._all_rules: list[CategoryRule] = []
        self._all_adjs: list[Adjustment] = []
        self._account_counts: dict[str, int] = {}
        self._effective_txs: list[Transaction] = []
        self._active_rules: list[CategoryRule] = []
        self._classifier: RuleClassifier = RuleClassifier([])
        self._kpis: dict[str, UserKPI] = {}
        self._snapshot: DashboardSnapshot | None = None
        self._projection: ProjectionResult | None = None
        self._dirty_views: set[int] = {0, 1, 2, 3, 4, 5}
        self._updating_filters = False

        self.setWindowTitle("Analizador Financiero Familiar")
        self.resize(1360, 860)

        central = QWidget()
        self.setCentralWidget(central)
        main_h = QHBoxLayout(central)
        main_h.setContentsMargins(0, 0, 0, 0)
        main_h.setSpacing(0)

        # Sidebar
        sidebar = QFrame()
        sidebar.setObjectName("Sidebar")
        sidebar.setFixedWidth(235)
        sb_l = QVBoxLayout(sidebar)
        sb_l.setContentsMargins(16, 20, 16, 16)
        sb_l.setSpacing(8)

        title = QLabel("Finanzas Familia")
        title.setObjectName("AppTitle")
        subtitle = QLabel("Pau · Alba · Cuenta Común")
        subtitle.setObjectName("AppSubtitle")
        sb_l.addWidget(title)
        sb_l.addWidget(subtitle)
        sb_l.addSpacing(18)

        self.nav_buttons: list[QPushButton] = []
        nav_items = [
            "Resumen y Foco",
            "Categorías e INE",
            "Proyección y Planes",
            "Simulador Hipoteca",
            "Movimientos e Import",
            "Reglas y Ajustes",
        ]
        for idx, text in enumerate(nav_items):
            btn = QPushButton(text)
            btn.setProperty("nav", True)
            btn.setCursor(Qt.CursorShape.PointingHandCursor)
            btn.clicked.connect(lambda checked=False, i=idx: self._switch_page(i))
            sb_l.addWidget(btn)
            self.nav_buttons.append(btn)

        sb_l.addStretch()
        priv_lbl = QLabel("100% Privado · SQLite Local")
        priv_lbl.setStyleSheet("color: #34d399; font-size: 11px; font-weight: 700; background: transparent;")
        sb_l.addWidget(priv_lbl)

        main_h.addWidget(sidebar)

        # Right area: TopBar + Stacked Views
        right_col = QVBoxLayout()
        right_col.setContentsMargins(0, 0, 0, 0)
        right_col.setSpacing(0)

        top_bar = QFrame()
        top_bar.setObjectName("TopBar")
        tb_l = QHBoxLayout(top_bar)
        tb_l.setContentsMargins(20, 10, 20, 10)
        tb_l.setSpacing(10)

        tb_l.addWidget(QLabel("Vista:"))
        self.cmb_view = QComboBox()
        self.cmb_view.addItem("Ambas Cuentas (Combinado)", "Ambos")
        self.cmb_view.addItem("Solo Pau", "Pau")
        self.cmb_view.addItem("Solo Alba", "Alba")
        self.cmb_view.currentIndexChanged.connect(self._on_filter_changed)
        tb_l.addWidget(self.cmb_view)

        tb_l.addSpacing(8)
        tb_l.addWidget(QLabel("Meses:"))
        self.cmb_start = QComboBox()
        self.cmb_start.setMinimumWidth(100)
        self.cmb_start.currentIndexChanged.connect(self._on_filter_changed)
        self.cmb_end = QComboBox()
        self.cmb_end.setMinimumWidth(100)
        self.cmb_end.currentIndexChanged.connect(self._on_filter_changed)
        tb_l.addWidget(self.cmb_start)
        tb_l.addWidget(QLabel("a"))
        tb_l.addWidget(self.cmb_end)

        tb_l.addStretch()

        btn_import_shortcut = QPushButton("Importar CSV")
        btn_import_shortcut.clicked.connect(lambda: self._switch_page(4))
        btn_export_ai = QPushButton("Exportar para IA")
        btn_export_ai.setProperty("variant", "primary")
        btn_export_ai.clicked.connect(self._export_ai)
        tb_l.addWidget(btn_import_shortcut)
        tb_l.addWidget(btn_export_ai)

        right_col.addWidget(top_bar)

        self.stack = QStackedWidget()
        self.view_overview = OverviewView()
        self.view_categories = CategoriesView(self.color_registry, self._get_month_outliers)
        self.view_projections = ProjectionsView(self.repo, self.refresh_all)
        self.view_mortgage = MortgageView()
        self.view_ledger = LedgerView(self.repo, self.refresh_all)
        self.view_rules = RulesAndAdjustmentsView(self.repo, self.refresh_all)

        for v in (
            self.view_overview,
            self.view_categories,
            self.view_projections,
            self.view_mortgage,
            self.view_ledger,
            self.view_rules,
        ):
            self.stack.addWidget(v)

        right_col.addWidget(self.stack, 1)
        main_h.addLayout(right_col, 1)

        self._switch_page(0)
        self.refresh_all()

    def _switch_page(self, idx: int) -> None:
        self.stack.setCurrentIndex(idx)
        for i, btn in enumerate(self.nav_buttons):
            btn.setProperty("active", i == idx)
            btn.style().unpolish(btn)
            btn.style().polish(btn)
        self._render_view_if_dirty(idx)

    def _on_filter_changed(self) -> None:
        self.refresh_all(reload_db=False)

    def _sync_month_selectors(self, all_months: list[str]) -> tuple[str | None, str | None]:
        prev_start = self.cmb_start.currentData()
        prev_end = self.cmb_end.currentData()

        self._updating_filters = True
        self.cmb_start.blockSignals(True)
        self.cmb_end.blockSignals(True)

        self.cmb_start.clear()
        self.cmb_end.clear()
        for m in all_months:
            self.cmb_start.addItem(m, m)
            self.cmb_end.addItem(m, m)

        if all_months:
            s_idx = self.cmb_start.findData(prev_start)
            e_idx = self.cmb_end.findData(prev_end)
            self.cmb_start.setCurrentIndex(s_idx if s_idx >= 0 else 0)
            self.cmb_end.setCurrentIndex(e_idx if e_idx >= 0 else len(all_months) - 1)

        self.cmb_start.blockSignals(False)
        self.cmb_end.blockSignals(False)
        self._updating_filters = False

        return self.cmb_start.currentData(), self.cmb_end.currentData()

    def _available_months_for_view(self, view_mode: str) -> list[str]:
        if view_mode == "Pau":
            allowed = {"Pau"}
        elif view_mode == "Alba":
            allowed = {"Alba"}
        else:
            allowed = {"Pau", "Alba", "Comun"}
        return sorted({t.year_month for t in self._effective_txs if t.account in allowed})

    def refresh_all(self, reload_db: bool = True) -> None:
        if self._updating_filters:
            return

        if reload_db:
            self._profiles = self.repo.get_profiles()
            self._raw_txs = self.repo.get_transactions()
            self._plans = self.repo.get_future_plans()
            self._all_rules = self.repo.get_category_rules(only_enabled=False)
            self._all_adjs = self.repo.get_adjustments(only_enabled=False)
            self._account_counts = self.repo.get_account_counts()

            self._active_rules = [r for r in self._all_rules if r.enabled]
            self._classifier = RuleClassifier(self._active_rules)
            self._effective_txs = apply_adjustments(self._raw_txs, self._all_adjs)
            self._kpis = compute_user_kpis(
                self._effective_txs, self._profiles, self._active_rules, classifier=self._classifier
            )

        view_mode = self.cmb_view.currentData() or "Ambos"
        all_months = self._available_months_for_view(view_mode)
        start_ym, end_ym = self._sync_month_selectors(all_months)
        if start_ym and end_ym and start_ym > end_ym:
            start_ym, end_ym = end_ym, start_ym

        self._snapshot = compute_dashboard_snapshot(
            self._effective_txs,
            self._active_rules,
            view_mode=view_mode,
            start_ym=start_ym,
            end_ym=end_ym,
            classifier=self._classifier,
        )
        self._projection = None  # computed lazily when Projections tab is shown

        if reload_db:
            self._dirty_views = {0, 1, 2, 3, 4, 5}
        else:
            self._dirty_views.update({0, 1, 2, 3})

        self._render_view_if_dirty(self.stack.currentIndex())

    def _render_view_if_dirty(self, idx: int) -> None:
        if idx not in self._dirty_views or self._snapshot is None:
            return
        view_mode = self.cmb_view.currentData() or "Ambos"

        if idx == 0:
            self.view_overview.update_data(self._kpis, self._snapshot)
        elif idx == 1:
            self.view_categories.update_data(self._snapshot)
        elif idx == 2:
            if self._projection is None:
                self._projection = run_net_worth_projection(
                    self._profiles, self._kpis, self._plans, view_mode=view_mode
                )
            self.view_projections.update_data(
                self._profiles, self._kpis, self._plans, self._snapshot, self._projection
            )
        elif idx == 3:
            self.view_mortgage.update_reference(
                view_mode, self._snapshot.avg_view_income, self._snapshot.avg_view_savings
            )
        elif idx == 4:
            self.view_ledger.update_data(self._raw_txs, self._account_counts)
        elif idx == 5:
            self.view_rules.update_data(self._all_rules, self._all_adjs)

        self._dirty_views.discard(idx)

    def _get_month_outliers(self, year_month: str) -> MonthOutliers:
        view_mode = self.cmb_view.currentData() or "Ambos"
        return compute_month_outliers(
            self._effective_txs, self._active_rules, view_mode, year_month, classifier=self._classifier
        )

    def _export_ai(self) -> None:
        if not self._effective_txs:
            QMessageBox.warning(self, "Sin datos", "Importa al menos un CSV antes de exportar para IA.")
            return
        profiles = self.repo.get_profiles()
        plans = self.repo.get_future_plans()
        selected_month = self.view_ledger.month_filter.currentData()
        prompt = build_ai_export_prompt(
            self._effective_txs,
            profiles,
            plans,
            self._active_rules,
            selected_month=selected_month,
        )
        AIExportDialog(prompt, self).exec()

    def closeEvent(self, event) -> None:
        self.db.close()
        super().closeEvent(event)
