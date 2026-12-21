from __future__ import annotations

import csv
import hashlib
import io
from collections import Counter
from pathlib import Path

from finances.domain.models import Transaction


def parse_spanish_amount(raw: str) -> float:
    cleaned = raw.replace("€", "").replace("\u00a0", "").strip()
    if not cleaned:
        return 0.0
    # Handle Spanish format "1.234,56" vs standard "1234.56"
    if "," in cleaned and "." in cleaned:
        cleaned = cleaned.replace(".", "").replace(",", ".")
    elif "," in cleaned:
        cleaned = cleaned.replace(",", ".")
    try:
        return float(cleaned)
    except ValueError:
        return 0.0


def parse_date_to_iso(raw: str) -> tuple[str, str] | None:
    s = raw.strip()
    if "/" in s:
        parts = s.split("/")
        if len(parts) == 3:
            dd, mm, yyyy = parts[0].zfill(2), parts[1].zfill(2), parts[2]
            if len(yyyy) == 4 and dd.isdigit() and mm.isdigit() and yyyy.isdigit():
                return f"{yyyy}-{mm}-{dd}", f"{yyyy}-{mm}"
    elif "-" in s:
        parts = s.split("-")
        if len(parts) == 3 and len(parts[0]) == 4:
            yyyy, mm, dd = parts[0], parts[1].zfill(2), parts[2].zfill(2)
            if dd.isdigit() and mm.isdigit() and yyyy.isdigit():
                return f"{yyyy}-{mm}-{dd}", f"{yyyy}-{mm}"
    return None


def _detect_delimiter(sample_lines: list[str]) -> str:
    for line in sample_lines[1:6]:
        if line.strip():
            if line.count(";") >= 3 and line.count(",") < 3:
                return ";"
            return ","
    return ","


def parse_csv_text(text: str, account: str, source_file: str = "") -> list[Transaction]:
    lines = text.splitlines()
    if len(lines) < 2:
        return []

    delimiter = _detect_delimiter(lines)
    reader = csv.reader(io.StringIO(text), delimiter=delimiter)
    next(reader, None)  # skip header

    transactions: list[Transaction] = []
    occurrence_counter: Counter[str] = Counter()

    for row in reader:
        if len(row) < 4:
            continue
        parsed_date = parse_date_to_iso(row[0])
        if parsed_date is None:
            continue
        tx_date, year_month = parsed_date
        concept = row[1].strip()
        raw_category = row[2].strip() or "GENERAL"
        amount = parse_spanish_amount(row[3])

        base_key = f"{account}|{tx_date}|{concept}|{raw_category}|{amount:.2f}"
        occurrence_counter[base_key] += 1
        occ = occurrence_counter[base_key]
        import_hash = hashlib.sha256(f"{base_key}#{occ}".encode("utf-8")).hexdigest()

        transactions.append(
            Transaction(
                id=None,
                account=account,
                tx_date=tx_date,
                year_month=year_month,
                concept=concept,
                raw_category=raw_category,
                category=raw_category,
                amount=amount,
                import_hash=import_hash,
                is_ignored=False,
                source_file=source_file,
            )
        )
    return transactions


def parse_csv_file(path: str | Path, account: str) -> list[Transaction]:
    p = Path(path)
    try:
        text = p.read_text(encoding="utf-8-sig")
    except UnicodeDecodeError:
        text = p.read_text(encoding="latin-1")
    return parse_csv_text(text, account=account, source_file=p.name)
