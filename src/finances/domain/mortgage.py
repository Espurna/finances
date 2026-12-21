from __future__ import annotations

from finances.domain.models import MortgageResult


def calculate_mortgage(
    home_price: float,
    taxes_pct: float,
    down_payment: float,
    interest_rate_pct: float,
    term_years: int,
    avg_income_ref: float,
    avg_savings_ref: float,
) -> MortgageResult:
    taxes_eur = home_price * (taxes_pct / 100.0)
    total_cost = home_price + taxes_eur
    down_payment_pct = (down_payment / home_price * 100.0) if home_price > 0 else 0.0
    principal = max(0.0, total_cost - down_payment)

    monthly_payment = 0.0
    if principal > 0 and term_years > 0:
        n = term_years * 12
        if interest_rate_pct > 0:
            r = (interest_rate_pct / 100.0) / 12.0
            monthly_payment = principal * (r * (1 + r) ** n) / (((1 + r) ** n) - 1)
        else:
            monthly_payment = principal / n

    effort_ratio_pct: float | None = None
    viability = "no_data"
    if avg_income_ref > 0 and monthly_payment > 0:
        effort_ratio_pct = (monthly_payment / avg_income_ref) * 100.0
        if effort_ratio_pct <= 30.0:
            viability = "healthy"
        elif effort_ratio_pct <= 40.0:
            viability = "caution"
        else:
            viability = "high_risk"

    savings_diff = (avg_savings_ref - monthly_payment) if (avg_savings_ref > 0 and monthly_payment > 0) else None

    return MortgageResult(
        total_cost=total_cost,
        principal=principal,
        down_payment_pct=down_payment_pct,
        monthly_payment=monthly_payment,
        effort_ratio_pct=effort_ratio_pct,
        viability_level=viability,
        avg_income_ref=avg_income_ref,
        avg_savings_ref=avg_savings_ref,
        savings_diff=savings_diff,
    )
