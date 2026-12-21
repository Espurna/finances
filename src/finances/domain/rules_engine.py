from __future__ import annotations

from dataclasses import dataclass, replace

from finances.domain.models import Adjustment, CategoryRule, Transaction

INE_AREAS = [
    ("vivienda", "Vivienda y sum.", 925.0),
    ("alimentacion", "Alimentación", 650.0),
    ("transporte", "Transporte", 300.0),
    ("ocio", "Ocio y cultura", 225.0),
    ("educacion", "Educación", 200.0),
    ("salud", "Salud y cuid.", 165.0),
    ("ropa", "Ropa y calz.", 125.0),
    ("comunicaciones", "Comunicaciones", 125.0),
]

FOCUS_AREAS = [
    ("compra", "Compra Semanal"),
    ("amazon", "Ocio & Amazon"),
    ("ropa", "Ropa & Calzado"),
    ("belleza", "Belleza & Estética"),
]


@dataclass(frozen=True)
class Classification:
    effective_category: str
    bucket_503020: str  # "need", "want", "saving", "ignore"
    focus_area: str | None
    ine_area: str | None


class RuleClassifier:
    """Fast memoized classifier over a fixed list of CategoryRules."""

    def __init__(self, rules: list[CategoryRule]) -> None:
        self._compiled: list[tuple[str, str, str, str | None, str | None, str | None]] = [
            (
                r.keyword.strip().upper(),
                r.match_field,
                r.bucket_503020,
                r.focus_area,
                r.ine_area,
                r.remap_category,
            )
            for r in rules
            if r.enabled and r.keyword.strip()
        ]
        self._cache: dict[tuple[str, str], Classification] = {}

    def classify(self, tx: Transaction) -> Classification:
        if tx.is_ignored:
            return Classification(tx.category, "ignore", None, None)

        cache_key = (tx.category, tx.concept)
        cached = self._cache.get(cache_key)
        if cached is not None:
            return cached

        effective_category = tx.category
        bucket: str | None = None
        focus_area: str | None = None
        ine_area: str | None = None

        cat_upper = effective_category.upper()
        concept_upper = tx.concept.upper()

        for kw, match_field, r_bucket, r_focus, r_ine, r_remap in self._compiled:
            if match_field == "concept":
                matched = kw in concept_upper
            elif match_field == "both":
                matched = kw in cat_upper or kw in concept_upper
            else:
                matched = kw in cat_upper

            if matched:
                if r_remap and effective_category == tx.category:
                    effective_category = r_remap
                    cat_upper = effective_category.upper()
                if bucket is None and r_bucket != "none":
                    bucket = r_bucket
                if focus_area is None and r_focus:
                    focus_area = r_focus
                if ine_area is None and r_ine:
                    ine_area = r_ine
                if bucket is not None and focus_area is not None and ine_area is not None:
                    break

        if bucket is None:
            bucket = "want"

        res = Classification(
            effective_category=effective_category,
            bucket_503020=bucket,
            focus_area=focus_area,
            ine_area=ine_area,
        )
        self._cache[cache_key] = res
        return res


def classify_transaction(tx: Transaction, rules: list[CategoryRule]) -> Classification:
    return RuleClassifier(rules).classify(tx)


def _advance_ym(start_ym: str, offset: int) -> tuple[int, int, str]:
    y_str, m_str = start_ym.split("-")
    total_m = int(y_str) * 12 + (int(m_str) - 1) + offset
    y = total_m // 12
    m = (total_m % 12) + 1
    return y, m, f"{y:04d}-{m:02d}"


def apply_adjustments(
    transactions: list[Transaction],
    adjustments: list[Adjustment],
) -> list[Transaction]:
    """Return effective transaction list after applying all enabled manual adjustments."""
    enabled_adjs = [a for a in adjustments if a.enabled]
    if not enabled_adjs:
        return [t for t in transactions if not t.is_ignored]

    loaded_accounts = {t.account for t in transactions if not t.is_ignored}
    result: list[Transaction] = []
    synthetic: list[Transaction] = []

    for tx in transactions:
        if tx.is_ignored:
            continue

        excluded = False
        current_tx = tx

        for adj in enabled_adjs:
            if adj.account != "ALL" and adj.account != current_tx.account:
                continue

            if adj.adj_type == "exclude_date_range":
                start_d = str(adj.params.get("start_date", ""))
                end_d = str(adj.params.get("end_date", ""))
                keywords = [str(k).upper() for k in adj.params.get("keywords", []) if str(k).strip()]
                if start_d <= current_tx.tx_date <= end_d:
                    cat_u = current_tx.category.upper()
                    con_u = current_tx.concept.upper()
                    if not keywords or any(kw in cat_u or kw in con_u for kw in keywords):
                        excluded = True
                        break

            elif adj.adj_type == "exclude_exact_amount":
                target_abs = float(adj.params.get("abs_amount", 0.0))
                if target_abs > 0 and abs(abs(current_tx.amount) - target_abs) < 0.01:
                    excluded = True
                    break

            elif adj.adj_type == "split_transaction":
                match_date = str(adj.params.get("tx_date", ""))
                target_abs = float(adj.params.get("abs_amount", 0.0))
                ratio = float(adj.params.get("ratio", 0.5))
                if (
                    current_tx.tx_date == match_date
                    and target_abs > 0
                    and abs(abs(current_tx.amount) - target_abs) < 0.01
                ):
                    split_amount = current_tx.amount * ratio
                    remaining_amount = current_tx.amount - split_amount
                    current_tx = replace(current_tx, amount=remaining_amount)

                    target_account = str(adj.params.get("target_account", "Pau"))
                    target_cat = str(adj.params.get("target_category", current_tx.category))
                    target_concept = str(adj.params.get("target_concept", current_tx.concept))
                    synthetic.append(
                        Transaction(
                            id=None,
                            account=target_account,
                            tx_date=current_tx.tx_date,
                            year_month=current_tx.year_month,
                            concept=target_concept,
                            raw_category=target_cat,
                            category=target_cat,
                            amount=split_amount,
                            import_hash=f"adj-split-{adj.id}-{current_tx.id}",
                            is_ignored=False,
                            source_file="adjustment",
                            is_synthetic=True,
                        )
                    )

        if not excluded:
            result.append(current_tx)

    # Apply amortized saving adjustments for accounts that have data loaded
    for adj in enabled_adjs:
        if adj.adj_type != "amortize_saving":
            continue
        if adj.account not in loaded_accounts:
            continue
        total_amount = float(adj.params.get("total_amount", 0.0))
        months = int(adj.params.get("months", 1))
        start_ym = str(adj.params.get("start_ym", "2023-01"))
        cat = str(adj.params.get("category", "Ahorro Extra"))
        concept = str(adj.params.get("concept", adj.name))
        if total_amount <= 0 or months <= 0 or "-" not in start_ym:
            continue
        monthly = total_amount / months
        for i in range(months):
            y, m, ym = _advance_ym(start_ym, i)
            synthetic.append(
                Transaction(
                    id=None,
                    account=adj.account,
                    tx_date=f"{y:04d}-{m:02d}-28",
                    year_month=ym,
                    concept=concept,
                    raw_category=cat,
                    category=cat,
                    amount=-monthly,
                    import_hash=f"adj-amort-{adj.id}-{ym}",
                    is_ignored=False,
                    source_file="adjustment",
                    is_synthetic=True,
                )
            )

    result.extend(synthetic)
    return result
