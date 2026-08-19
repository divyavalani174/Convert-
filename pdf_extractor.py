"""
pdf_extractor.py
Extracts transaction rows (date, narration, debit, credit, balance)
from bank-statement PDFs using pdfplumber.

NOTE: Indian bank statement layouts vary and change over time.
This uses a keyword-based, heuristic column detector rather than
fixed-position parsing, so it works across most banks without a
hard-coded template. If a particular bank's statement doesn't
parse cleanly, tweak HEADER_ALIASES / DATE_FORMATS below or add a
per-bank entry to BANK_CONFIGS.
"""

import re
import pdfplumber
from datetime import datetime

# Keywords used to recognise each column in a statement's header row.
HEADER_ALIASES = {
    "date": ["date", "txn date", "value date", "posting date"],
    "narration": ["narration", "description", "particulars", "details", "remarks", "transaction remarks"],
    "ref": ["ref", "chq", "cheque", "ref no", "reference", "utr"],
    "debit": ["debit", "withdrawal", "withdrawal amt", "dr"],
    "credit": ["credit", "deposit", "deposit amt", "cr"],
    "balance": ["balance", "closing balance", "available balance", "running balance"],
}

# Per-bank hints. Extend this as you calibrate against real statements.
BANK_CONFIGS = {
    "generic": {"date_formats": ["%d/%m/%Y", "%d-%m-%Y", "%d %b %Y", "%d-%b-%Y", "%d/%m/%y"]},
    "sbi":     {"date_formats": ["%d %b %Y", "%d-%m-%Y", "%d/%m/%Y"]},
    "hdfc":    {"date_formats": ["%d/%m/%y", "%d/%m/%Y"]},
    "icici":   {"date_formats": ["%d-%m-%Y", "%d/%m/%Y"]},
    "axis":    {"date_formats": ["%d-%m-%Y", "%d/%m/%Y"]},
    "kotak":   {"date_formats": ["%d-%m-%Y", "%d/%m/%Y"]},
    "pnb":     {"date_formats": ["%d/%m/%Y", "%d-%m-%Y"]},
    "bob":     {"date_formats": ["%d-%m-%Y", "%d/%m/%Y"]},
}

DATE_RE = re.compile(r"\d{1,2}[-/ ][A-Za-z0-9]{2,4}[-/ ]\d{2,4}")
NUMBER_RE = re.compile(r"^-?\(?\d[\d,]*\.?\d{0,2}\)?$")


def _clean_number(val):
    if val is None:
        return None
    val = str(val).strip().replace(",", "")
    if val in ("", "-", "--"):
        return None
    neg = val.startswith("(") and val.endswith(")")
    val = val.strip("()")
    if not NUMBER_RE.match(val.replace("(", "").replace(")", "")) and not re.match(r"^-?\d+\.?\d*$", val):
        return None
    try:
        num = float(val)
        return -num if neg else num
    except ValueError:
        return None


def _match_column(header_cell, wanted_key):
    if not header_cell:
        return False
    cell = header_cell.strip().lower()
    return any(alias in cell for alias in HEADER_ALIASES[wanted_key])


def _map_headers(header_row):
    """Return dict: column_index -> field_name, based on header row text."""
    mapping = {}
    for idx, cell in enumerate(header_row):
        for field in ("date", "narration", "ref", "debit", "credit", "balance"):
            if _match_column(cell, field) and field not in mapping.values():
                mapping[idx] = field
                break
    return mapping


def _parse_date(value, date_formats):
    value = (value or "").strip()
    if not value:
        return None
    for fmt in date_formats:
        try:
            return datetime.strptime(value, fmt).strftime("%Y%m%d")
        except ValueError:
            continue
    # last resort: pull a date-shaped substring and try again with generic formats
    m = DATE_RE.search(value)
    if m:
        for fmt in BANK_CONFIGS["generic"]["date_formats"]:
            try:
                return datetime.strptime(m.group(0).replace(" ", "-"), fmt.replace(" ", "-")).strftime("%Y%m%d")
            except ValueError:
                continue
    return None


def extract_transactions(pdf_path, bank="generic"):
    """
    Returns (transactions, warnings)
    transactions: list of dicts {date, narration, debit, credit, balance}
    warnings: list of human-readable strings about rows that were skipped/ambiguous
    """
    cfg = BANK_CONFIGS.get(bank, BANK_CONFIGS["generic"])
    date_formats = cfg["date_formats"] + BANK_CONFIGS["generic"]["date_formats"]

    transactions = []
    warnings = []
    header_map = None

    with pdfplumber.open(pdf_path) as pdf:
        for page_num, page in enumerate(pdf.pages, start=1):
            tables = page.extract_tables()
            for table in tables:
                if not table:
                    continue
                for row in table:
                    if row is None:
                        continue
                    row = [c.strip() if isinstance(c, str) else c for c in row]

                    # try to detect a header row on each table (in case it repeats per page)
                    candidate_map = _map_headers(row)
                    if candidate_map.get(list(candidate_map.keys())[0] if candidate_map else -1) is not None and \
                       "date" in candidate_map.values() and ("debit" in candidate_map.values() or "credit" in candidate_map.values()):
                        header_map = candidate_map
                        continue

                    if not header_map:
                        continue  # haven't found a header yet on this table

                    date_idx = next((i for i, f in header_map.items() if f == "date"), None)
                    if date_idx is None or date_idx >= len(row):
                        continue
                    raw_date = row[date_idx]
                    date_val = _parse_date(raw_date, date_formats)
                    if not date_val:
                        continue  # not a transaction row (subtotal, page footer, etc.)

                    narration_idx = next((i for i, f in header_map.items() if f == "narration"), None)
                    debit_idx = next((i for i, f in header_map.items() if f == "debit"), None)
                    credit_idx = next((i for i, f in header_map.items() if f == "credit"), None)
                    balance_idx = next((i for i, f in header_map.items() if f == "balance"), None)

                    narration = row[narration_idx] if narration_idx is not None and narration_idx < len(row) else ""
                    debit = _clean_number(row[debit_idx]) if debit_idx is not None and debit_idx < len(row) else None
                    credit = _clean_number(row[credit_idx]) if credit_idx is not None and credit_idx < len(row) else None
                    balance = _clean_number(row[balance_idx]) if balance_idx is not None and balance_idx < len(row) else None

                    if debit is None and credit is None:
                        warnings.append(f"Page {page_num}: skipped row with no debit/credit amount ({raw_date})")
                        continue

                    transactions.append({
                        "date": date_val,
                        "narration": (narration or "").replace("\n", " ").strip() or "Bank transaction",
                        "debit": debit or 0.0,
                        "credit": credit or 0.0,
                        "balance": balance,
                    })

    if not transactions:
        warnings.append(
            "No transactions detected. This PDF's table layout may not match the "
            "expected header keywords — try a text-based (not scanned) statement, "
            "or extend HEADER_ALIASES in pdf_extractor.py for this bank's wording."
        )

    return transactions, warnings
