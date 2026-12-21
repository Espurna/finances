from __future__ import annotations

import json
import sqlite3
from typing import Iterable

from finances.db.database import Database
from finances.domain.models import Adjustment, CategoryRule, FuturePlan, Profile, Transaction


class FinanceRepository:
    def __init__(self, db: Database) -> None:
        self.db = db

    @property
    def conn(self) -> sqlite3.Connection:
        return self.db.conn

    # --- Profiles ---
    def get_profiles(self) -> dict[str, Profile]:
        rows = self.conn.execute("SELECT * FROM profiles ORDER BY name").fetchall()
        return {
            r["name"]: Profile(
                name=r["name"],
                weekly_hours=r["weekly_hours"],
                current_net_worth=r["current_net_worth"],
                expected_return_pct=r["expected_return_pct"],
                goal_amount=r["goal_amount"],
            )
            for r in rows
        }

    def save_profile(self, profile: Profile) -> None:
        with self.conn:
            self.conn.execute(
                """
                INSERT INTO profiles (name, weekly_hours, current_net_worth, expected_return_pct, goal_amount)
                VALUES (?, ?, ?, ?, ?)
                ON CONFLICT(name) DO UPDATE SET
                    weekly_hours = excluded.weekly_hours,
                    current_net_worth = excluded.current_net_worth,
                    expected_return_pct = excluded.expected_return_pct,
                    goal_amount = excluded.goal_amount
                """,
                (
                    profile.name,
                    profile.weekly_hours,
                    profile.current_net_worth,
                    profile.expected_return_pct,
                    profile.goal_amount,
                ),
            )

    # --- Transactions ---
    def insert_transactions(self, transactions: Iterable[Transaction]) -> tuple[int, int]:
        inserted = 0
        skipped = 0
        with self.conn:
            for tx in transactions:
                cur = self.conn.execute(
                    """
                    INSERT OR IGNORE INTO transactions
                    (account, tx_date, year_month, concept, raw_category, category, amount, import_hash, is_ignored, source_file)
                    VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                    """,
                    (
                        tx.account,
                        tx.tx_date,
                        tx.year_month,
                        tx.concept,
                        tx.raw_category,
                        tx.category,
                        tx.amount,
                        tx.import_hash,
                        1 if tx.is_ignored else 0,
                        tx.source_file,
                    ),
                )
                if cur.rowcount == 1:
                    inserted += 1
                else:
                    skipped += 1
        return inserted, skipped

    def get_transactions(self, account: str | None = None) -> list[Transaction]:
        if account:
            rows = self.conn.execute(
                "SELECT * FROM transactions WHERE account = ? ORDER BY tx_date DESC, id DESC",
                (account,),
            ).fetchall()
        else:
            rows = self.conn.execute(
                "SELECT * FROM transactions ORDER BY tx_date DESC, id DESC"
            ).fetchall()
        return [
            Transaction(
                id=r["id"],
                account=r["account"],
                tx_date=r["tx_date"],
                year_month=r["year_month"],
                concept=r["concept"],
                raw_category=r["raw_category"],
                category=r["category"],
                amount=r["amount"],
                import_hash=r["import_hash"],
                is_ignored=bool(r["is_ignored"]),
                source_file=r["source_file"],
            )
            for r in rows
        ]

    def get_account_counts(self) -> dict[str, int]:
        rows = self.conn.execute(
            "SELECT account, COUNT(*) as cnt FROM transactions GROUP BY account"
        ).fetchall()
        return {r["account"]: r["cnt"] for r in rows}

    def update_transaction(self, tx_id: int, *, category: str, is_ignored: bool) -> None:
        with self.conn:
            self.conn.execute(
                "UPDATE transactions SET category = ?, is_ignored = ? WHERE id = ?",
                (category, 1 if is_ignored else 0, tx_id),
            )

    def delete_account_transactions(self, account: str) -> int:
        with self.conn:
            cur = self.conn.execute("DELETE FROM transactions WHERE account = ?", (account,))
            return cur.rowcount

    # --- Future Plans ---
    def get_future_plans(self, owner: str | None = None) -> list[FuturePlan]:
        if owner:
            rows = self.conn.execute(
                "SELECT * FROM future_plans WHERE owner = ? ORDER BY start_ym, id",
                (owner,),
            ).fetchall()
        else:
            rows = self.conn.execute(
                "SELECT * FROM future_plans ORDER BY owner, start_ym, id"
            ).fetchall()
        return [
            FuturePlan(
                id=r["id"],
                owner=r["owner"],
                plan_type=r["plan_type"],
                concept=r["concept"],
                monthly_amount=r["monthly_amount"],
                start_ym=r["start_ym"],
                end_ym=r["end_ym"],
            )
            for r in rows
        ]

    def add_future_plan(self, plan: FuturePlan) -> int:
        with self.conn:
            cur = self.conn.execute(
                """
                INSERT INTO future_plans (owner, plan_type, concept, monthly_amount, start_ym, end_ym)
                VALUES (?, ?, ?, ?, ?, ?)
                """,
                (
                    plan.owner,
                    plan.plan_type,
                    plan.concept,
                    plan.monthly_amount,
                    plan.start_ym,
                    plan.end_ym,
                ),
            )
            return int(cur.lastrowid)

    def delete_future_plan(self, plan_id: int) -> None:
        with self.conn:
            self.conn.execute("DELETE FROM future_plans WHERE id = ?", (plan_id,))

    # --- Category Rules ---
    def get_category_rules(self, only_enabled: bool = False) -> list[CategoryRule]:
        sql = "SELECT * FROM category_rules"
        if only_enabled:
            sql += " WHERE enabled = 1"
        sql += " ORDER BY priority ASC, id ASC"
        rows = self.conn.execute(sql).fetchall()
        return [
            CategoryRule(
                id=r["id"],
                keyword=r["keyword"],
                match_field=r["match_field"],
                bucket_503020=r["bucket_503020"],
                focus_area=r["focus_area"],
                ine_area=r["ine_area"],
                remap_category=r["remap_category"],
                priority=r["priority"],
                enabled=bool(r["enabled"]),
            )
            for r in rows
        ]

    def save_category_rule(self, rule: CategoryRule) -> int:
        with self.conn:
            if rule.id is None:
                cur = self.conn.execute(
                    """
                    INSERT INTO category_rules
                    (keyword, match_field, bucket_503020, focus_area, ine_area, remap_category, priority, enabled)
                    VALUES (?, ?, ?, ?, ?, ?, ?, ?)
                    """,
                    (
                        rule.keyword.strip(),
                        rule.match_field,
                        rule.bucket_503020,
                        rule.focus_area or None,
                        rule.ine_area or None,
                        (rule.remap_category or "").strip() or None,
                        rule.priority,
                        1 if rule.enabled else 0,
                    ),
                )
                return int(cur.lastrowid)
            else:
                self.conn.execute(
                    """
                    UPDATE category_rules
                    SET keyword = ?, match_field = ?, bucket_503020 = ?, focus_area = ?,
                        ine_area = ?, remap_category = ?, priority = ?, enabled = ?
                    WHERE id = ?
                    """,
                    (
                        rule.keyword.strip(),
                        rule.match_field,
                        rule.bucket_503020,
                        rule.focus_area or None,
                        rule.ine_area or None,
                        (rule.remap_category or "").strip() or None,
                        rule.priority,
                        1 if rule.enabled else 0,
                        rule.id,
                    ),
                )
                return rule.id

    def delete_category_rule(self, rule_id: int) -> None:
        with self.conn:
            self.conn.execute("DELETE FROM category_rules WHERE id = ?", (rule_id,))

    # --- Adjustments ---
    def get_adjustments(self, only_enabled: bool = False) -> list[Adjustment]:
        sql = "SELECT * FROM adjustments"
        if only_enabled:
            sql += " WHERE enabled = 1"
        sql += " ORDER BY id ASC"
        rows = self.conn.execute(sql).fetchall()
        return [
            Adjustment(
                id=r["id"],
                name=r["name"],
                adj_type=r["adj_type"],
                account=r["account"],
                params=json.loads(r["params_json"]),
                enabled=bool(r["enabled"]),
                notes=r["notes"],
            )
            for r in rows
        ]

    def save_adjustment(self, adj: Adjustment) -> int:
        params_json = json.dumps(adj.params, ensure_ascii=False)
        with self.conn:
            if adj.id is None:
                cur = self.conn.execute(
                    """
                    INSERT INTO adjustments (name, adj_type, account, params_json, enabled, notes)
                    VALUES (?, ?, ?, ?, ?, ?)
                    """,
                    (
                        adj.name.strip(),
                        adj.adj_type,
                        adj.account,
                        params_json,
                        1 if adj.enabled else 0,
                        adj.notes.strip(),
                    ),
                )
                return int(cur.lastrowid)
            else:
                self.conn.execute(
                    """
                    UPDATE adjustments
                    SET name = ?, adj_type = ?, account = ?, params_json = ?, enabled = ?, notes = ?
                    WHERE id = ?
                    """,
                    (
                        adj.name.strip(),
                        adj.adj_type,
                        adj.account,
                        params_json,
                        1 if adj.enabled else 0,
                        adj.notes.strip(),
                        adj.id,
                    ),
                )
                return adj.id

    def delete_adjustment(self, adj_id: int) -> None:
        with self.conn:
            self.conn.execute("DELETE FROM adjustments WHERE id = ?", (adj_id,))
