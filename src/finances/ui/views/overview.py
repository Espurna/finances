from __future__ import annotations

from PySide6.QtCore import QRectF, Qt
from PySide6.QtGui import QColor, QFont, QPainter
from PySide6.QtWidgets import (
    QFrame,
    QGridLayout,
    QHBoxLayout,
    QLabel,
    QProgressBar,
    QScrollArea,
    QVBoxLayout,
    QWidget,
)

from finances.domain.ai_export import format_eur
from finances.domain.analytics import DashboardSnapshot
from finances.domain.models import FocusHistoryPoint, FocusMetric, UserKPI
from finances.ui.charts import ChartCanvas, draw_budget_donut


class SparklineWidget(QWidget):
    """Lightweight native QPainter bar sparkline (avoids Matplotlib overhead)."""

    def __init__(self, main_color: str, light_color: str) -> None:
        super().__init__()
        self._points: list[FocusHistoryPoint] = []
        self._main_color = QColor(main_color)
        self._light_color = QColor(light_color)
        self.setFixedHeight(78)

    def set_points(self, points: list[FocusHistoryPoint]) -> None:
        self._points = points
        if points:
            tip = "\n".join(f"{p.year_month}: {format_eur(p.value)}" for p in points)
            self.setToolTip(tip)
        else:
            self.setToolTip("")
        self.update()

    def paintEvent(self, event) -> None:
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        w = self.width()
        h = self.height()
        label_h = 16
        chart_h = max(10, h - label_h - 6)

        # Baseline
        painter.setPen(QColor("#e2e8f0"))
        painter.drawLine(4, chart_h + 2, w - 4, chart_h + 2)

        if not self._points:
            return

        n = len(self._points)
        max_v = max((p.value for p in self._points), default=0.0) or 1.0
        slot_w = (w - 8) / n
        bar_w = max(8.0, slot_w * 0.62)

        font = QFont()
        font.setPointSize(8)
        painter.setFont(font)

        for idx, pt in enumerate(self._points):
            x = 4 + idx * slot_w + (slot_w - bar_w) / 2.0
            bar_h = max(3.0, (pt.value / max_v) * (chart_h - 4))
            y = chart_h + 2 - bar_h
            color = self._main_color if idx == n - 1 else self._light_color
            painter.setPen(Qt.PenStyle.NoPen)
            painter.setBrush(color)
            painter.drawRoundedRect(QRectF(x, y, bar_w, bar_h), 3.0, 3.0)

            painter.setPen(QColor("#64748b"))
            painter.drawText(
                QRectF(4 + idx * slot_w, chart_h + 4, slot_w, label_h),
                Qt.AlignmentFlag.AlignCenter,
                pt.month_short,
            )


class KPICard(QFrame):
    def __init__(self, title: str, accent_color: str) -> None:
        super().__init__()
        self.setProperty("card", True)
        self.setStyleSheet(f"QFrame[card='true'] {{ border-top: 4px solid {accent_color}; }}")

        layout = QVBoxLayout(self)
        layout.setContentsMargins(16, 14, 16, 14)
        layout.setSpacing(10)

        self.title_lbl = QLabel(title)
        self.title_lbl.setProperty("heading", True)
        layout.addWidget(self.title_lbl)

        grid = QGridLayout()
        grid.setSpacing(10)
        self.labels: dict[str, QLabel] = {}

        specs = [
            ("income", "Ingresos / Mes", 0, 0, "#0f172a"),
            ("expenses", "Gastos / Mes", 0, 1, "#0f172a"),
            ("savings_rate", "Tasa Ahorro", 0, 2, "#059669"),
            ("hourly", "Sueldo por Hora", 1, 0, accent_color),
            ("burn_rate", "Burn Rate", 1, 1, "#dc2626"),
            ("emergency", "Fondo Emergencia (8m)", 1, 2, "#7c3aed"),
        ]
        for key, text, r, c, color in specs:
            box = QFrame()
            box.setProperty("subcard", True)
            bl = QVBoxLayout(box)
            bl.setContentsMargins(10, 8, 10, 8)
            bl.setSpacing(2)
            l_name = QLabel(text)
            l_name.setProperty("kpiLabel", True)
            l_val = QLabel("--")
            l_val.setProperty("kpiValue", True)
            l_val.setStyleSheet(f"color: {color}; font-size: 16px; font-weight: 800; background: transparent;")
            bl.addWidget(l_name)
            bl.addWidget(l_val)
            grid.addWidget(box, r, c)
            self.labels[key] = l_val

        layout.addLayout(grid)

    def update_kpi(self, kpi: UserKPI) -> None:
        self.title_lbl.setText(f"Métricas {kpi.owner.upper()} ({kpi.weekly_hours:g}h/sem)")
        if kpi.num_months == 0:
            for lbl in self.labels.values():
                lbl.setText("--")
            return
        self.labels["income"].setText(format_eur(kpi.avg_income))
        self.labels["expenses"].setText(format_eur(kpi.avg_expenses))
        self.labels["savings_rate"].setText(f"{kpi.savings_rate_pct:.1f}%")
        self.labels["hourly"].setText(f"{kpi.hourly_wage:.1f} €/h")
        self.labels["burn_rate"].setText(f"{kpi.burn_rate_pct:.1f}%")
        self.labels["emergency"].setText(format_eur(kpi.emergency_fund_8m))


