from __future__ import annotations

from typing import Callable

import matplotlib
matplotlib.use("QtAgg")

from matplotlib.backends.backend_qtagg import FigureCanvasQTAgg
from matplotlib.figure import Figure
import numpy as np

from finances.domain.ai_export import format_eur
from finances.domain.models import BudgetBreakdown, FocusHistoryPoint, ProjectionResult


class ChartCanvas(FigureCanvasQTAgg):
    def __init__(self, width: float = 6.0, height: float = 3.5, dpi: int = 100) -> None:
        self.fig = Figure(figsize=(width, height), dpi=dpi, facecolor="#ffffff")
        self.ax = self.fig.add_subplot(111)
        super().__init__(self.fig)
        self._click_cid: int | None = None

    def reset_axes(self):
        if self._click_cid is not None:
            self.mpl_disconnect(self._click_cid)
            self._click_cid = None
        self.ax.clear()
        self.ax.set_facecolor("#ffffff")
        for spine in ("top", "right"):
            self.ax.spines[spine].set_visible(False)
        self.ax.spines["left"].set_color("#cbd5e1")
        self.ax.spines["bottom"].set_color("#cbd5e1")
        self.ax.tick_params(colors="#475569", labelsize=9)
        return self.ax


def draw_budget_donut(canvas: ChartCanvas, budget: BudgetBreakdown) -> None:
    ax = canvas.reset_axes()
    labels = [
        "Ahorro / Inversión",
        "Compra Semanal",
        "Resto Necesidades",
        "Ocio & Amazon",
        "Ropa & Calzado",
        "Belleza & Estética",
        "Resto Deseos",
        "Remanente",
    ]
    values = [
        budget.ahorro,
        budget.compra,
        budget.nec_resto,
        budget.amazon,
        budget.ropa,
        budget.belleza,
        budget.des_resto,
        budget.remanente,
    ]
    colors = [
        "#10b981", "#3b82f6", "#f97316", "#f59e0b",
        "#a855f7", "#ec4899", "#06b6d4", "#e2e8f0",
    ]
    total = sum(v for v in values if v > 0)
    if total <= 0:
        ax.text(0.5, 0.5, "Sin datos de ingresos/gastos", ha="center", va="center", color="#94a3b8")
        ax.axis("off")
        canvas.draw_idle()
        return

    filtered = [(l, v, c) for l, v, c in zip(labels, values, colors) if v > 0.01]
    wedges, _ = ax.pie(
        [v for _, v, _ in filtered],
        colors=[c for _, _, c in filtered],
        startangle=90,
        wedgeprops={"width": 0.36, "edgecolor": "#ffffff", "linewidth": 1.5},
    )
    legend_labels = [f"{l}: {format_eur(v)}" for l, v, _ in filtered]
    ax.legend(
        wedges,
        legend_labels,
        loc="center left",
        bbox_to_anchor=(1.0, 0.5),
        frameon=False,
        fontsize=8.5,
    )
    ax.set_aspect("equal")
    canvas.fig.subplots_adjust(left=0.04, right=0.58, top=0.95, bottom=0.05)
    canvas.draw_idle()


def draw_sparkline(
    canvas: ChartCanvas,
    points: list[FocusHistoryPoint],
    main_color: str,
    light_color: str,
) -> None:
    ax = canvas.reset_axes()
    if not points:
        ax.axis("off")
        canvas.draw_idle()
        return

    xs = np.arange(len(points))
    vals = [p.value for p in points]
    colors = [light_color] * (len(points) - 1) + [main_color]
    ax.bar(xs, vals, color=colors, width=0.65)
    ax.set_xticks(xs)
    ax.set_xticklabels([p.month_short for p in points], fontsize=8, color="#64748b")
    ax.set_yticks([])
    ax.spines["left"].set_visible(False)
    ax.spines["bottom"].set_color("#e2e8f0")
    max_v = max(vals) if vals else 1.0
    ax.set_ylim(0, max(max_v * 1.15, 1.0))
    canvas.fig.tight_layout(pad=0.3)
    canvas.draw_idle()


