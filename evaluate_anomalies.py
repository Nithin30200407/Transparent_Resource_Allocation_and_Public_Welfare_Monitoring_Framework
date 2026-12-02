"""
Evaluate simple anomaly-screening methods on synthetic, labelled data.

Expected input: synthetic_transactions.csv in the same folder, with columns:
    amount, transaction_type, transaction_date, label
where label values are NORMAL and UNUSUAL (case-insensitive).

This evaluates a deliberately synthetic test set. Results must not be
presented as real-world fraud-detection accuracy.
"""

from pathlib import Path
import sys

import numpy as np
import pandas as pd
from sklearn.ensemble import IsolationForest
from sklearn.metrics import (
    confusion_matrix,
    precision_score,
    recall_score,
    f1_score,
)

BASE_DIR = Path(__file__).resolve().parent
INPUT_FILE = BASE_DIR / "synthetic_transactions.csv"
OUTPUT_FILE = BASE_DIR / "anomaly_evaluation_results.csv"

RANDOM_STATE = 42


def iqr_predictions(train_amounts, all_amounts):
    q1 = train_amounts.quantile(0.25)
    q3 = train_amounts.quantile(0.75)
    threshold = q3 + 1.5 * (q3 - q1)
    return (all_amounts > threshold).astype(int), float(threshold)


def percentile_predictions(train_amounts, all_amounts, percentile=0.99):
    threshold = float(train_amounts.quantile(percentile))
    return (all_amounts > threshold).astype(int), threshold


def prepare_data():
    if not INPUT_FILE.exists():
        print(f"ERROR: Cannot find {INPUT_FILE.name}")
        print("Place synthetic_transactions.csv beside this script.")
        sys.exit(1)

    df = pd.read_csv(INPUT_FILE)

    required = {"amount", "transaction_type", "transaction_date", "label"}
    missing = required - set(df.columns)
    if missing:
        print("ERROR: Missing required CSV columns:", ", ".join(sorted(missing)))
        print("Available columns:", ", ".join(df.columns))
        sys.exit(1)

    df["amount"] = pd.to_numeric(df["amount"], errors="coerce")
    df["transaction_date"] = pd.to_datetime(
        df["transaction_date"], errors="coerce"
    )
    df["label"] = df["label"].astype(str).str.strip().str.upper()
    df["transaction_type"] = (
        df["transaction_type"].astype(str).str.strip().str.upper()
    )

    df = df.dropna(
        subset=["amount", "transaction_date", "label"]
    ).copy()
    df = df[df["amount"] >= 0].reset_index(drop=True)

    label_map = {"NORMAL": 0, "UNUSUAL": 1, "ANOMALY": 1, "ANOMALOUS": 1}
    df["actual"] = df["label"].map(label_map)
    df = df.dropna(subset=["actual"]).copy()
    df["actual"] = df["actual"].astype(int)

    if df["actual"].nunique() < 2:
        print("ERROR: The CSV must contain both NORMAL and UNUSUAL labels.")
        sys.exit(1)

    return df


def evaluate_method(name, y_true, y_pred, threshold_text=""):
    tn, fp, fn, tp = confusion_matrix(
        y_true, y_pred, labels=[0, 1]
    ).ravel()

    return {
        "method": name,
        "threshold_or_setting": threshold_text,
        "records": int(len(y_true)),
        "actual_unusual": int(np.sum(y_true)),
        "flagged": int(np.sum(y_pred)),
        "true_positives": int(tp),
        "false_positives": int(fp),
        "true_negatives": int(tn),
        "false_negatives": int(fn),
        "precision": round(
            precision_score(y_true, y_pred, zero_division=0), 4
        ),
        "recall": round(
            recall_score(y_true, y_pred, zero_division=0), 4
        ),
        "f1_score": round(
            f1_score(y_true, y_pred, zero_division=0), 4
        ),
    }


