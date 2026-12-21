from __future__ import annotations

from collections import defaultdict
from dataclasses import dataclass, field

from finances.domain.models import (
    BudgetBreakdown,
    CategoryRule,
    FocusHistoryPoint,
    FocusMetric,
    Profile,
    Transaction,
    UserKPI,
)
from finances.domain.rules_engine import FOCUS_AREAS, INE_AREAS, RuleClassifier


@dataclass
class DashboardSnapshot:
    view_mode: str
    all_months: list[str]
    filtered_months: list[str]
    # Global series (independent of date range filter)
    evolution_income: list[float]
    evolution_expenses: list[float]
    evolution_savings: list[float]
    annual_years: list[str]
    annual_income: list[float]
    annual_expenses: list[float]
    annual_savings: list[float]
    # Date-filtered series
    categories: list[str]
    category_monthly_series: dict[str, list[float]]
    category_averages: dict[str, float]
    budget: BudgetBreakdown
    ine_labels: list[str]
    ine_user_values: list[float]
    ine_family_values: list[float]
    # Focus areas (always last available month vs up to 4 prior months)
    focus_current_month: str | None
    focus_metrics: list[FocusMetric]
    # Reference averages for mortgage simulator
    avg_view_income: float
    avg_view_savings: float


@dataclass
class MonthOutliers:
    year_month: str
    top_categories: list[tuple[str, float]] = field(default_factory=list)
    top_transactions: list[Transaction] = field(default_factory=list)


def compute_user_kpis(
    transactions: list[Transaction],
    profiles: dict[str, Profile],
    rules: list[CategoryRule],
    classifier: RuleClassifier | None = None,
) -> dict[str, UserKPI]:
    clf = classifier or RuleClassifier(rules)
    months_by_owner: dict[str, set[str]] = {"Pau": set(), "Alba": set()}
    totals: dict[str, list[float]] = {"Pau": [0.0, 0.0, 0.0], "Alba": [0.0, 0.0, 0.0]}

    for tx in transactions:
        owner = tx.account
        if owner not in totals:
            continue
        cls = clf.classify(tx)
        if cls.bucket_503020 == "ignore":
            continue
        months_by_owner[owner].add(tx.year_month)
        if tx.amount > 0:
            totals[owner][0] += tx.amount
        else:
            abs_amt = abs(tx.amount)
            if cls.bucket_503020 == "saving":
                totals[owner][1] += abs_amt
            else:
                totals[owner][2] += abs_amt

    kpis: dict[str, UserKPI] = {}
    for owner in ("Pau", "Alba"):
        profile = profiles.get(owner)
        weekly_hours = profile.weekly_hours if profile else (39.0 if owner == "Pau" else 25.0)
        total_income, total_savings, total_expenses = totals[owner]
        n = len(months_by_owner[owner])
        avg_in = total_income / n if n > 0 else 0.0
        avg_exp = total_expenses / n if n > 0 else 0.0
        avg_sav = total_savings / n if n > 0 else 0.0
        sav_rate = (total_savings / total_income * 100.0) if total_income > 0 else 0.0
        burn_rate = (total_expenses / total_income * 100.0) if total_income > 0 else 0.0
        hours_per_month = (weekly_hours * 52.0) / 12.0
        hourly_wage = (avg_in / hours_per_month) if hours_per_month > 0 else 0.0

        kpis[owner] = UserKPI(
            owner=owner,
            weekly_hours=weekly_hours,
            num_months=n,
            avg_income=avg_in,
            avg_expenses=avg_exp,
            avg_savings=avg_sav,
            savings_rate_pct=sav_rate,
            burn_rate_pct=burn_rate,
            hourly_wage=hourly_wage,
            emergency_fund_8m=avg_exp * 8.0,
        )
    return kpis


def _has_comun_data(transactions: list[Transaction]) -> bool:
    return any(tx.account == "Comun" for tx in transactions)


