from __future__ import annotations

import datetime as dt

from finances.domain.models import FuturePlan, Profile, ProjectionResult, UserKPI


def _plan_applies(plan: FuturePlan, year: int, month: int) -> bool:
    sy, sm = (int(x) for x in plan.start_ym.split("-"))
    if (year, month) < (sy, sm):
        return False
    if plan.end_ym:
        ey, em = (int(x) for x in plan.end_ym.split("-"))
        if (year, month) > (ey, em):
            return False
    return True


def run_net_worth_projection(
    profiles: dict[str, Profile],
    kpis: dict[str, UserKPI],
    plans: list[FuturePlan],
    view_mode: str = "Ambos",
    start_date: dt.date | None = None,
    max_months: int = 600,
) -> ProjectionResult:
    is_pau = view_mode in ("Ambos", "Pau")
    is_alba = view_mode in ("Ambos", "Alba")

    p_pau = profiles.get("Pau") or Profile("Pau", 39.0, 22142.0, 7.0, 500000.0)
    p_alba = profiles.get("Alba") or Profile("Alba", 25.0, 15000.0, 7.0, 500000.0)

    cap_pau = p_pau.current_net_worth if is_pau else 0.0
    cap_alba = p_alba.current_net_worth if is_alba else 0.0
    goal_total = (p_pau.goal_amount if is_pau else 0.0) + (p_alba.goal_amount if is_alba else 0.0)
    if goal_total <= 0:
        goal_total = 500000.0

    r_pau = p_pau.expected_return_pct / 100.0 / 12.0
    r_alba = p_alba.expected_return_pct / 100.0 / 12.0

    base_sav_pau = kpis["Pau"].avg_savings if "Pau" in kpis else 0.0
    base_sav_alba = kpis["Alba"].avg_savings if "Alba" in kpis else 0.0

    plans_pau = [p for p in plans if p.owner == "Pau"]
    plans_alba = [p for p in plans if p.owner == "Alba"]

    total_capital = cap_pau + cap_alba
    if total_capital <= 0 and (
        (not is_pau or base_sav_pau <= 0) and (not is_alba or base_sav_alba <= 0)
    ):
        return ProjectionResult([], [], [], goal_total, None, False)

    total_contributed = total_capital
    total_returns = 0.0
    contributed_series = [total_contributed]
    returns_series = [total_returns]

    now = start_date or dt.date.today()
    cur_y, cur_m = now.year, now.month
    months = 0

    def net_plan_delta(owner_plans: list[FuturePlan], y: int, m: int) -> float:
        delta = 0.0
        for p in owner_plans:
            if _plan_applies(p, y, m):
                delta += p.monthly_amount if p.plan_type == "income" else -p.monthly_amount
        return delta

    while total_capital < goal_total and months < max_months:
        cur_m += 1
        if cur_m > 12:
            cur_m = 1
            cur_y += 1

        sav_p, ret_p = 0.0, 0.0
        if is_pau:
            sav_p = base_sav_pau + net_plan_delta(plans_pau, cur_y, cur_m)
            ret_p = cap_pau * r_pau
            cap_pau = max(0.0, cap_pau + sav_p + ret_p)

        sav_a, ret_a = 0.0, 0.0
        if is_alba:
            sav_a = base_sav_alba + net_plan_delta(plans_alba, cur_y, cur_m)
            ret_a = cap_alba * r_alba
            cap_alba = max(0.0, cap_alba + sav_a + ret_a)

        total_contributed += sav_p + sav_a
        total_returns += ret_p + ret_a
        total_capital = cap_pau + cap_alba
        months += 1

        if months % 12 == 0:
            contributed_series.append(total_contributed)
            returns_series.append(total_returns)

    if months % 12 != 0:
        contributed_series.append(total_contributed)
        returns_series.append(total_returns)

    labels = [f"Año {i}" for i in range(len(contributed_series))]
    reached = total_capital >= goal_total
    years_to_goal = round(months / 12.0, 1)

    return ProjectionResult(
        years_labels=labels,
        contributed_series=contributed_series,
        returns_series=returns_series,
        goal_amount=goal_total,
        years_to_goal=years_to_goal,
        reached_goal=reached,
    )