class FocusCard(QFrame):
    def __init__(self, title: str, main_color: str, light_color: str) -> None:
        super().__init__()
        self.main_color = main_color
        self.light_color = light_color
        self.setProperty("subcard", True)

        layout = QVBoxLayout(self)
        layout.setContentsMargins(12, 10, 12, 10)
        layout.setSpacing(6)

        self.title_lbl = QLabel(title.upper())
        self.title_lbl.setStyleSheet("font-size: 11px; font-weight: 700; color: #64748b; background: transparent;")
        self.val_lbl = QLabel("0 €")
        self.val_lbl.setStyleSheet("font-size: 20px; font-weight: 800; color: #0f172a; background: transparent;")

        self.sparkline = SparklineWidget(main_color, light_color)

        self.trend_lbl = QLabel("Sin datos previos")
        self.trend_lbl.setWordWrap(True)
        self.trend_lbl.setStyleSheet("font-size: 11px; color: #64748b; background: transparent;")

        layout.addWidget(self.title_lbl)
        layout.addWidget(self.val_lbl)
        layout.addWidget(self.sparkline)
        layout.addWidget(self.trend_lbl)

    def update_metric(self, metric: FocusMetric) -> None:
        self.val_lbl.setText(format_eur(metric.current_value))
        self.sparkline.set_points(metric.history)
        if metric.pct_change is None:
            self.trend_lbl.setText("Sin datos previos")
            self.trend_lbl.setStyleSheet("font-size: 11px; color: #64748b; background: transparent;")
        else:
            sign = "+" if metric.pct_change > 0 else ""
            is_bad = metric.pct_change > 0
            color = "#dc2626" if is_bad else "#059669"
            arrow = "▲" if is_bad else "▼"
            self.trend_lbl.setText(
                f"{arrow} {sign}{metric.pct_change:.1f}% vs media ({metric.prev_months_count}m ant.: {format_eur(metric.prev_avg)})"
            )
            self.trend_lbl.setStyleSheet(f"font-size: 11px; font-weight: 700; color: {color}; background: transparent;")