def compute_dashboard_snapshot(
    transactions: list[Transaction],
    rules: list[CategoryRule],
    view_mode: str = "Ambos",
    start_ym: str | None = None,
    end_ym: str | None = None,
    classifier: RuleClassifier | None = None,
) -> DashboardSnapshot:
    clf = classifier or RuleClassifier(rules)
    is_pau = view_mode in ("Ambos", "Pau")
    is_alba = view_mode in ("Ambos", "Alba")
    show_comun = view_mode == "Ambos" and _has_comun_data(transactions)

    monthly_income: dict[str, float] = defaultdict(float)
    monthly_expenses: dict[str, float] = defaultdict(float)
    monthly_savings: dict[str, float] = defaultdict(float)
    # Track per-month, per-category expenses & rule classifications
    monthly_cat_totals: dict[str, dict[str, float]] = defaultdict(lambda: defaultdict(float))
    monthly_focus_totals: dict[str, dict[str, float]] = defaultdict(lambda: defaultdict(float))
    monthly_ine_totals: dict[str, dict[str, float]] = defaultdict(lambda: defaultdict(float))
    monthly_bucket_totals: dict[str, dict[str, float]] = defaultdict(lambda: defaultdict(float))

    all_months_set: set[str] = set()
    all_categories_set: set[str] = set()

    for tx in transactions:
        acc = tx.account
        if acc == "Pau" and not is_pau:
            continue
        if acc == "Alba" and not is_alba:
            continue
        if acc == "Comun" and not show_comun:
            continue
        if acc not in ("Pau", "Alba", "Comun"):
            continue

        cls = clf.classify(tx)
        if cls.bucket_503020 == "ignore":
            continue

        ym = tx.year_month
        all_months_set.add(ym)

        if acc in ("Pau", "Alba"):
            if tx.amount > 0:
                monthly_income[ym] += tx.amount
            else:
                abs_amt = abs(tx.amount)
                if cls.bucket_503020 == "saving":
                    monthly_savings[ym] += abs_amt
                else:
                    monthly_expenses[ym] += abs_amt
                    # Avoid double-counting COMUNA transfers in category breakdown when Comun is active
                    if show_comun and "COMUNA" in cls.effective_category.upper():
                        continue
                    monthly_cat_totals[ym][cls.effective_category] += abs_amt
                    all_categories_set.add(cls.effective_category)
                    if cls.focus_area:
                        monthly_focus_totals[ym][cls.focus_area] += abs_amt
                    else:
                        monthly_bucket_totals[ym][cls.bucket_503020] += abs_amt
                    if cls.ine_area:
                        monthly_ine_totals[ym][cls.ine_area] += abs_amt
        elif acc == "Comun":
            if tx.amount < 0 and cls.bucket_503020 != "saving":
                abs_amt = abs(tx.amount)
                monthly_cat_totals[ym][cls.effective_category] += abs_amt
                all_categories_set.add(cls.effective_category)
                if cls.focus_area:
                    monthly_focus_totals[ym][cls.focus_area] += abs_amt
                else:
                    monthly_bucket_totals[ym][cls.bucket_503020] += abs_amt
                if cls.ine_area:
                    monthly_ine_totals[ym][cls.ine_area] += abs_amt

    all_months = sorted(all_months_set)
    eff_start = start_ym or (all_months[0] if all_months else "1900-01")
    eff_end = end_ym or (all_months[-1] if all_months else "2999-12")
    filtered_months = [m for m in all_months if eff_start <= m <= eff_end]

    # Global evolution & annual
    evo_in = [monthly_income[m] for m in all_months]
    evo_exp = [monthly_expenses[m] for m in all_months]
    evo_sav = [monthly_savings[m] for m in all_months]

    annual_map: dict[str, list[float]] = defaultdict(lambda: [0.0, 0.0, 0.0])
    for m in all_months:
        y = m.split("-")[0]
        annual_map[y][0] += monthly_income[m]
        annual_map[y][1] += monthly_expenses[m]
        annual_map[y][2] += monthly_savings[m]
    annual_years = sorted(annual_map.keys())

    # Filtered category series & averages
    n_filtered = len(filtered_months)
    cat_series: dict[str, list[float]] = {}
    cat_averages: dict[str, float] = {}
    for cat in sorted(all_categories_set):
        series = [monthly_cat_totals[m].get(cat, 0.0) for m in filtered_months]
        cat_series[cat] = series
        cat_averages[cat] = (sum(series) / n_filtered) if n_filtered > 0 else 0.0

    # Sort categories by descending average spend for cleaner UI display
    categories = sorted(all_categories_set, key=lambda c: (-cat_averages[c], c))

    # Filtered budget breakdown & 50/30/20
    f_income = sum(monthly_income[m] for m in filtered_months)
    f_savings = sum(monthly_savings[m] for m in filtered_months)
    f_compra = sum(monthly_focus_totals[m].get("compra", 0.0) for m in filtered_months)
    f_amazon = sum(monthly_focus_totals[m].get("amazon", 0.0) for m in filtered_months)
    f_ropa = sum(monthly_focus_totals[m].get("ropa", 0.0) for m in filtered_months)
    f_belleza = sum(monthly_focus_totals[m].get("belleza", 0.0) for m in filtered_months)
    f_nec_resto = sum(monthly_bucket_totals[m].get("need", 0.0) for m in filtered_months)
    f_des_resto = sum(monthly_bucket_totals[m].get("want", 0.0) for m in filtered_months)

    total_needs = f_nec_resto + f_compra
    total_wants = f_des_resto + f_amazon + f_ropa + f_belleza

    avg_in = (f_income / n_filtered) if n_filtered > 0 else 0.0
    avg_ah = (f_savings / n_filtered) if n_filtered > 0 else 0.0
    avg_compra = (f_compra / n_filtered) if n_filtered > 0 else 0.0
    avg_nec_resto = (f_nec_resto / n_filtered) if n_filtered > 0 else 0.0
    avg_amazon = (f_amazon / n_filtered) if n_filtered > 0 else 0.0
    avg_ropa = (f_ropa / n_filtered) if n_filtered > 0 else 0.0
    avg_belleza = (f_belleza / n_filtered) if n_filtered > 0 else 0.0
    avg_des_resto = (f_des_resto / n_filtered) if n_filtered > 0 else 0.0
    avg_rem = max(
        0.0,
        avg_in - avg_ah - avg_compra - avg_nec_resto - avg_amazon - avg_ropa - avg_belleza - avg_des_resto,
    )

    budget = BudgetBreakdown(
        avg_income=avg_in,
        ahorro=avg_ah,
        compra=avg_compra,
        nec_resto=avg_nec_resto,
        amazon=avg_amazon,
        ropa=avg_ropa,
        belleza=avg_belleza,
        des_resto=avg_des_resto,
        remanente=avg_rem,
        pct_needs=(total_needs / f_income * 100.0) if f_income > 0 else 0.0,
        pct_wants=(total_wants / f_income * 100.0) if f_income > 0 else 0.0,
        pct_savings=(f_savings / f_income * 100.0) if f_income > 0 else 0.0,
    )

    # Filtered INE comparison
    ine_labels = [label for _, label, _ in INE_AREAS]
    ine_family_values = [fam_val for _, _, fam_val in INE_AREAS]
    ine_user_values = [
        (sum(monthly_ine_totals[m].get(key, 0.0) for m in filtered_months) / n_filtered)
        if n_filtered > 0
        else 0.0
        for key, _, _ in INE_AREAS
    ]

    # Focus metrics (always last available month vs up to 4 prior months)
    focus_current_month = all_months[-1] if all_months else None
    focus_window = all_months[-5:] if all_months else []
    focus_metrics: list[FocusMetric] = []
    for key, label in FOCUS_AREAS:
        history = [
            FocusHistoryPoint(
                year_month=m,
                month_short=m.split("-")[1],
                value=monthly_focus_totals[m].get(key, 0.0),
            )
            for m in focus_window
        ]
        curr_val = history[-1].value if history else 0.0
        prev_points = history[:-1]
        prev_count = len(prev_points)
        prev_avg = (sum(p.value for p in prev_points) / prev_count) if prev_count > 0 else 0.0
        pct_change = ((curr_val - prev_avg) / prev_avg * 100.0) if prev_avg > 0 else None
        focus_metrics.append(
            FocusMetric(
                key=key,
                label=label,
                current_value=curr_val,
                prev_avg=prev_avg,
                pct_change=pct_change,
                prev_months_count=prev_count,
                history=history,
            )
        )

    avg_view_income = (sum(evo_in) / len(all_months)) if all_months else 0.0
    avg_view_savings = (sum(evo_sav) / len(all_months)) if all_months else 0.0

    return DashboardSnapshot(
        view_mode=view_mode,
        all_months=all_months,
        filtered_months=filtered_months,
        evolution_income=evo_in,
        evolution_expenses=evo_exp,
        evolution_savings=evo_sav,
        annual_years=annual_years,
        annual_income=[annual_map[y][0] for y in annual_years],
        annual_expenses=[annual_map[y][1] for y in annual_years],
        annual_savings=[annual_map[y][2] for y in annual_years],
        categories=categories,
        category_monthly_series=cat_series,
        category_averages=cat_averages,
        budget=budget,
        ine_labels=ine_labels,
        ine_user_values=ine_user_values,
        ine_family_values=ine_family_values,
        focus_current_month=focus_current_month,
        focus_metrics=focus_metrics,
        avg_view_income=avg_view_income,
        avg_view_savings=avg_view_savings,
    )


