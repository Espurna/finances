from __future__ import annotations

import json
from typing import Callable

from PySide6.QtCore import Qt
from PySide6.QtWidgets import (
    QCheckBox,
    QComboBox,
    QDialog,
    QDialogButtonBox,
    QDoubleSpinBox,
    QFormLayout,
    QFrame,
    QHBoxLayout,
    QHeaderView,
    QLabel,
    QLineEdit,
    QMessageBox,
    QPushButton,
    QSpinBox,
    QStackedWidget,
    QTableWidget,
    QTableWidgetItem,
    QTabWidget,
    QVBoxLayout,
    QWidget,
)

from finances.db.repository import FinanceRepository
from finances.domain.models import Adjustment, CategoryRule
from finances.domain.rules_engine import FOCUS_AREAS, INE_AREAS

BUCKET_OPTIONS = [
    ("none", "Sin cambio"),
    ("need", "Necesidad (50%)"),
    ("want", "Deseo (30%)"),
    ("saving", "Ahorro / Inversión (20%)"),
    ("ignore", "Ignorar movimiento"),
]

ADJ_TYPES = [
    ("exclude_date_range", "Excluir por rango de fechas y palabras clave"),
    ("exclude_exact_amount", "Excluir por importe exacto"),
    ("split_transaction", "Dividir movimiento entre dos cuentas"),
    ("amortize_saving", "Amortizar ahorro histórico en cuotas mensuales"),
]


