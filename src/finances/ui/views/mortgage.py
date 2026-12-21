from __future__ import annotations

from PySide6.QtCore import Qt
from PySide6.QtWidgets import (
    QDoubleSpinBox,
    QFrame,
    QGridLayout,
    QHBoxLayout,
    QLabel,
    QScrollArea,
    QSpinBox,
    QVBoxLayout,
    QWidget,
)

from finances.domain.ai_export import format_eur
from finances.domain.mortgage import calculate_mortgage


class MortgageView(QScrollArea):
    def __init__(self) -> None:
        super().__init__()
        self.setWidgetResizable(True)
        self._avg_income = 0.0
        self._avg_savings = 0.0
        self._view_label = "Ambos"

        container = QWidget()
        self.setWidget(container)
        root = QVBoxLayout(container)
        root.setContentsMargins(20, 20, 20, 20)
        root.setSpacing(16)

        card = QFrame()
        card.setProperty("card", True)
        card.setStyleSheet("QFrame[card='true'] { border-top: 4px solid #14b8a6; }")
        layout = QVBoxLayout(card)
        layout.setContentsMargins(18, 16, 18, 16)
        layout.setSpacing(14)

        h = QLabel("Simulador de Hipoteca Inteligente")
        h.setProperty("heading", True)
        self.sub_lbl = QLabel("Calcula la viabilidad usando tus ingresos medios reales de la vista seleccionada.")
        self.sub_lbl.setProperty("subheading", True)
        layout.addWidget(h)
        layout.addWidget(self.sub_lbl)

        # Inputs grid
        grid = QGridLayout()
        grid.setSpacing(12)

        self.spin_price = QDoubleSpinBox()
        self.spin_price.setRange(0, 10_000_000)
        self.spin_price.setDecimals(0)
        self.spin_price.setSingleStep(5000)
        self.spin_price.setValue(300000)
        self.spin_price.setSuffix(" €")

        self.spin_taxes = QDoubleSpinBox()
        self.spin_taxes.setRange(0, 30)
        self.spin_taxes.setDecimals(1)
        self.spin_taxes.setSingleStep(0.5)
        self.spin_taxes.setValue(10.0)
        self.spin_taxes.setSuffix(" %")

        self.spin_down = QDoubleSpinBox()
        self.spin_down.setRange(0, 10_000_000)
        self.spin_down.setDecimals(0)
        self.spin_down.setSingleStep(5000)
        self.spin_down.setValue(60000)
        self.spin_down.setSuffix(" €")

        self.lbl_down_title = QLabel("Entrada (20.0%)")
        self.lbl_down_title.setProperty("kpiLabel", True)

        self.spin_rate = QDoubleSpinBox()
        self.spin_rate.setRange(0, 20)
        self.spin_rate.setDecimals(2)
        self.spin_rate.setSingleStep(0.1)
        self.spin_rate.setValue(3.0)
        self.spin_rate.setSuffix(" %")

        self.spin_term = QSpinBox()
        self.spin_term.setRange(1, 50)
        self.spin_term.setValue(30)
        self.spin_term.setSuffix(" años")

        inputs = [
            (QLabel("Precio Vivienda"), self.spin_price, 0),
            (QLabel("Gastos e Impuestos"), self.spin_taxes, 1),
            (self.lbl_down_title, self.spin_down, 2),
            (QLabel("Tasa de Interés"), self.spin_rate, 3),
            (QLabel("Plazo"), self.spin_term, 4),
        ]
        for lbl, w, col in inputs:
            lbl.setProperty("kpiLabel", True)
            box = QVBoxLayout()
            box.addWidget(lbl)
            box.addWidget(w)
            grid.addLayout(box, 0, col)
            w.valueChanged.connect(self._recalculate)

        layout.addLayout(grid)

        # Result cards
        res_row = QHBoxLayout()
        res_row.setSpacing(14)

        # Card 1: Payment
        box1 = QFrame()
        box1.setProperty("subcard", True)
        l1 = QVBoxLayout(box1)
        l1.setContentsMargins(16, 16, 16, 16)
        t1 = QLabel("Cuota Mensual Estimada")
        t1.setAlignment(Qt.AlignmentFlag.AlignCenter)
        t1.setProperty("kpiLabel", True)
        self.lbl_payment = QLabel("0 € / mes")
        self.lbl_payment.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.lbl_payment.setStyleSheet("font-size: 26px; font-weight: 900; color: #0f172a; background: transparent;")
        self.lbl_principal = QLabel("Capital a financiar: 0 €")
        self.lbl_principal.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.lbl_principal.setProperty("subheading", True)
        self.lbl_total_cost = QLabel("Coste Total Vivienda: 0 € (con imp.)")
        self.lbl_total_cost.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.lbl_total_cost.setProperty("subheading", True)
        l1.addWidget(t1)
        l1.addWidget(self.lbl_payment)
        l1.addWidget(self.lbl_principal)
        l1.addWidget(self.lbl_total_cost)

        # Card 2: Effort Ratio
        box2 = QFrame()
        box2.setProperty("subcard", True)
        l2 = QVBoxLayout(box2)
        l2.setContentsMargins(16, 16, 16, 16)
        t2 = QLabel("Tasa de Esfuerzo Mensual")
        t2.setAlignment(Qt.AlignmentFlag.AlignCenter)
        t2.setProperty("kpiLabel", True)
        self.lbl_ratio = QLabel("-- %")
        self.lbl_ratio.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.lbl_ratio.setStyleSheet("font-size: 26px; font-weight: 900; color: #0f172a; background: transparent;")
        self.lbl_inc_ref = QLabel("De tus ingresos medios: -- €")
        self.lbl_inc_ref.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.lbl_inc_ref.setProperty("subheading", True)
        l2.addWidget(t2)
        l2.addWidget(self.lbl_ratio)
        l2.addWidget(self.lbl_inc_ref)

        # Card 3: Viability Diagnosis
        self.box_diag = QFrame()
        self.box_diag.setProperty("subcard", True)
        l3 = QVBoxLayout(self.box_diag)
        l3.setContentsMargins(16, 16, 16, 16)
        t3 = QLabel("Diagnóstico de Viabilidad")
        t3.setProperty("kpiLabel", True)
        self.lbl_diag = QLabel("Carga tus datos de ingresos para ver el diagnóstico.")
        self.lbl_diag.setWordWrap(True)
        self.lbl_savings_cmp = QLabel("")
        self.lbl_savings_cmp.setWordWrap(True)
        l3.addWidget(t3)
        l3.addWidget(self.lbl_diag)
        l3.addWidget(self.lbl_savings_cmp)

        res_row.addWidget(box1, 1)
        res_row.addWidget(box2, 1)
        res_row.addWidget(self.box_diag, 2)
        layout.addLayout(res_row)

        root.addWidget(card)
        root.addStretch()
        self._recalculate()

    def update_reference(self, view_mode: str, avg_income: float, avg_savings: float) -> None:
        self._view_label = view_mode
        self._avg_income = avg_income
        self._avg_savings = avg_savings
        self.sub_lbl.setText(
            f"Calcula la viabilidad usando tus ingresos medios reales de la vista seleccionada ({view_mode})."
        )
        self._recalculate()

    def _recalculate(self) -> None:
        res = calculate_mortgage(
            home_price=self.spin_price.value(),
            taxes_pct=self.spin_taxes.value(),
            down_payment=self.spin_down.value(),
            interest_rate_pct=self.spin_rate.value(),
            term_years=self.spin_term.value(),
            avg_income_ref=self._avg_income,
            avg_savings_ref=self._avg_savings,
        )

        self.lbl_down_title.setText(f"Entrada ({res.down_payment_pct:.1f}%)")
        self.lbl_payment.setText(f"{format_eur(res.monthly_payment)} / mes")
        self.lbl_principal.setText(f"Capital a financiar: {format_eur(res.principal)}")
        self.lbl_total_cost.setText(f"Coste Total Vivienda: {format_eur(res.total_cost)} (con imp.)")
        self.lbl_inc_ref.setText(f"De tus ingresos medios: {format_eur(res.avg_income_ref)}")

        if res.effort_ratio_pct is None:
            self.lbl_ratio.setText("-- %")
            self.box_diag.setStyleSheet("")
            self.lbl_diag.setText("Importa tus datos de ingresos para calcular la viabilidad bancaria.")
        else:
            self.lbl_ratio.setText(f"{res.effort_ratio_pct:.1f}%")
            if res.viability_level == "healthy":
                self.box_diag.setStyleSheet(
                    "QFrame[subcard='true'] { background: #ecfdf5; border: 1px solid #a7f3d0; border-radius: 10px; }"
                )
                self.lbl_diag.setText(
                    "Operación Saludable: La cuota está por debajo del 30% recomendado. Alta probabilidad de aprobación."
                )
            elif res.viability_level == "caution":
                self.box_diag.setStyleSheet(
                    "QFrame[subcard='true'] { background: #fefce8; border: 1px solid #fde047; border-radius: 10px; }"
                )
                self.lbl_diag.setText(
                    "Precaución: La cuota supera el 30%. Es viable, pero reducirá notablemente tu capacidad de inversión."
                )
            else:
                self.box_diag.setStyleSheet(
                    "QFrame[subcard='true'] { background: #fef2f2; border: 1px solid #fecaca; border-radius: 10px; }"
                )
                self.lbl_diag.setText(
                    "Riesgo Alto: La cuota supera el 40% de tus ingresos. Riesgo de rechazo bancario y estrés financiero."
                )

        if res.savings_diff is None:
            self.lbl_savings_cmp.setText("")
        elif res.savings_diff >= 0:
            self.lbl_savings_cmp.setText(
                f"Comparativa Ahorro: Tu cuota es inferior a tu ahorro mensual medio ({format_eur(res.avg_savings_ref)}). "
                f"Aún te sobrarán {format_eur(res.savings_diff)}/mes (más tu alquiler actual)."
            )
        else:
            self.lbl_savings_cmp.setText(
                f"Comparativa Ahorro: Tu cuota supera tu ahorro actual ({format_eur(res.avg_savings_ref)}). "
                f"Necesitarás destinar tu alquiler actual o ajustar gastos en {format_eur(abs(res.savings_diff))}/mes."
            )
