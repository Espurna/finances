from __future__ import annotations

import datetime as dt

from finances.db.database import Database
from finances.db.repository import FinanceRepository
from finances.domain.ai_export import build_ai_export_prompt
from finances.domain.analytics import (
    compute_dashboard_snapshot,
    compute_month_outliers,
    compute_user_kpis,
)
from finances.domain.csv_importer import parse_csv_text
from finances.domain.models import CategoryRule, FuturePlan
from finances.domain.mortgage import calculate_mortgage
from finances.domain.projections import run_net_worth_projection
from finances.domain.rules_engine import apply_adjustments, classify_transaction


SAMPLE_PAU_CSV = """Fecha,Concepto,Categoría,Importe
01/01/2025,Nómina Enero,Nomina,"3.000,00 €"
05/01/2025,Ahorro Indexa,Ahorro,"-800,00 €"
10/01/2025,Traspaso Común,Comuna,"-900,00 €"
15/01/2025,Amazon Pedido,Amazon,"-120,50 €"
01/02/2025,Nómina Febrero,Nomina,"3.000,00 €"
05/02/2025,Ahorro Indexa,Ahorro,"-800,00 €"
12/02/2025,Zara Ropa,Ropa,"-150,00 €"
"""

SAMPLE_ALBA_CSV = """Fecha,Concepto,Categoría,Importe
02/03/2023,Compra Coche,Transporte,"-20.000,00 €"
10/03/2023,Movimiento Especial,General,"-35.000,00 €"
01/01/2025,Nómina Enero,Nomina,"1.800,00 €"
05/01/2025,Ahorro Mediolanum,Mediolanum,"-400,00 €"
18/01/2025,Druni Cosmética,Belleza,"-60,00 €"
"""

SAMPLE_COMUN_CSV = """Fecha,Concepto,Categoría,Importe
08/01/2025,Mercadona Semanal,Compra,"-220,00 €"
12/01/2025,Hipoteca Piso,Vivienda,"-850,00 €"
25/03/2025,Recibo Financiera Carrefour,CarrefourPass,"-310,00 €"
08/02/2025,Mercadona Semanal,Compra,"-260,00 €"
"""


def test_csv_import_and_deduplication() -> None:
    db = Database(":memory:")
    repo = FinanceRepository(db)

    txs = parse_csv_text(SAMPLE_PAU_CSV, account="Pau", source_file="pau.csv")
    assert len(txs) == 7

    ins1, skp1 = repo.insert_transactions(txs)
    assert ins1 == 7 and skp1 == 0

    # Re-importing the exact same CSV should skip all 7 rows
    ins2, skp2 = repo.insert_transactions(txs)
    assert ins2 == 0 and skp2 == 7
    db.close()