def compute_month_outliers(
    transactions: list[Transaction],
    rules: list[CategoryRule],
    view_mode: str,
    year_month: str,
    classifier: RuleClassifier | None = None,
) -> MonthOutliers:
    clf = classifier or RuleClassifier(rules)
    is_pau = view_mode in ("Ambos", "Pau")
    is_alba = view_mode in ("Ambos", "Alba")
    show_comun = view_mode == "Ambos" and _has_comun_data(transactions)

    cat_totals: dict[str, float] = defaultdict(float)
    expenses: list[Transaction] = []

    for tx in transactions:
        if tx.year_month != year_month:
            continue
        if tx.account == "Pau" and not is_pau:
            continue
        if tx.account == "Alba" and not is_alba:
            continue
        if tx.account == "Comun" and not show_comun:
            continue
        if tx.amount >= 0:
            continue

        cls = clf.classify(tx)
        if cls.bucket_503020 in ("ignore", "saving"):
            continue
        if "COMUNA" in cls.effective_category.upper():
            continue

        abs_amt = abs(tx.amount)
        cat_totals[cls.effective_category] += abs_amt
        expenses.append(tx)

    top_cats = sorted(cat_totals.items(), key=lambda x: -x[1])[:5]
    top_txs = sorted(expenses, key=lambda t: -abs(t.amount))[:5]
    return MonthOutliers(year_month=year_month, top_categories=top_cats, top_transactions=top_txs)
