from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any


@dataclass
class Profile:
    name: str
    weekly_hours: float
    current_net_worth: float
    expected_return_pct: float
    goal_amount: float


@dataclass
class Transaction:
    id: int | None
    account: str  # "Pau", "Alba", "Comun"
    tx_date: str  # "YYYY-MM-DD"
    year_month: str  # "YYYY-MM"
    concept: str
    raw_category: str
    category: str
    amount: float
    import_hash: str
    is_ignored: bool = False
    source_file: str = ""
    is_synthetic: bool = False


@dataclass
class FuturePlan:
    id: int | None
    owner: str  # "Pau", "Alba"
    plan_type: str  # "expense", "income"
    concept: str
    monthly_amount: float
    start_ym: str  # "YYYY-MM"
    end_ym: str | None = None


@dataclass
class CategoryRule:
    id: int | None
    keyword: str
    match_field: str = "category"  # "category", "concept", "both"
    bucket_503020: str = "none"  # "need", "want", "saving", "ignore", "none"
    focus_area: str | None = None  # "compra", "amazon", "ropa", "belleza"
    ine_area: str | None = None  # "vivienda", "alimentacion", "transporte", "ocio", "educacion", "salud", "ropa", "comunicaciones"
    remap_category: str | None = None
    priority: int = 100
    enabled: bool = True


@dataclass
class Adjustment:
    id: int | None
    name: str
    adj_type: str  # "exclude_date_range", "exclude_exact_amount", "split_transaction", "amortize_saving"
    account: str  # "ALL", "Pau", "Alba", "Comun"
    params: dict[str, Any] = field(default_factory=dict)
    enabled: bool = True
    notes: str = ""


@dataclass
class UserKPI:
    owner: str
    weekly_hours: float
    num_months: int
    avg_income: float
    avg_expenses: float
    avg_savings: float
    savings_rate_pct: float
    burn_rate_pct: float
    hourly_wage: float
    emergency_fund_8m: float


@dataclass
class BudgetBreakdown:
    avg_income: float
    ahorro: float
    compra: float
    nec_resto: float
    amazon: float
    ropa: float
    belleza: float
    des_resto: float
    remanente: float
    pct_needs: float
    pct_wants: float
    pct_savings: float


@dataclass
class FocusHistoryPoint:
    year_month: str
    month_short: str
    value: float


@dataclass
class FocusMetric:
    key: str
    label: str
    current_value: float
    prev_avg: float
    pct_change: float | None
    prev_months_count: int
    history: list[FocusHistoryPoint] = field(default_factory=list)


@dataclass
class ProjectionResult:
    years_labels: list[str]
    contributed_series: list[float]
    returns_series: list[float]
    goal_amount: float
    years_to_goal: float | None
    reached_goal: bool


@dataclass
class MortgageResult:
    total_cost: float
    principal: float
    down_payment_pct: float
    monthly_payment: float
    effort_ratio_pct: float | None
    viability_level: str  # "healthy", "caution", "high_risk", "no_data"
    avg_income_ref: float
    avg_savings_ref: float
    savings_diff: float | None