def main():
    df = prepare_data()
    y_true = df["actual"].to_numpy()
    amounts = df["amount"].astype(float)

    # Avoid training on deliberately labelled unusual examples.
    normal_amounts = df.loc[df["actual"] == 0, "amount"].astype(float)
    if len(normal_amounts) < 10:
        print("ERROR: Need at least 10 NORMAL examples to train thresholds.")
        sys.exit(1)

    results = []

    pred_iqr, iqr_threshold = iqr_predictions(normal_amounts, amounts)
    results.append(evaluate_method(
        "Global IQR threshold",
        y_true,
        pred_iqr.to_numpy(),
        f"upper threshold = {iqr_threshold:.2f}",
    ))

    pred_p99, p99_threshold = percentile_predictions(
        normal_amounts, amounts, percentile=0.99
    )
    results.append(evaluate_method(
        "99th percentile amount baseline",
        y_true,
        pred_p99.to_numpy(),
        f"threshold = {p99_threshold:.2f}",
    ))

    # Amount-only Isolation Forest is included as a comparison. Fit only on
    # normal records, then score all records.
    amount_model = IsolationForest(
        n_estimators=300,
        contamination="auto",
        random_state=RANDOM_STATE,
    )
    amount_model.fit(np.log1p(normal_amounts.to_numpy()).reshape(-1, 1))
    amount_scores = amount_model.decision_function(
        np.log1p(amounts.to_numpy()).reshape(-1, 1)
    )
    # Isolation Forest marks lower decision_function values as more unusual.
    # Use a training-normal 1st percentile as a transparent cutoff.
    normal_scores = amount_model.decision_function(
        np.log1p(normal_amounts.to_numpy()).reshape(-1, 1)
    )
    iso_cutoff = float(np.quantile(normal_scores, 0.01))
    pred_iso_amount = (amount_scores < iso_cutoff).astype(int)
    results.append(evaluate_method(
        "Isolation Forest (amount only)",
        y_true,
        pred_iso_amount,
        f"normal-training score 1st percentile = {iso_cutoff:.6f}",
    ))

    # Multifeature Isolation Forest: amount + transaction type + calendar
    # features. OneHotEncoder is not needed for the single binary type feature.
    features = pd.DataFrame(index=df.index)
    features["log_amount"] = np.log1p(df["amount"].clip(lower=0))
    features["is_utilization"] = (
        df["transaction_type"] == "UTILIZATION"
    ).astype(int)
    features["day_of_week"] = df["transaction_date"].dt.dayofweek
    features["month"] = df["transaction_date"].dt.month

    normal_features = features.loc[df["actual"] == 0]
    full_model = IsolationForest(
        n_estimators=300,
        contamination="auto",
        random_state=RANDOM_STATE,
    )
    full_model.fit(normal_features)
    full_scores = full_model.decision_function(features)
    normal_full_scores = full_model.decision_function(normal_features)
    full_cutoff = float(np.quantile(normal_full_scores, 0.01))
    pred_full = (full_scores < full_cutoff).astype(int)
    results.append(evaluate_method(
        "Isolation Forest (amount + type + date)",
        y_true,
        pred_full,
        f"normal-training score 1st percentile = {full_cutoff:.6f}",
    ))

    results_df = pd.DataFrame(results)
    results_df.to_csv(OUTPUT_FILE, index=False)

    print("\nSYNTHETIC ANOMALY SCREENING EVALUATION")
    print("=" * 72)
    print(f"Input file: {INPUT_FILE.name}")
    print(f"Records evaluated: {len(df)}")
    print(f"Known unusual examples: {int(y_true.sum())}")
    print("\nMetrics (higher precision/recall/F1 is not a guarantee of real-world performance):")
    print(results_df.to_string(index=False))
    print(f"\nSaved comparison table to: {OUTPUT_FILE.name}")
    print(
        "\nIMPORTANT: This is a synthetic, labelled test set. "
        "These scores are not evidence of real-world fraud detection "
        "accuracy. The system flags records for human review."
    )


if __name__ == "__main__":
    main()