class OverviewView(QScrollArea):
    def __init__(self) -> None:
        super().__init__()
        self.setWidgetResizable(True)

        container = QWidget()
        self.setWidget(container)
        root = QVBoxLayout(container)
        root.setContentsMargins(20, 20, 20, 20)
        root.setSpacing(16)

        # 1. KPI cards (Pau & Alba)
        kpi_row = QHBoxLayout()
        kpi_row.setSpacing(16)
        self.pau_card = KPICard("Métricas PAU", "#3b82f6")
        self.alba_card = KPICard("Métricas ALBA", "#ec4899")
        kpi_row.addWidget(self.pau_card)
        kpi_row.addWidget(self.alba_card)
        root.addLayout(kpi_row)

        # 2. Budget Flow card
        budget_card = QFrame()
        budget_card.setProperty("card", True)
        budget_card.setStyleSheet("QFrame[card='true'] { border-top: 4px solid #4f46e5; }")
        b_layout = QVBoxLayout(budget_card)
        b_layout.setContentsMargins(16, 14, 16, 14)
        b_layout.setSpacing(10)

        bh = QLabel("Área de Presupuesto: Destino de Ingresos")
        bh.setProperty("heading", True)
        bs = QLabel("Distribución media mensual de ingresos durante el periodo seleccionado.")
        bs.setProperty("subheading", True)
        b_layout.addWidget(bh)
        b_layout.addWidget(bs)

        b_content = QHBoxLayout()
        b_content.setSpacing(20)

        left_col = QVBoxLayout()
        left_col.setSpacing(8)
        inc_box = QFrame()
        inc_box.setProperty("subcard", True)
        inc_l = QVBoxLayout(inc_box)
        inc_l.setContentsMargins(12, 10, 12, 10)
        inc_t = QLabel("INGRESOS TOTALES (MEDIA MES)")
        inc_t.setAlignment(Qt.AlignmentFlag.AlignCenter)
        inc_t.setStyleSheet("font-size: 10px; font-weight: 700; color: #64748b; background: transparent;")
        self.total_inc_lbl = QLabel("0 € /m")
        self.total_inc_lbl.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.total_inc_lbl.setStyleSheet("font-size: 24px; font-weight: 900; color: #0f172a; background: transparent;")
        inc_l.addWidget(inc_t)
        inc_l.addWidget(self.total_inc_lbl)
        left_col.addWidget(inc_box)

        self.budget_bars: dict[str, tuple[QLabel, QProgressBar]] = {}
        bar_specs = [
            ("ahorro", "Ahorro / Inversión", "#10b981"),
            ("compra", "Compra Semanal", "#3b82f6"),
            ("nec_resto", "Resto Necesidades", "#f97316"),
            ("amazon", "Ocio & Amazon", "#f59e0b"),
            ("ropa", "Ropa & Calzado", "#a855f7"),
            ("belleza", "Belleza & Estética", "#ec4899"),
            ("des_resto", "Resto Deseos / Ocio", "#06b6d4"),
        ]
        for key, label, color in bar_specs:
            row_h = QHBoxLayout()
            l_name = QLabel(label)
            l_name.setStyleSheet(f"font-size: 11px; font-weight: 700; color: {color}; background: transparent;")
            l_pct = QLabel("0.0%")
            l_pct.setAlignment(Qt.AlignmentFlag.AlignRight)
            l_pct.setStyleSheet("font-size: 11px; font-weight: 800; color: #334155; background: transparent;")
            row_h.addWidget(l_name)
            row_h.addWidget(l_pct)
            bar = QProgressBar()
            bar.setRange(0, 1000)
            bar.setTextVisible(False)
            bar.setStyleSheet(f"QProgressBar::chunk {{ background-color: {color}; border-radius: 4px; }}")
            left_col.addLayout(row_h)
            left_col.addWidget(bar)
            self.budget_bars[key] = (l_pct, bar)

        left_col.addStretch()
        b_content.addLayout(left_col, 2)

        self.donut_canvas = ChartCanvas(width=5.8, height=3.2, dpi=100)
        self.donut_canvas.setMinimumHeight(290)
        b_content.addWidget(self.donut_canvas, 3)

        b_layout.addLayout(b_content)
        root.addWidget(budget_card)

        # 3. Focus Area card
        focus_card = QFrame()
        focus_card.setProperty("card", True)
        focus_card.setStyleSheet("QFrame[card='true'] { border-top: 4px solid #f43f5e; }")
        f_layout = QVBoxLayout(focus_card)
        f_layout.setContentsMargins(16, 14, 16, 14)
        f_layout.setSpacing(10)

        fh = QLabel("Área de Foco")
        fh.setProperty("heading", True)
        self.focus_sub_lbl = QLabel("Analizando el último mes con datos contra la media de los meses anteriores.")
        self.focus_sub_lbl.setProperty("subheading", True)
        f_layout.addWidget(fh)
        f_layout.addWidget(self.focus_sub_lbl)

        f_grid = QGridLayout()
        f_grid.setSpacing(12)
        self.focus_cards: dict[str, FocusCard] = {
            "compra": FocusCard("Compra Semanal", "#3b82f6", "#bfdbfe"),
            "amazon": FocusCard("Ocio & Amazon", "#f97316", "#fed7aa"),
            "ropa": FocusCard("Ropa & Calzado", "#a855f7", "#e9d5ff"),
            "belleza": FocusCard("Belleza & Estética", "#ec4899", "#fbcfe8"),
        }
        for idx, card in enumerate(self.focus_cards.values()):
            f_grid.addWidget(card, 0, idx)
        f_layout.addLayout(f_grid)
        root.addWidget(focus_card)
        root.addStretch()

    def update_data(self, kpis: dict[str, UserKPI], snapshot: DashboardSnapshot) -> None:
        if "Pau" in kpis:
            self.pau_card.update_kpi(kpis["Pau"])
        if "Alba" in kpis:
            self.alba_card.update_kpi(kpis["Alba"])

        b = snapshot.budget
        self.total_inc_lbl.setText(f"{format_eur(b.avg_income)} /m")
        vals = {
            "ahorro": b.ahorro,
            "compra": b.compra,
            "nec_resto": b.nec_resto,
            "amazon": b.amazon,
            "ropa": b.ropa,
            "belleza": b.belleza,
            "des_resto": b.des_resto,
        }
        for key, val in vals.items():
            pct = (val / b.avg_income * 100.0) if b.avg_income > 0 else 0.0
            lbl, bar = self.budget_bars[key]
            lbl.setText(f"{pct:.1f}% ({format_eur(val)})")
            bar.setValue(min(1000, max(0, int(pct * 10))))

        draw_budget_donut(self.donut_canvas, b)

        if snapshot.focus_current_month:
            self.focus_sub_lbl.setText(
                f"Último mes registrado: {snapshot.focus_current_month} vs media de meses previos (independiente del filtro de fechas)."
            )
        else:
            self.focus_sub_lbl.setText("Importa tus CSVs para analizar el Área de Foco.")

        for fm in snapshot.focus_metrics:
            if fm.key in self.focus_cards:
                self.focus_cards[fm.key].update_metric(fm)