class CategoryRuleDialog(QDialog):
    def __init__(self, rule: CategoryRule | None = None, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.rule = rule
        self.setWindowTitle("Editar Regla de Categorización" if rule else "Nueva Regla de Categorización")
        self.setMinimumWidth(460)

        layout = QVBoxLayout(self)
        form = QFormLayout()

        self.inp_keyword = QLineEdit(rule.keyword if rule else "")
        self.inp_keyword.setPlaceholderText("Ej. MERCADONA, AMAZON, ALQUILER...")

        self.cmb_field = QComboBox()
        self.cmb_field.addItem("Categoría", "category")
        self.cmb_field.addItem("Concepto", "concept")
        self.cmb_field.addItem("Categoría o Concepto", "both")

        self.cmb_bucket = QComboBox()
        for val, lbl in BUCKET_OPTIONS:
            self.cmb_bucket.addItem(lbl, val)

        self.cmb_focus = QComboBox()
        self.cmb_focus.addItem("Ninguna", None)
        for val, lbl in FOCUS_AREAS:
            self.cmb_focus.addItem(lbl, val)

        self.cmb_ine = QComboBox()
        self.cmb_ine.addItem("Ninguna", None)
        for val, lbl, _ in INE_AREAS:
            self.cmb_ine.addItem(lbl, val)

        self.inp_remap = QLineEdit(rule.remap_category or "" if rule else "")
        self.inp_remap.setPlaceholderText("Opcional: renombrar categoría detectada")

        self.spin_priority = QSpinBox()
        self.spin_priority.setRange(1, 999)
        self.spin_priority.setValue(rule.priority if rule else 50)

        self.chk_enabled = QCheckBox("Regla activa")
        self.chk_enabled.setChecked(rule.enabled if rule else True)

        if rule:
            self._select_data(self.cmb_field, rule.match_field)
            self._select_data(self.cmb_bucket, rule.bucket_503020)
            self._select_data(self.cmb_focus, rule.focus_area)
            self._select_data(self.cmb_ine, rule.ine_area)

        form.addRow("Palabra clave:", self.inp_keyword)
        form.addRow("Buscar en:", self.cmb_field)
        form.addRow("Regla 50/30/20:", self.cmb_bucket)
        form.addRow("Área de Foco:", self.cmb_focus)
        form.addRow("Área INE (Familia):", self.cmb_ine)
        form.addRow("Renombrar categoría a:", self.inp_remap)
        form.addRow("Prioridad (menor = antes):", self.spin_priority)
        form.addRow("", self.chk_enabled)
        layout.addLayout(form)

        buttons = QDialogButtonBox(QDialogButtonBox.StandardButton.Save | QDialogButtonBox.StandardButton.Cancel)
        buttons.accepted.connect(self._validate_and_accept)
        buttons.rejected.connect(self.reject)
        layout.addWidget(buttons)

    @staticmethod
    def _select_data(combo: QComboBox, value) -> None:
        idx = combo.findData(value)
        if idx >= 0:
            combo.setCurrentIndex(idx)

    def _validate_and_accept(self) -> None:
        if not self.inp_keyword.text().strip():
            QMessageBox.warning(self, "Campo obligatorio", "Debes indicar una palabra clave.")
            return
        self.accept()

    def build_rule(self) -> CategoryRule:
        return CategoryRule(
            id=self.rule.id if self.rule else None,
            keyword=self.inp_keyword.text().strip(),
            match_field=self.cmb_field.currentData(),
            bucket_503020=self.cmb_bucket.currentData(),
            focus_area=self.cmb_focus.currentData(),
            ine_area=self.cmb_ine.currentData(),
            remap_category=self.inp_remap.text().strip() or None,
            priority=self.spin_priority.value(),
            enabled=self.chk_enabled.isChecked(),
        )


class AdjustmentDialog(QDialog):
    def __init__(self, adj: Adjustment | None = None, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.adj = adj
        self.setWindowTitle("Editar Ajuste Manual" if adj else "Nuevo Ajuste Manual")
        self.setMinimumWidth(520)

        layout = QVBoxLayout(self)
        top_form = QFormLayout()

        self.inp_name = QLineEdit(adj.name if adj else "")
        self.cmb_type = QComboBox()
        for val, lbl in ADJ_TYPES:
            self.cmb_type.addItem(lbl, val)

        self.cmb_account = QComboBox()
        self.cmb_account.addItems(["ALL", "Pau", "Alba", "Comun"])

        self.inp_notes = QLineEdit(adj.notes if adj else "")
        self.chk_enabled = QCheckBox("Ajuste activo")
        self.chk_enabled.setChecked(adj.enabled if adj else True)

        top_form.addRow("Nombre:", self.inp_name)
        top_form.addRow("Tipo de ajuste:", self.cmb_type)
        top_form.addRow("Cuenta origen:", self.cmb_account)
        top_form.addRow("Notas:", self.inp_notes)
        top_form.addRow("", self.chk_enabled)
        layout.addLayout(top_form)

        # Dynamic parameter stack per adjustment type
        self.stack = QStackedWidget()
        self._build_exclude_date_page()
        self._build_exclude_amount_page()
        self._build_split_page()
        self._build_amortize_page()
        layout.addWidget(self.stack)

        self.cmb_type.currentIndexChanged.connect(self.stack.setCurrentIndex)

        if adj:
            idx = self.cmb_type.findData(adj.adj_type)
            if idx >= 0:
                self.cmb_type.setCurrentIndex(idx)
            acc_idx = self.cmb_account.findText(adj.account)
            if acc_idx >= 0:
                self.cmb_account.setCurrentIndex(acc_idx)
            self._load_params(adj.adj_type, adj.params)

        buttons = QDialogButtonBox(QDialogButtonBox.StandardButton.Save | QDialogButtonBox.StandardButton.Cancel)
        buttons.accepted.connect(self._validate_and_accept)
        buttons.rejected.connect(self.reject)
        layout.addWidget(buttons)

    def _build_exclude_date_page(self) -> None:
        w = QWidget()
        f = QFormLayout(w)
        self.ed_start = QLineEdit("2025-01-01")
        self.ed_end = QLineEdit("2025-12-31")
        self.ed_keywords = QLineEdit()
        self.ed_keywords.setPlaceholderText("Palabras separadas por comas (ej. CARREFOURPASS, FINANCIERA)")
        f.addRow("Fecha inicio (YYYY-MM-DD):", self.ed_start)
        f.addRow("Fecha fin (YYYY-MM-DD):", self.ed_end)
        f.addRow("Palabras clave:", self.ed_keywords)
        self.stack.addWidget(w)

    def _build_exclude_amount_page(self) -> None:
        w = QWidget()
        f = QFormLayout(w)
        self.ea_amount = QDoubleSpinBox()
        self.ea_amount.setRange(0, 10_000_000)
        self.ea_amount.setDecimals(2)
        self.ea_amount.setSuffix(" €")
        f.addRow("Importe absoluto a excluir:", self.ea_amount)
        self.stack.addWidget(w)

    def _build_split_page(self) -> None:
        w = QWidget()
        f = QFormLayout(w)
        self.sp_date = QLineEdit("2023-03-02")
        self.sp_amount = QDoubleSpinBox()
        self.sp_amount.setRange(0, 10_000_000)
        self.sp_amount.setDecimals(2)
        self.sp_amount.setSuffix(" €")
        self.sp_target_acc = QComboBox()
        self.sp_target_acc.addItems(["Pau", "Alba", "Comun"])
        self.sp_ratio = QDoubleSpinBox()
        self.sp_ratio.setRange(0.01, 0.99)
        self.sp_ratio.setDecimals(2)
        self.sp_ratio.setSingleStep(0.05)
        self.sp_ratio.setValue(0.50)
        self.sp_target_cat = QLineEdit("Transporte")
        self.sp_target_concept = QLineEdit()
        f.addRow("Fecha exacta (YYYY-MM-DD):", self.sp_date)
        f.addRow("Importe absoluto original:", self.sp_amount)
        f.addRow("Cuenta destino:", self.sp_target_acc)
        f.addRow("Proporción a imputar (0-1):", self.sp_ratio)
        f.addRow("Categoría destino:", self.sp_target_cat)
        f.addRow("Concepto destino:", self.sp_target_concept)
        self.stack.addWidget(w)

    def _build_amortize_page(self) -> None:
        w = QWidget()
        f = QFormLayout(w)
        self.am_total = QDoubleSpinBox()
        self.am_total.setRange(0, 10_000_000)
        self.am_total.setDecimals(2)
        self.am_total.setSuffix(" €")
        self.am_months = QSpinBox()
        self.am_months.setRange(1, 240)
        self.am_months.setValue(12)
        self.am_start_ym = QLineEdit("2023-01")
        self.am_cat = QLineEdit("Ahorro Extra")
        self.am_concept = QLineEdit("Ahorro Histórico Amortizado")
        f.addRow("Importe total:", self.am_total)
        f.addRow("Número de meses:", self.am_months)
        f.addRow("Mes inicio (YYYY-MM):", self.am_start_ym)
        f.addRow("Categoría:", self.am_cat)
        f.addRow("Concepto:", self.am_concept)
        self.stack.addWidget(w)

    def _load_params(self, adj_type: str, params: dict) -> None:
        if adj_type == "exclude_date_range":
            self.ed_start.setText(str(params.get("start_date", "")))
            self.ed_end.setText(str(params.get("end_date", "")))
            self.ed_keywords.setText(", ".join(params.get("keywords", [])))
        elif adj_type == "exclude_exact_amount":
            self.ea_amount.setValue(float(params.get("abs_amount", 0.0)))
        elif adj_type == "split_transaction":
            self.sp_date.setText(str(params.get("tx_date", "")))
            self.sp_amount.setValue(float(params.get("abs_amount", 0.0)))
            idx = self.sp_target_acc.findText(str(params.get("target_account", "Pau")))
            if idx >= 0:
                self.sp_target_acc.setCurrentIndex(idx)
            self.sp_ratio.setValue(float(params.get("ratio", 0.5)))
            self.sp_target_cat.setText(str(params.get("target_category", "")))
            self.sp_target_concept.setText(str(params.get("target_concept", "")))
        elif adj_type == "amortize_saving":
            self.am_total.setValue(float(params.get("total_amount", 0.0)))
            self.am_months.setValue(int(params.get("months", 12)))
            self.am_start_ym.setText(str(params.get("start_ym", "2023-01")))
            self.am_cat.setText(str(params.get("category", "Ahorro Extra")))
            self.am_concept.setText(str(params.get("concept", "")))

    def _validate_and_accept(self) -> None:
        if not self.inp_name.text().strip():
            QMessageBox.warning(self, "Campo obligatorio", "Debes dar un nombre al ajuste.")
            return
        self.accept()

    def build_adjustment(self) -> Adjustment:
        adj_type = self.cmb_type.currentData()
        if adj_type == "exclude_date_range":
            params = {
                "start_date": self.ed_start.text().strip(),
                "end_date": self.ed_end.text().strip(),
                "keywords": [k.strip() for k in self.ed_keywords.text().split(",") if k.strip()],
            }
        elif adj_type == "exclude_exact_amount":
            params = {"abs_amount": self.ea_amount.value()}
        elif adj_type == "split_transaction":
            params = {
                "tx_date": self.sp_date.text().strip(),
                "abs_amount": self.sp_amount.value(),
                "target_account": self.sp_target_acc.currentText(),
                "ratio": self.sp_ratio.value(),
                "target_category": self.sp_target_cat.text().strip() or "GENERAL",
                "target_concept": self.sp_target_concept.text().strip() or self.inp_name.text().strip(),
            }
        else:
            params = {
                "total_amount": self.am_total.value(),
                "months": self.am_months.value(),
                "start_ym": self.am_start_ym.text().strip(),
                "category": self.am_cat.text().strip() or "Ahorro Extra",
                "concept": self.am_concept.text().strip() or self.inp_name.text().strip(),
            }

        return Adjustment(
            id=self.adj.id if self.adj else None,
            name=self.inp_name.text().strip(),
            adj_type=adj_type,
            account=self.cmb_account.currentText(),
            params=params,
            enabled=self.chk_enabled.isChecked(),
            notes=self.inp_notes.text().strip(),
        )


class RulesAndAdjustmentsView(QWidget):
    def __init__(self, repo: FinanceRepository, on_changed: Callable[[], None]) -> None:
        super().__init__()
        self.repo = repo
        self.on_changed = on_changed
        self._rules: list[CategoryRule] = []
        self._adjustments: list[Adjustment] = []

        root = QVBoxLayout(self)
        root.setContentsMargins(20, 20, 20, 20)
        root.setSpacing(12)

        tabs = QTabWidget()
        tabs.addTab(self._build_rules_tab(), "Reglas de Categorización")
        tabs.addTab(self._build_adjustments_tab(), "Ajustes Manuales")
        root.addWidget(tabs)

    def _build_rules_tab(self) -> QWidget:
        w = QWidget()
        l = QVBoxLayout(w)
        l.setContentsMargins(14, 14, 14, 14)
        l.setSpacing(10)

        bar = QHBoxLayout()
        info = QLabel("Define cómo se clasifican tus movimientos en 50/30/20, Áreas de Foco y Comparativa INE.")
        info.setProperty("subheading", True)
        self.rule_search = QLineEdit()
        self.rule_search.setPlaceholderText("Filtrar reglas...")
        self.rule_search.textChanged.connect(self._render_rules_table)

        btn_add = QPushButton("Nueva Regla")
        btn_add.setProperty("variant", "primary")
        btn_add.clicked.connect(self._add_rule)
        btn_edit = QPushButton("Editar")
        btn_edit.clicked.connect(self._edit_rule)
        btn_toggle = QPushButton("Activar / Desactivar")
        btn_toggle.clicked.connect(self._toggle_rule)
        btn_del = QPushButton("Eliminar")
        btn_del.setProperty("variant", "danger")
        btn_del.clicked.connect(self._delete_rule)

        bar.addWidget(info)
        bar.addStretch()
        bar.addWidget(self.rule_search)
        bar.addWidget(btn_add)
        bar.addWidget(btn_edit)
        bar.addWidget(btn_toggle)
        bar.addWidget(btn_del)
        l.addLayout(bar)

        self.rules_table = QTableWidget(0, 8)
        self.rules_table.setHorizontalHeaderLabels(
            ["Prioridad", "Palabra clave", "Campo", "50/30/20", "Área Foco", "Área INE", "Renombrar", "Activa"]
        )
        self.rules_table.setEditTriggers(QTableWidget.EditTrigger.NoEditTriggers)
        self.rules_table.setSelectionBehavior(QTableWidget.SelectionBehavior.SelectRows)
        self.rules_table.horizontalHeader().setSectionResizeMode(1, QHeaderView.ResizeMode.Stretch)
        self.rules_table.doubleClicked.connect(self._edit_rule)
        l.addWidget(self.rules_table)
        return w

    def _build_adjustments_tab(self) -> QWidget:
        w = QWidget()
        l = QVBoxLayout(w)
        l.setContentsMargins(14, 14, 14, 14)
        l.setSpacing(10)

        bar = QHBoxLayout()
        info = QLabel("Ajustes no destructivos aplicados al vuelo sobre tus datos (exclusiones, divisiones, amortizaciones).")
        info.setProperty("subheading", True)

        btn_add = QPushButton("Nuevo Ajuste")
        btn_add.setProperty("variant", "primary")
        btn_add.clicked.connect(self._add_adj)
        btn_edit = QPushButton("Editar")
        btn_edit.clicked.connect(self._edit_adj)
        btn_toggle = QPushButton("Activar / Desactivar")
        btn_toggle.clicked.connect(self._toggle_adj)
        btn_del = QPushButton("Eliminar")
        btn_del.setProperty("variant", "danger")
        btn_del.clicked.connect(self._delete_adj)

        bar.addWidget(info)
        bar.addStretch()
        bar.addWidget(btn_add)
        bar.addWidget(btn_edit)
        bar.addWidget(btn_toggle)
        bar.addWidget(btn_del)
        l.addLayout(bar)

        self.adj_table = QTableWidget(0, 6)
        self.adj_table.setHorizontalHeaderLabels(["Nombre", "Tipo", "Cuenta", "Parámetros", "Notas", "Activo"])
        self.adj_table.setEditTriggers(QTableWidget.EditTrigger.NoEditTriggers)
        self.adj_table.setSelectionBehavior(QTableWidget.SelectionBehavior.SelectRows)
        self.adj_table.horizontalHeader().setSectionResizeMode(3, QHeaderView.ResizeMode.Stretch)
        self.adj_table.doubleClicked.connect(self._edit_adj)
        l.addWidget(self.adj_table)
        return w

    def update_data(self, rules: list[CategoryRule], adjustments: list[Adjustment]) -> None:
        self._rules = rules
        self._adjustments = adjustments
        self._render_rules_table()
        self._render_adj_table()

    def _render_rules_table(self) -> None:
        q = self.rule_search.text().strip().lower()
        shown = [
            r for r in self._rules
            if not q or q in r.keyword.lower() or (r.focus_area or "").lower().find(q) >= 0 or (r.ine_area or "").lower().find(q) >= 0
        ]
        self.rules_table.setRowCount(len(shown))
        for row, r in enumerate(shown):
            it_prio = QTableWidgetItem(str(r.priority))
            it_prio.setData(Qt.ItemDataRole.UserRole, r.id)
            vals = [
                it_prio,
                QTableWidgetItem(r.keyword),
                QTableWidgetItem(r.match_field),
                QTableWidgetItem(r.bucket_503020),
                QTableWidgetItem(r.focus_area or "-"),
                QTableWidgetItem(r.ine_area or "-"),
                QTableWidgetItem(r.remap_category or "-"),
                QTableWidgetItem("Sí" if r.enabled else "No"),
            ]
            for col, item in enumerate(vals):
                self.rules_table.setItem(row, col, item)

    def _render_adj_table(self) -> None:
        self.adj_table.setRowCount(len(self._adjustments))
        for row, a in enumerate(self._adjustments):
            it_name = QTableWidgetItem(a.name)
            it_name.setData(Qt.ItemDataRole.UserRole, a.id)
            vals = [
                it_name,
                QTableWidgetItem(a.adj_type),
                QTableWidgetItem(a.account),
                QTableWidgetItem(json.dumps(a.params, ensure_ascii=False)),
                QTableWidgetItem(a.notes),
                QTableWidgetItem("Sí" if a.enabled else "No"),
            ]
            for col, item in enumerate(vals):
                self.adj_table.setItem(row, col, item)

    def _selected_rule(self) -> CategoryRule | None:
        row = self.rules_table.currentRow()
        if row < 0:
            return None
        rid = self.rules_table.item(row, 0).data(Qt.ItemDataRole.UserRole)
        return next((r for r in self._rules if r.id == rid), None)

    def _add_rule(self) -> None:
        dlg = CategoryRuleDialog(None, self)
        if dlg.exec() == QDialog.DialogCode.Accepted:
            self.repo.save_category_rule(dlg.build_rule())
            self.on_changed()

    def _edit_rule(self) -> None:
        rule = self._selected_rule()
        if not rule:
            return
        dlg = CategoryRuleDialog(rule, self)
        if dlg.exec() == QDialog.DialogCode.Accepted:
            self.repo.save_category_rule(dlg.build_rule())
            self.on_changed()

    def _toggle_rule(self) -> None:
        rule = self._selected_rule()
        if not rule:
            return
        rule.enabled = not rule.enabled
        self.repo.save_category_rule(rule)
        self.on_changed()

    def _delete_rule(self) -> None:
        rule = self._selected_rule()
        if not rule or rule.id is None:
            return
        if QMessageBox.question(self, "Eliminar regla", f"¿Eliminar la regla '{rule.keyword}'?") == QMessageBox.StandardButton.Yes:
            self.repo.delete_category_rule(rule.id)
            self.on_changed()

    def _selected_adj(self) -> Adjustment | None:
        row = self.adj_table.currentRow()
        if row < 0:
            return None
        aid = self.adj_table.item(row, 0).data(Qt.ItemDataRole.UserRole)
        return next((a for a in self._adjustments if a.id == aid), None)

    def _add_adj(self) -> None:
        dlg = AdjustmentDialog(None, self)
        if dlg.exec() == QDialog.DialogCode.Accepted:
            self.repo.save_adjustment(dlg.build_adjustment())
            self.on_changed()

    def _edit_adj(self) -> None:
        adj = self._selected_adj()
        if not adj:
            return
        dlg = AdjustmentDialog(adj, self)
        if dlg.exec() == QDialog.DialogCode.Accepted:
            self.repo.save_adjustment(dlg.build_adjustment())
            self.on_changed()

    def _toggle_adj(self) -> None:
        adj = self._selected_adj()
        if not adj:
            return
        adj.enabled = not adj.enabled
        self.repo.save_adjustment(adj)
        self.on_changed()

    def _delete_adj(self) -> None:
        adj = self._selected_adj()
        if not adj or adj.id is None:
            return
        if QMessageBox.question(self, "Eliminar ajuste", f"¿Eliminar el ajuste '{adj.name}'?") == QMessageBox.StandardButton.Yes:
            self.repo.delete_adjustment(adj.id)
            self.on_changed()