def test_adjustments_and_analytics_pipeline() -> None:
    db = Database(":memory:")
    repo = FinanceRepository(db)

    repo.insert_transactions(parse_csv_text(SAMPLE_PAU_CSV, "Pau"))
    repo.insert_transactions(parse_csv_text(SAMPLE_ALBA_CSV, "Alba"))
    repo.insert_transactions(parse_csv_text(SAMPLE_COMUN_CSV, "Comun"))

    raw_txs = repo.get_transactions()
    rules = repo.get_category_rules(only_enabled=True)
    adjs = repo.get_adjustments(only_enabled=True)
    profiles = repo.get_profiles()

    eff_txs = apply_adjustments(raw_txs, adjs)

    # 1. Carrefour Pass in 2025-03-25 should be excluded by default adjustment
    assert not any("Carrefour" in t.concept for t in eff_txs)

    # 2. Alba 35.000€ should be excluded
    assert not any(abs(abs(t.amount) - 35000.0) < 0.01 for t in eff_txs)

    # 3. Alba 20.000€ on 2023-03-02 should be split 10k Alba + 10k Pau
    split_alba = [t for t in eff_txs if t.account == "Alba" and t.tx_date == "2023-03-02"]
    split_pau = [t for t in eff_txs if t.account == "Pau" and t.tx_date == "2023-03-02"]
    assert len(split_alba) == 1 and abs(split_alba[0].amount + 10000.0) < 0.01
    assert len(split_pau) == 1 and abs(split_pau[0].amount + 10000.0) < 0.01

    # 4. Alba historical saving amortization (38 synthetic transactions)
    amort = [t for t in eff_txs if t.account == "Alba" and t.category == "Ahorro Extra"]
    assert len(amort) == 38
    assert abs(sum(abs(t.amount) for t in amort) - 7017.09) < 0.05

    # 5. KPIs & Snapshot
    kpis = compute_user_kpis(eff_txs, profiles, rules)
    assert kpis["Pau"].avg_income > 0
    assert kpis["Pau"].hourly_wage > 0

    snap = compute_dashboard_snapshot(eff_txs, rules, view_mode="Ambos", start_ym="2025-01", end_ym="2025-02")
    assert snap.filtered_months == ["2025-01", "2025-02"]
    # Comuna transfer should not appear in categories when Comun is loaded
    assert "Comuna" not in snap.categories
    assert "Compra" in snap.categories
    assert snap.budget.compra == 240.0  # (220 + 260) / 2

    # 6. Outliers for 2025-01
    outliers = compute_month_outliers(eff_txs, rules, "Ambos", "2025-01")
    assert outliers.top_categories[0][0] == "Vivienda"
    assert outliers.top_transactions[0].concept == "Hipoteca Piso"

    # 7. AI Export
    prompt = build_ai_export_prompt(eff_txs, profiles, [], rules, selected_month="2025-01")
    assert "PERFIL: PAU" in prompt
    assert "CUENTA COMÚN" in prompt
    db.close()


def test_custom_rule_remap_and_priority() -> None:
    db = Database(":memory:")
    repo = FinanceRepository(db)

    repo.save_category_rule(
        CategoryRule(
            id=None,
            keyword="STARBUCKS",
            match_field="concept",
            bucket_503020="want",
            focus_area="amazon",
            ine_area="ocio",
            remap_category="Cafeterías",
            priority=5,
            enabled=True,
        )
    )
    rules = repo.get_category_rules(only_enabled=True)
    txs = parse_csv_text("Fecha,Concepto,Categoría,Importe\n05/01/2025,Starbucks Diagonal,Otros,-6,50 €\n", "Pau")
    cls = classify_transaction(txs[0], rules)
    assert cls.effective_category == "Cafeterías"
    assert cls.focus_area == "amazon"
    assert cls.ine_area == "ocio"
    db.close()


def test_projections_and_mortgage() -> None:
    db = Database(":memory:")
    repo = FinanceRepository(db)
    profiles = repo.get_profiles()
    repo.insert_transactions(parse_csv_text(SAMPLE_PAU_CSV, "Pau"))
    kpis = compute_user_kpis(repo.get_transactions(), profiles, repo.get_category_rules(only_enabled=True))

    plans = [
        FuturePlan(id=None, owner="Pau", plan_type="income", concept="Subida", monthly_amount=300.0, start_ym="2026-01"),
        FuturePlan(id=None, owner="Pau", plan_type="expense", concept="Coche", monthly_amount=250.0, start_ym="2026-01", end_ym="2028-12"),
    ]
    proj = run_net_worth_projection(profiles, kpis, plans, view_mode="Pau", start_date=dt.date(2026, 1, 1))
    assert proj.years_to_goal is not None
    assert proj.years_to_goal > 0
    assert len(proj.years_labels) == len(proj.contributed_series)

    mort = calculate_mortgage(
        home_price=300000,
        taxes_pct=10.0,
        down_payment=60000,
        interest_rate_pct=3.0,
        term_years=30,
        avg_income_ref=4500,
        avg_savings_ref=1500,
    )
    assert mort.total_cost == 330000
    assert mort.principal == 270000
    assert mort.viability_level == "healthy"
    assert mort.savings_diff is not None and mort.savings_diff > 0
    db.close()
