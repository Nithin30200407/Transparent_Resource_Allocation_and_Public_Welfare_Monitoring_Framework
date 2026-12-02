import pandas as pd
import mysql.connector

from config import (
    MYSQL_HOST,
    MYSQL_USER,
    MYSQL_PASSWORD,
    MYSQL_DATABASE,
    MYSQL_PORT,
)


def _iqr_threshold(values):
    """Return the conventional upper IQR screening threshold."""
    values = pd.to_numeric(values, errors="coerce").dropna()
    values = values[values >= 0]

    if values.empty:
        return None

    q1 = values.quantile(0.25)
    q3 = values.quantile(0.75)
    return float(q3 + 1.5 * (q3 - q1))


def detect_anomalies():
    """
    Screen database transactions for unusual amounts.

    This is an explainable screening tool, not a fraud classifier.
    It combines:
      1) a global IQR threshold across valid non-negative amounts;
      2) a transaction-type IQR threshold when that type has enough
         observations to make a within-type comparison less unstable;
      3) an explicit invalid-negative-amount rule.

    Returns the DataFrame columns expected by app.py / anomalies.html:
    transaction_id, scheme_id, scheme_name, transaction_type, amount,
    transaction_date, anomaly_score, anomaly_status, reason, threshold.
    """
    connection = None
    try:
        connection = mysql.connector.connect(
            host=MYSQL_HOST,
            user=MYSQL_USER,
            password=MYSQL_PASSWORD,
            database=MYSQL_DATABASE,
            port=MYSQL_PORT,
        )

        query = """
            SELECT
                t.transaction_id,
                t.scheme_id,
                s.scheme_name,
                t.transaction_type,
                t.amount,
                t.transaction_date
            FROM transactions AS t
            LEFT JOIN schemes AS s
                ON t.scheme_id = s.scheme_id
            ORDER BY t.transaction_date DESC, t.transaction_id DESC
        """
        df = pd.read_sql(query, connection)
    finally:
        if connection is not None:
            try:
                if connection.is_connected():
                    connection.close()
            except Exception:
                pass

    expected = [
        "transaction_id", "scheme_id", "scheme_name", "transaction_type",
        "amount", "transaction_date", "anomaly_score", "anomaly_status",
        "reason", "threshold",
    ]
    if df.empty:
        return pd.DataFrame(columns=expected)

    df["amount"] = pd.to_numeric(df["amount"], errors="coerce")
    df["transaction_date"] = pd.to_datetime(
        df["transaction_date"], errors="coerce"
    )
    df["transaction_type"] = (
        df["transaction_type"].fillna("UNKNOWN").astype(str).str.upper()
    )
    df = df.dropna(subset=["amount", "transaction_date"]).copy()

    if df.empty:
        return pd.DataFrame(columns=expected)

    valid_amounts = df.loc[df["amount"] >= 0, "amount"]
    global_threshold = _iqr_threshold(valid_amounts)

    if global_threshold is None:
        global_threshold = 0.0

    # Initialize a single, consistent set of outputs for every row.
    df["threshold"] = float(global_threshold)
    df["anomaly_score"] = df["amount"] - float(global_threshold)
    df["anomaly_status"] = "Normal"
    df["reason"] = "No amount-based screening rule triggered"

    negative_mask = df["amount"] < 0
    df.loc[negative_mask, "anomaly_status"] = "Potential Anomaly"
    df.loc[negative_mask, "reason"] = "Invalid negative transaction amount"

    global_mask = (
        (df["amount"] >= 0) &
        (df["amount"] > float(global_threshold))
    )
    df.loc[global_mask, "anomaly_status"] = "Potential Anomaly"
    df.loc[
        global_mask, "reason"
    ] = "Transaction amount exceeds the overall IQR screening threshold"

    # Type-aware screening: only apply if there are at least 8 valid
    # observations of that transaction type. This avoids unstable thresholds
    # from very small groups. Global screening remains active regardless.
    min_group_size = 8
    for transaction_type, group in df.groupby("transaction_type"):
        group_valid = group.loc[group["amount"] >= 0, "amount"]
        if len(group_valid) < min_group_size:
            continue

        type_threshold = _iqr_threshold(group_valid)
        if type_threshold is None:
            continue

        df.loc[group.index, "threshold"] = float(type_threshold)
        df.loc[group.index, "anomaly_score"] = (
            df.loc[group.index, "amount"] - float(type_threshold)
        )

        type_mask = (
            (df.index.isin(group.index)) &
            (df["amount"] >= 0) &
            (df["amount"] > float(type_threshold))
        )

        df.loc[type_mask, "anomaly_status"] = "Potential Anomaly"
        df.loc[
            type_mask, "reason"
        ] = (
            "Transaction amount exceeds the IQR screening threshold "
            f"for {transaction_type} transactions"
        )

    # Invalid negatives remain explicitly flagged, even after type screening.
    df.loc[negative_mask, "anomaly_status"] = "Potential Anomaly"
    df.loc[negative_mask, "reason"] = "Invalid negative transaction amount"

    # The score is amount minus the threshold used for that transaction.
    # It is not a probability or a confidence score.
    df["threshold"] = pd.to_numeric(df["threshold"], errors="coerce").round(2)
    df["anomaly_score"] = pd.to_numeric(
        df["anomaly_score"], errors="coerce"
    ).round(2)

    df = df.sort_values(
        by=["anomaly_status", "anomaly_score", "amount"],
        ascending=[False, False, False],
    )

    return df.reset_index(drop=True)
