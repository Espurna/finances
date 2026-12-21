from __future__ import annotations

from collections import defaultdict

from finances.domain.models import CategoryRule, FuturePlan, Profile, Transaction
from finances.domain.rules_engine import classify_transaction


def format_eur(amount: float) -> str:
    sign = "-" if amount < 0 else ""
    val = abs(round(amount))
    s = f"{val:,}".replace(",", ".")
    return f"{sign}{s} €"


def build_ai_export_prompt(
    transactions: list[Transaction],
    profiles: dict[str, Profile],
    plans: list[FuturePlan],
    rules: list[CategoryRule],
    selected_month: str | None = None,
) -> str:
    is_global = not selected_month or selected_month in ("all", "none")
    period_text = (
        "Promedios Mensuales Reales (Histórico completo)"
        if is_global
        else f"Datos exactos del mes: {selected_month}"
    )

    lines = [
        "INSTRUCCIÓN PARA EL LLM:",
        "Actúa como mi asesor financiero personal experto. He extraído y calculado todos los datos de mis finanzas "
        "(ingresos, gastos, ahorros, categorías, planes futuros) usando mi aplicación financiera familiar. "
        "A continuación, te presento el resumen de mi situación financiera. Analiza estos datos a fondo y dame "
        "recomendaciones específicas, viables y estratégicas para:",
        "1. Reducir gastos en categorías donde veas ineficiencias.",
        "2. Aumentar nuestra capacidad de ahorro mensual e ingresos.",
        "3. Optimizar el camino para alcanzar nuestro objetivo de patrimonio (Meta).",
        "4. Darme tu opinión sobre si estamos cumpliendo una regla sana estilo 50/30/20 según nuestros números reales.",
        "",
        "--------------------------------------------------------",
        f"DATOS FINANCIEROS Y MÉTRICAS ({period_text})",
        "--------------------------------------------------------",
        "",
    ]

    for owner in ("Pau", "Alba"):
        owner_txs = [
            t for t in transactions
            if t.account == owner and (is_global or t.year_month == selected_month)
        ]
        if not owner_txs:
            continue

        profile = profiles.get(owner)
        months = {t.year_month for t in owner_txs}
        n_months = max(1, len(months))

        total_in = 0.0
        total_exp = 0.0
        total_sav = 0.0
        cat_totals: dict[str, float] = defaultdict(float)

        for t in owner_txs:
            cls = classify_transaction(t, rules)
            if cls.bucket_503020 == "ignore":
                continue
            if t.amount > 0:
                total_in += t.amount
            else:
                abs_a = abs(t.amount)
                if cls.bucket_503020 == "saving":
                    total_sav += abs_a
                else:
                    total_exp += abs_a
                    cat_totals[cls.effective_category] += abs_a

        div = n_months if is_global else 1
        in_val = total_in / div
        exp_val = total_exp / div
        sav_val = total_sav / div
        sav_rate = (sav_val / in_val * 100.0) if in_val > 0 else 0.0

        lines.append(f"### PERFIL: {owner.upper()} ###")
        if profile:
            lines.append(f"- Patrimonio Actual: {format_eur(profile.current_net_worth)}")
            lines.append(f"- Rentabilidad Esperada Inversión: {profile.expected_return_pct:.1f}%")
            lines.append(f"- Meta Patrimonial: {format_eur(profile.goal_amount)}")
            lines.append("")

        if is_global:
            lines.append(f"Métricas de Flujo Mensual (Media de {n_months} meses):")
        else:
            lines.append(f"Métricas de Flujo (Mes específico: {selected_month}):")
        lines.append(f"- Ingresos: {format_eur(in_val)}")
        lines.append(f"- Gastos: {format_eur(exp_val)}")
        lines.append(f"- Ahorro Real: {format_eur(sav_val)} (Tasa Ahorro: {sav_rate:.1f}%)")
        lines.append("")
        lines.append("Desglose de Gastos por Categoría:")
        for cat, val in sorted(cat_totals.items(), key=lambda x: -x[1]):
            if val > 0:
                lines.append(f"  * {cat}: {format_eur(val / div)}")

        owner_plans = [p for p in plans if p.owner == owner]
        if owner_plans:
            lines.append("")
            lines.append("Planes y Cambios Programados a Futuro:")
            for p in owner_plans:
                sign = "+" if p.plan_type == "income" else "-"
                label = "INGRESO FUTURO" if p.plan_type == "income" else "GASTO FUTURO"
                end_str = f" al {p.end_ym}" if p.end_ym else ""
                lines.append(
                    f"  * {label}: {p.concept} ({sign}{format_eur(p.monthly_amount)}/mes) [Desde: {p.start_ym}{end_str}]"
                )
        lines.append("")
        lines.append("--------------------------------------------------------")
        lines.append("")

    comun_txs = [
        t for t in transactions
        if t.account == "Comun" and (is_global or t.year_month == selected_month)
    ]
    if comun_txs:
        months = {t.year_month for t in comun_txs}
        div = max(1, len(months)) if is_global else 1
        cat_totals = defaultdict(float)
        for t in comun_txs:
            if t.amount >= 0:
                continue
            cls = classify_transaction(t, rules)
            if cls.bucket_503020 in ("ignore", "saving"):
                continue
            cat_totals[cls.effective_category] += abs(t.amount)

        lines.append("### CUENTA COMÚN (Gastos Familiares Compartidos) ###")
        if is_global:
            lines.append(f"Desglose de Gastos por Categoría (Media de {len(months)} meses):")
        else:
            lines.append(f"Desglose de Gastos por Categoría (Mes específico: {selected_month}):")
        for cat, val in sorted(cat_totals.items(), key=lambda x: -x[1]):
            if val > 0:
                lines.append(f"  * {cat}: {format_eur(val / div)}")

    return "\n".join(lines)
