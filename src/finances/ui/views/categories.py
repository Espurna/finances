from __future__ import annotations

from typing import Callable

from PySide6.QtCore import Qt
from PySide6.QtWidgets import (
    QFrame,
    QGridLayout,
    QHBoxLayout,
    QLabel,
    QListWidget,
    QListWidgetItem,
    QPushButton,
    QScrollArea,
    QVBoxLayout,
    QWidget,
)

from finances.domain.ai_export import format_eur
from finances.domain.analytics import DashboardSnapshot, MonthOutliers
from finances.ui.charts import (
    ChartCanvas,
    draw_categories_stacked_chart,
    draw_ine_comparison_chart,
)
from finances.ui.styles import CategoryColorRegistry


class CategoryPillButton(QPushButton):
    def __init__(self, category: str, avg_val: float, color: str, active: bool) -> None:
        super().__init__()
        self.category = category
        self._color = color
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.setToolTip("1 Clic: Mostrar/Ocultar | Shift+Clic: Aislar solo esta categoría")
        self.update_state(avg_val, active)

    def update_state(self, avg_val: float, active: bool) -> None:
        self.setText(f"● {self.category} ({format_eur(avg_val)})")
        if active:
            self.setStyleSheet(
                f"QPushButton {{ background: #ffffff; color: #1e293b; border: 1.5px solid {self._color}; "
                f"border-radius: 14px; padding: 4px 10px; font-size: 11px; font-weight: 600; }}"
            )
        else:
            self.setStyleSheet(
                "QPushButton { background: #f1f5f9; color: #94a3b8; border: 1px solid #e2e8f0; "
                "border-radius: 14px; padding: 4px 10px; font-size: 11px; }"
            )