def draw_categories_stacked_chart(
    canvas: ChartCanvas,
    months: list[str],
    active_categories: list[str],
    series_map: dict[str, list[float]],
    color_map: dict[str, str],
    on_month_click: Callable[[str], None] | None = None,
) -> None:
    ax = canvas.reset_axes()
    if not months or not active_categories:
        ax.text(0.5, 0.5, "Sin categorías seleccionadas o sin datos", ha="center", va="center", color="#94a3b8")
        ax.axis("off")
        canvas.draw_idle()
        return

    xs = np.arange(len(months))
    bottom = np.zeros(len(months))

    for cat in active_categories:
        vals = np.array(series_map.get(cat, [0.0] * len(months)), dtype=float)
        ax.bar(
            xs,
            vals,
            bottom=bottom,
            label=cat,
            color=color_map.get(cat, "#3b82f6"),
            edgecolor="#ffffff",
            linewidth=0.5,
            width=0.72,
        )
        bottom += vals

    step = max(1, len(months) // 14)
    ax.set_xticks(xs[::step])
    ax.set_xticklabels(months[::step], rotation=35, ha="right", fontsize=8.5)
    ax.yaxis.grid(True, linestyle="--", alpha=0.35, color="#cbd5e1")
    ax.set_axisbelow(True)
    ax.set_ylabel("€ / mes", fontsize=9, color="#64748b")

    if on_month_click is not None:
        def _handle_click(event) -> None:
            if event.inaxes != ax or event.xdata is None:
                return
            idx = int(round(event.xdata))
            if 0 <= idx < len(months):
                on_month_click(months[idx])

        canvas._click_cid = canvas.mpl_connect("button_press_event", _handle_click)

    canvas.fig.subplots_adjust(left=0.10, right=0.98, top=0.95, bottom=0.22)
    canvas.draw_idle()


def draw_ine_comparison_chart(
    canvas: ChartCanvas,
    labels: list[str],
    user_vals: list[float],
    fam_vals: list[float],
) -> None:
    ax = canvas.reset_axes()
    if not labels:
        ax.axis("off")
        canvas.draw_idle()
        return

    xs = np.arange(len(labels))
    w = 0.36
    ax.bar(xs - w / 2, user_vals, width=w, label="Tu Gasto Medio Mensual", color="#3b82f6")
    ax.bar(xs + w / 2, fam_vals, width=w, label="Familia Media (4 pers. INE)", color="#cbd5e1")
    ax.set_xticks(xs)
    ax.set_xticklabels(labels, rotation=20, ha="right", fontsize=8.5)
    ax.yaxis.grid(True, linestyle="--", alpha=0.35, color="#cbd5e1")
    ax.set_axisbelow(True)
    ax.set_ylabel("€ / mes", fontsize=9, color="#64748b")
    ax.legend(frameon=False, fontsize=9)
    canvas.fig.subplots_adjust(left=0.10, right=0.98, top=0.95, bottom=0.22)
    canvas.draw_idle()


def draw_503020_chart(canvas: ChartCanvas, budget: BudgetBreakdown) -> None:
    ax = canvas.reset_axes()
    labels = ["Necesidades\n(Meta 50%)", "Deseos\n(Meta 30%)", "Ahorro\n(Meta 20%)"]
    actual = [budget.pct_needs, budget.pct_wants, budget.pct_savings]
    ideal = [50.0, 30.0, 20.0]

    xs = np.arange(3)
    w = 0.35
    bars = ax.bar(xs - w / 2, actual, width=w, color=["#f97316", "#ec4899", "#10b981"], label="Tu Realidad (%)")
    ax.bar(xs + w / 2, ideal, width=w, color="#e2e8f0", label="Ideal 50/30/20 (%)")
    for bar, val in zip(bars, actual):
        ax.text(
            bar.get_x() + bar.get_width() / 2,
            bar.get_height() + 1.5,
            f"{val:.1f}%",
            ha="center",
            va="bottom",
            fontsize=8.5,
            fontweight="bold",
            color="#334155",
        )
    ax.set_xticks(xs)
    ax.set_xticklabels(labels, fontsize=8.5)
    ax.set_ylim(0, max(100.0, max(actual, default=0.0) + 15.0))
    ax.yaxis.grid(True, linestyle="--", alpha=0.35, color="#cbd5e1")
    ax.set_axisbelow(True)
    ax.legend(frameon=False, fontsize=8.5)
    canvas.fig.subplots_adjust(left=0.12, right=0.97, top=0.94, bottom=0.18)
    canvas.draw_idle()


def draw_annual_chart(
    canvas: ChartCanvas,
    years: list[str],
    income: list[float],
    expenses: list[float],
    savings: list[float],
) -> None:
    ax = canvas.reset_axes()
    if not years:
        ax.text(0.5, 0.5, "Sin datos anuales", ha="center", va="center", color="#94a3b8")
        ax.axis("off")
        canvas.draw_idle()
        return

    xs = np.arange(len(years))
    w = 0.26
    ax.bar(xs - w, income, width=w, color="#3b82f6", label="Ingresos")
    ax.bar(xs, expenses, width=w, color="#ef4444", label="Gastos")
    ax.bar(xs + w, savings, width=w, color="#10b981", label="Ahorro")
    ax.set_xticks(xs)
    ax.set_xticklabels(years, fontsize=9)
    ax.yaxis.grid(True, linestyle="--", alpha=0.35, color="#cbd5e1")
    ax.set_axisbelow(True)
    ax.legend(frameon=False, fontsize=8.5)
    canvas.fig.subplots_adjust(left=0.12, right=0.97, top=0.94, bottom=0.18)
    canvas.draw_idle()


def draw_evolution_chart(
    canvas: ChartCanvas,
    months: list[str],
    income: list[float],
    expenses: list[float],
    savings: list[float],
) -> None:
    ax = canvas.reset_axes()
    if not months:
        ax.text(0.5, 0.5, "Sin datos mensuales", ha="center", va="center", color="#94a3b8")
        ax.axis("off")
        canvas.draw_idle()
        return

    xs = np.arange(len(months))
    ax.plot(xs, income, color="#3b82f6", linewidth=2, label="Ingresos")
    ax.plot(xs, expenses, color="#ef4444", linewidth=2, label="Gastos")
    ax.plot(xs, savings, color="#10b981", linewidth=2, label="Ahorro")
    ax.fill_between(xs, savings, color="#10b981", alpha=0.12)

    step = max(1, len(months) // 14)
    ax.set_xticks(xs[::step])
    ax.set_xticklabels(months[::step], rotation=35, ha="right", fontsize=8.5)
    ax.yaxis.grid(True, linestyle="--", alpha=0.35, color="#cbd5e1")
    ax.set_axisbelow(True)
    ax.legend(frameon=False, fontsize=9)
    canvas.fig.subplots_adjust(left=0.10, right=0.98, top=0.95, bottom=0.22)
    canvas.draw_idle()


def draw_projection_chart(canvas: ChartCanvas, result: ProjectionResult) -> None:
    ax = canvas.reset_axes()
    if not result.years_labels:
        ax.text(0.5, 0.5, "Sin datos suficientes para proyectar", ha="center", va="center", color="#94a3b8")
        ax.axis("off")
        canvas.draw_idle()
        return

    xs = np.arange(len(result.years_labels))
    contrib = np.array(result.contributed_series, dtype=float)
    rets = np.array(result.returns_series, dtype=float)

    ax.stackplot(
        xs,
        contrib,
        rets,
        labels=["Capital Aportado", "Rendimiento Inversión"],
        colors=["#3b82f6", "#10b981"],
        alpha=0.55,
    )
    ax.axhline(result.goal_amount, color="#eab308", linestyle="--", linewidth=2, label=f"Meta ({format_eur(result.goal_amount)})")

    step = max(1, len(xs) // 12)
    ax.set_xticks(xs[::step])
    ax.set_xticklabels(result.years_labels[::step], fontsize=8.5)
    ax.yaxis.set_major_formatter(lambda v, _: f"{int(v / 1000)}k€" if v >= 1000 else f"{int(v)}€")
    ax.yaxis.grid(True, linestyle="--", alpha=0.35, color="#cbd5e1")
    ax.set_axisbelow(True)
    ax.legend(loc="upper left", frameon=False, fontsize=9)
    canvas.fig.subplots_adjust(left=0.10, right=0.98, top=0.95, bottom=0.14)
    canvas.draw_idle()
