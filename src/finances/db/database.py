from __future__ import annotations

import json
import os
import sqlite3
from pathlib import Path


def get_default_db_path() -> Path:
    env_path = os.environ.get("FINANCES_DB_PATH")
    if env_path:
        return Path(env_path)
    xdg_data = os.environ.get("XDG_DATA_HOME")
    base_dir = Path(xdg_data) if xdg_data else (Path.home() / ".local" / "share")
    data_dir = base_dir / "finances-app"
    data_dir.mkdir(parents=True, exist_ok=True)
    return data_dir / "finances.db"


SCHEMA_SQL = """
CREATE TABLE IF NOT EXISTS profiles (
    name TEXT PRIMARY KEY,
    weekly_hours REAL NOT NULL,
    current_net_worth REAL NOT NULL,
    expected_return_pct REAL NOT NULL,
    goal_amount REAL NOT NULL
);

CREATE TABLE IF NOT EXISTS transactions (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    account TEXT NOT NULL,
    tx_date TEXT NOT NULL,
    year_month TEXT NOT NULL,
    concept TEXT NOT NULL,
    raw_category TEXT NOT NULL,
    category TEXT NOT NULL,
    amount REAL NOT NULL,
    import_hash TEXT NOT NULL UNIQUE,
    is_ignored INTEGER NOT NULL DEFAULT 0,
    source_file TEXT NOT NULL DEFAULT ''
);

CREATE INDEX IF NOT EXISTS idx_tx_account_ym ON transactions(account, year_month);
CREATE INDEX IF NOT EXISTS idx_tx_date ON transactions(tx_date);

CREATE TABLE IF NOT EXISTS future_plans (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    owner TEXT NOT NULL,
    plan_type TEXT NOT NULL,
    concept TEXT NOT NULL,
    monthly_amount REAL NOT NULL,
    start_ym TEXT NOT NULL,
    end_ym TEXT
);

CREATE TABLE IF NOT EXISTS category_rules (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    keyword TEXT NOT NULL,
    match_field TEXT NOT NULL DEFAULT 'category',
    bucket_503020 TEXT NOT NULL DEFAULT 'none',
    focus_area TEXT,
    ine_area TEXT,
    remap_category TEXT,
    priority INTEGER NOT NULL DEFAULT 100,
    enabled INTEGER NOT NULL DEFAULT 1
);

CREATE TABLE IF NOT EXISTS adjustments (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    name TEXT NOT NULL,
    adj_type TEXT NOT NULL,
    account TEXT NOT NULL DEFAULT 'ALL',
    params_json TEXT NOT NULL,
    enabled INTEGER NOT NULL DEFAULT 1,
    notes TEXT NOT NULL DEFAULT ''
);
"""


DEFAULT_PROFILES = [
    ("Pau", 39.0, 22142.0, 7.0, 500000.0),
    ("Alba", 25.0, 15000.0, 7.0, 500000.0),
]


def _build_default_rules() -> list[tuple]:
    """Build initial category rules mirroring the original HTML dashboard."""
    rules: list[tuple] = []

    def add(
        keywords: list[str],
        *,
        match_field: str = "category",
        bucket: str = "none",
        focus: str | None = None,
        ine: str | None = None,
        priority: int = 100,
    ) -> None:
        for kw in keywords:
            rules.append((kw, match_field, bucket, focus, ine, None, priority, 1))

    # Ignored & Savings (highest priority)
    add(["AJUSTE"], bucket="ignore", priority=10)
    add(["AHORRO", "MEDIOLANUM"], bucket="saving", priority=20)

    # Core Needs
    add(["VIVIENDA", "MEL"], bucket="need", ine="vivienda", priority=30)
    add(["COMUNA"], bucket="need", priority=30)
    add(["TRANSPORTE"], bucket="need", ine="transporte", priority=30)
    add(["MOVIL"], bucket="need", ine="comunicaciones", priority=30)

    # Focus: Compra Semanal (also Need + INE Alimentación)
    add(
        [
            "COMPRA", "SUPER", "ALIMENTACION", "MERCADONA", "CARREFOUR",
            "BONPREU", "CONDIS", "FRUITERIA", "CARNE", "MOLINE", "PANADERIA",
        ],
        bucket="need",
        focus="compra",
        ine="alimentacion",
        priority=40,
    )

    # Focus: Ocio & Amazon
    add(["AMAZON", "JUGUETE", "TOY", "JOCS", "JUEGO"], bucket="want", focus="amazon", priority=45)
    add(
        [
            "OCIO", "RESTAURANTE", "CINE", "VIAJE", "VACACION", "HOTEL",
            "BAR", "CAPRICHO", "BERENADOR", "SOPAR", "AROMA", "KRIPTON",
        ],
        bucket="want",
        focus="amazon",
        ine="ocio",
        priority=45,
    )

    # Focus: Ropa & Calzado
    add(
        ["ROPA", "ZAPATO", "MODA", "VESTIDO", "ZARA", "MANGO", "PRIMARK", "DECATHLON", "CALZADO"],
        bucket="want",
        focus="ropa",
        ine="ropa",
        priority=45,
    )

    # Focus: Belleza & Estética
    add(
        ["BELLEZA", "ESTETICA", "COSMETICA", "MAQUILLAJE", "DRUNI", "SEPHORA", "KIKO", "RITUALS", "PRIMOR"],
        bucket="want",
        focus="belleza",
        priority=45,
    )
    add(["PELUQUERIA"], bucket="want", focus="belleza", ine="salud", priority=45)

    # Additional INE benchmark mappings
    add(
        ["ALQUILER", "HIPOTECA", "LUZ", "AGUA", "GAS", "COMUNIDAD", "IBI", "HOGAR", "SUMINISTRO"],
        bucket="need",
        ine="vivienda",
        priority=50,
    )
    add(
        ["GASOLINA", "COCHE", "TALLER", "PEAJE", "PARKING", "BENZINERA", "BIP DRIVE", "ITV", "SEGURO AUTO", "SEGURO COCHE"],
        bucket="need",
        ine="transporte",
        priority=50,
    )
    add(["GIMNASIO", "NETFLIX", "SPOTIFY"], bucket="want", ine="ocio", priority=55)
    add(
        ["FORMACION", "COLEGIO", "ESCOLA", "NIÑOS", "NENS", "LLAR", "CANGUR", "EXTRAESCOLAR", "ABACUS", "EDUCACION", "MATRICULA"],
        bucket="need",
        ine="educacion",
        priority=55,
    )
    add(
        ["SALUD", "FARMACIA", "DENTISTA", "MEDICO", "MUTUA", "HIGIENE", "OPTICA", "LENTILLAS", "CUIDADO PERSONAL"],
        bucket="need",
        ine="salud",
        priority=55,
    )
    add(["UNIFORME"], bucket="want", ine="ropa", priority=55)
    add(
        ["COMUNICACION", "INTERNET", "FIBRA", "TELEFONO", "BANCO", "COMISION", "SEGURO VIDA", "SEGUROS", "FINANCIERO"],
        bucket="need",
        ine="comunicaciones",
        priority=55,
    )
    return rules