class CategoriesView(QScrollArea):
    def __init__(
        self,
        color_registry: CategoryColorRegistry,
        outliers_provider: Callable[[str], MonthOutliers],
    ) -> None:
        super().__init__()
        self.setWidgetResizable(True)
        self.color_registry = color_registry
        self.outliers_provider = outliers_provider
        self.selected_categories: set[str] = set()
        self.known_categories: set[str] = set()
        self._pill_buttons: dict[str, CategoryPillButton] = {}
        self._last_pill_order: list[str] = []
        self._last_snapshot: DashboardSnapshot | None = None

        container = QWidget()
        self.setWidget(container)
        root = QVBoxLayout(container)
        root.setContentsMargins(20, 20, 20, 20)
        root.setSpacing(16)

        # 1. Smart Categories & Outliers Card
        cat_card = QFrame()
        cat_card.setProperty("card", True)
        c_layout = QVBoxLayout(cat_card)
        c_layout.setContentsMargins(16, 14, 16, 14)
        c_layout.setSpacing(10)

        ch = QLabel("Desglose Inteligente de Categorías")
        ch.setProperty("heading", True)
        cs = QLabel(
            "1 Clic = Mostrar/Ocultar | Shift+Clic = Aislar categoría | Clic en una barra del mes = Ver Outliers del mes."
        )
        cs.setProperty("subheading", True)
        c_layout.addWidget(ch)
        c_layout.addWidget(cs)

        btn_row = QHBoxLayout()
        btn_all = QPushButton("Marcar Todas")
        btn_all.setProperty("variant", "primary")
        btn_all.clicked.connect(self._select_all)
        btn_none = QPushButton("Ocultar Todas")
        btn_none.clicked.connect(self._clear_all)
        btn_row.addWidget(btn_all)
        btn_row.addWidget(btn_none)
        btn_row.addStretch()
        c_layout.addLayout(btn_row)

        self.pills_scroll = QScrollArea()
        self.pills_scroll.setWidgetResizable(True)
        self.pills_scroll.setMaximumHeight(130)
        self.pills_container = QWidget()
        self.pills_grid = QGridLayout(self.pills_container)
        self.pills_grid.setContentsMargins(2, 2, 2, 2)
        self.pills_grid.setSpacing(6)
        self.pills_scroll.setWidget(self.pills_container)
        c_layout.addWidget(self.pills_scroll)

        self.cat_canvas = ChartCanvas(width=8.5, height=3.8, dpi=100)
        self.cat_canvas.setMinimumHeight(320)
        c_layout.addWidget(self.cat_canvas)

        # Month Outliers drill-down panel
        self.outliers_frame = QFrame()
        self.outliers_frame.setProperty("subcard", True)
        self.outliers_frame.setStyleSheet(
            "QFrame[subcard='true'] { background: #eef2ff; border: 1px solid #c7d2fe; border-radius: 10px; }"
        )
        self.outliers_frame.setVisible(False)
        o_layout = QVBoxLayout(self.outliers_frame)
        o_layout.setContentsMargins(14, 12, 14, 12)

        o_header = QHBoxLayout()
        self.outliers_title = QLabel("Análisis del Mes")
        self.outliers_title.setStyleSheet("font-size: 14px; font-weight: 700; color: #312e81; background: transparent;")
        close_btn = QPushButton("Cerrar")
        close_btn.clicked.connect(lambda: self.outliers_frame.setVisible(False))
        o_header.addWidget(self.outliers_title)
        o_header.addStretch()
        o_header.addWidget(close_btn)
        o_layout.addLayout(o_header)

        o_cols = QHBoxLayout()
        o_cols.setSpacing(14)

        left_box = QVBoxLayout()
        l1 = QLabel("TOP 5 CATEGORÍAS (+ GASTO)")
        l1.setStyleSheet("font-size: 11px; font-weight: 700; color: #475569; background: transparent;")
        self.top_cats_list = QListWidget()
        self.top_cats_list.setMaximumHeight(145)
        left_box.addWidget(l1)
        left_box.addWidget(self.top_cats_list)

        right_box = QVBoxLayout()
        l2 = QLabel("TOP 5 GASTOS OUTLIERS INDIVIDUALES")
        l2.setStyleSheet("font-size: 11px; font-weight: 700; color: #dc2626; background: transparent;")
        self.top_outliers_list = QListWidget()
        self.top_outliers_list.setMaximumHeight(145)
        right_box.addWidget(l2)
        right_box.addWidget(self.top_outliers_list)

        o_cols.addLayout(left_box)
        o_cols.addLayout(right_box)
        o_layout.addLayout(o_cols)
        c_layout.addWidget(self.outliers_frame)

        root.addWidget(cat_card)

        # 2. INE Family Comparison Card
        ine_card = QFrame()
        ine_card.setProperty("card", True)
        i_layout = QVBoxLayout(ine_card)
        i_layout.setContentsMargins(16, 14, 16, 14)
        i_layout.setSpacing(8)

        ih = QLabel("Comparativa vs Familia Media Española (4 Miembros - Estimación INE)")
        ih.setProperty("heading", True)
        isub = QLabel(
            "Compara tu gasto medio mensual en 8 áreas clave contra la media nacional. Puedes personalizar el mapeo en Reglas y Ajustes."
        )
        isub.setProperty("subheading", True)
        i_layout.addWidget(ih)
        i_layout.addWidget(isub)

        self.ine_canvas = ChartCanvas(width=8.5, height=3.5, dpi=100)
        self.ine_canvas.setMinimumHeight(300)
        i_layout.addWidget(self.ine_canvas)
        root.addWidget(ine_card)
        root.addStretch()

    def update_data(self, snapshot: DashboardSnapshot) -> None:
        self._last_snapshot = snapshot
        for cat in snapshot.categories:
            if cat not in self.known_categories:
                self.known_categories.add(cat)
                self.selected_categories.add(cat)

        self._render_pills()
        self._redraw_categories_chart()
        draw_ine_comparison_chart(
            self.ine_canvas,
            snapshot.ine_labels,
            snapshot.ine_user_values,
            snapshot.ine_family_values,
        )

    def _render_pills(self) -> None:
        if not self._last_snapshot:
            return

        cats = self._last_snapshot.categories
        if cats == self._last_pill_order:
            for cat in cats:
                btn = self._pill_buttons.get(cat)
                if btn is not None:
                    btn.update_state(
                        self._last_snapshot.category_averages.get(cat, 0.0),
                        cat in self.selected_categories,
                    )
            return

        while self.pills_grid.count():
            item = self.pills_grid.takeAt(0)
            if item.widget():
                item.widget().deleteLater()
        self._pill_buttons.clear()

        cols = 4
        for idx, cat in enumerate(cats):
            avg_val = self._last_snapshot.category_averages.get(cat, 0.0)
            color = self.color_registry.get(cat)
            btn = CategoryPillButton(cat, avg_val, color, cat in self.selected_categories)
            btn.clicked.connect(lambda checked=False, c=cat: self._on_pill_clicked(c))
            self.pills_grid.addWidget(btn, idx // cols, idx % cols)
            self._pill_buttons[cat] = btn
        self._last_pill_order = list(cats)

    def _on_pill_clicked(self, cat: str) -> None:
        from PySide6.QtWidgets import QApplication

        mods = QApplication.keyboardModifiers()
        if mods & Qt.KeyboardModifier.ShiftModifier:
            self.selected_categories = {cat}
        else:
            if cat in self.selected_categories:
                self.selected_categories.remove(cat)
            else:
                self.selected_categories.add(cat)
        self._render_pills()
        self._redraw_categories_chart()

    def _select_all(self) -> None:
        if not self._last_snapshot:
            return
        self.selected_categories = set(self._last_snapshot.categories)
        self._render_pills()
        self._redraw_categories_chart()

    def _clear_all(self) -> None:
        self.selected_categories.clear()
        self._render_pills()
        self._redraw_categories_chart()

    def _redraw_categories_chart(self) -> None:
        if not self._last_snapshot:
            return
        active = [c for c in self._last_snapshot.categories if c in self.selected_categories]
        color_map = {c: self.color_registry.get(c) for c in active}
        draw_categories_stacked_chart(
            self.cat_canvas,
            self._last_snapshot.filtered_months,
            active,
            self._last_snapshot.category_monthly_series,
            color_map,
            on_month_click=self._show_month_outliers,
        )

    def _show_month_outliers(self, year_month: str) -> None:
        outliers = self.outliers_provider(year_month)
        self.outliers_title.setText(f"Análisis del Mes: {year_month}")
        self.top_cats_list.clear()
        if outliers.top_categories:
            for cat, total in outliers.top_categories:
                self.top_cats_list.addItem(QListWidgetItem(f"{cat}:  {format_eur(total)}"))
        else:
            self.top_cats_list.addItem("Sin gastos registrables este mes.")

        self.top_outliers_list.clear()
        if outliers.top_transactions:
            for tx in outliers.top_transactions:
                self.top_outliers_list.addItem(
                    QListWidgetItem(f"{format_eur(abs(tx.amount))}  |  {tx.concept}  ({tx.category}, {tx.tx_date})")
                )
        else:
            self.top_outliers_list.addItem("Sin transacciones registrables.")

        self.outliers_frame.setVisible(True)
