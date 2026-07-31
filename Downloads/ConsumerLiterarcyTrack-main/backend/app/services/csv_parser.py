import io
from datetime import datetime
from decimal import Decimal, InvalidOperation
from typing import Any
import pandas as pd


def parse_transactions_csv(csv_bytes: bytes, default_source: str = "csv_upload") -> tuple[list[dict[str, Any]], list[str]]:
    """
    Parses a bank statement CSV upload.
    Normalized columns supported: date/transaction_date, amount, category, merchant, type, description.
    Returns (valid_transactions, error_messages).
    """
    csv_file = io.BytesIO(csv_bytes)
    try:
        df = pd.read_csv(csv_file)
    except Exception as e:
        return [], [f"Failed to parse CSV file: {str(e)}"]

    # Normalize column headers
    df.columns = [col.strip().lower().replace(" ", "_") for col in df.columns]

    valid_transactions = []
    errors = []

    for idx, row in df.iterrows():
        row_num = idx + 2  # 1-indexed header is line 1

        # Amount
        raw_amount = row.get("amount")
        if pd.isna(raw_amount):
            errors.append(f"Row {row_num}: Missing amount")
            continue

        try:
            amount_str = str(raw_amount).replace("$", "").replace(",", "").strip()
            amount = Decimal(amount_str)
        except (ValueError, InvalidOperation):
            errors.append(f"Row {row_num}: Invalid amount '{raw_amount}'")
            continue

        # Date
        raw_date = row.get("date") or row.get("transaction_date")
        if pd.isna(raw_date) or not raw_date:
            date_val = datetime.utcnow()
        else:
            try:
                date_val = pd.to_datetime(raw_date).to_pydatetime()
            except Exception:
                date_val = datetime.utcnow()

        category = str(row.get("category", "General")).strip() if not pd.isna(row.get("category")) else "General"
        merchant = str(row.get("merchant", "Vendor")).strip() if not pd.isna(row.get("merchant")) else "Vendor"
        tx_type = str(row.get("type", "debit")).strip().lower() if not pd.isna(row.get("type")) else "debit"
        if tx_type not in ["debit", "credit"]:
            tx_type = "debit"

        description = str(row.get("description", "")).strip() if not pd.isna(row.get("description")) else None
        source = str(row.get("source", default_source)).strip() if not pd.isna(row.get("source")) else default_source

        valid_transactions.append({
            "date": date_val,
            "amount": amount,
            "category": category,
            "merchant": merchant,
            "type": tx_type,
            "description": description,
            "source": source,
        })

    return valid_transactions, errors