def _build_default_adjustments() -> list[tuple]:
    return [
        (
            "Excluir Carrefour Pass duplicado (2025-2026)",
            "exclude_date_range",
            "ALL",
            json.dumps({
                "start_date": "2025-03-21",
                "end_date": "2026-04-20",
                "keywords": ["CARREFOURPASS", "FINANCIERA CARREFOUR"],
            }),
            1,
            "Evita duplicar recibos de tarjeta cuando se importa el extracto detallado de Carrefour Pass.",
        ),
        (
            "Dividir pago 20.000€ (02/03/2023) Alba / Pau",
            "split_transaction",
            "Alba",
            json.dumps({
                "tx_date": "2023-03-02",
                "abs_amount": 20000.0,
                "target_account": "Pau",
                "ratio": 0.5,
                "target_category": "Transporte",
                "target_concept": "Mitad pago de 20.000€ (Abonado por Alba)",
            }),
            1,
            "Imputa el 50% (10.000€) a Pau y reduce el cargo de Alba a la mitad.",
        ),
        (
            "Excluir movimiento atípico 35.000€ (Alba)",
            "exclude_exact_amount",
            "Alba",
            json.dumps({"abs_amount": 35000.0}),
            1,
            "Excluye transferencia/operación puntual de 35.000€ de las métricas de Alba.",
        ),
        (
            "Ahorro histórico amortizado Alba (7.017,09€)",
            "amortize_saving",
            "Alba",
            json.dumps({
                "total_amount": 7017.09,
                "months": 38,
                "start_ym": "2023-01",
                "category": "Ahorro Extra",
                "concept": "Ahorro Histórico (Ajuste 7.017,09€)",
            }),
            1,
            "Reparte 7.017,09€ de ahorro histórico en 38 cuotas mensuales desde enero 2023.",
        ),
    ]


class Database:
    def __init__(self, db_path: str | Path | None = None) -> None:
        self.db_path = str(db_path) if db_path is not None else str(get_default_db_path())
        self.conn = sqlite3.connect(self.db_path)
        self.conn.row_factory = sqlite3.Row
        self.initialize()

    def initialize(self) -> None:
        with self.conn:
            self.conn.executescript(SCHEMA_SQL)
            self._seed_defaults()

    def _seed_defaults(self) -> None:
        cur = self.conn.cursor()

        cur.execute("SELECT COUNT(*) FROM profiles")
        if cur.fetchone()[0] == 0:
            cur.executemany(
                "INSERT INTO profiles (name, weekly_hours, current_net_worth, expected_return_pct, goal_amount) "
                "VALUES (?, ?, ?, ?, ?)",
                DEFAULT_PROFILES,
            )

        cur.execute("SELECT COUNT(*) FROM category_rules")
        if cur.fetchone()[0] == 0:
            cur.executemany(
                "INSERT INTO category_rules "
                "(keyword, match_field, bucket_503020, focus_area, ine_area, remap_category, priority, enabled) "
                "VALUES (?, ?, ?, ?, ?, ?, ?, ?)",
                _build_default_rules(),
            )

        cur.execute("SELECT COUNT(*) FROM adjustments")
        if cur.fetchone()[0] == 0:
            cur.executemany(
                "INSERT INTO adjustments (name, adj_type, account, params_json, enabled, notes) "
                "VALUES (?, ?, ?, ?, ?, ?)",
                _build_default_adjustments(),
            )

    def close(self) -> None:
        self.conn.close()
