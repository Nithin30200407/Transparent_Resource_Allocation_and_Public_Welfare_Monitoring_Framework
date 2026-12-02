
import numpy as np
import pandas as pd


def generate_test_data(seed=42):
    rng = np.random.default_rng(seed)

    schemes = [
        "Student Scholarship Scheme",
        "Healthcare Assistance Scheme",
        "Rural Housing Support Scheme",
        "Skill Development Scheme",
        "Women Skill Development Program",
        "Agricultural Assistance Scheme",
        "Small Business Support Scheme",
        "Food Security Scheme",
        "Rural Employment Scheme",
        "Senior Citizen Welfare Scheme",
    ]

    rows = []
    transaction_id = 1
    dates = pd.date_range(
        start="2025-01-01",
        end="2026-09-30",
        freq="D",
    )

    for scheme_id, scheme_name in enumerate(schemes, start=1):
        for _ in range(60):
            transaction_type = rng.choice(
                ["RELEASE", "UTILIZATION"],
                p=[0.4, 0.6],
            )

            if transaction_type == "RELEASE":
                amount = rng.normal(500_000, 150_000)
            else:
                amount = rng.normal(250_000, 80_000)

            amount = max(10_000, round(amount, 2))
            transaction_date = rng.choice(dates)

            rows.append({
                "transaction_id": transaction_id,
                "scheme_id": scheme_id,
                "scheme_name": scheme_name,
                "transaction_type": transaction_type,
                "amount": amount,
                "transaction_date": transaction_date,
                "known_test_label": "NORMAL",
            })

            transaction_id += 1

    # Add deliberately unusual test records.
    # These labels are for evaluation only and are not
    # used as model input features.
    unusual_examples = [
        (
            "Student Scholarship Scheme",
            1,
            "UTILIZATION",
            4_500_000,
            "2026-08-12",
        ),
        (
            "Healthcare Assistance Scheme",
            2,
            "RELEASE",
            5_800_000,
            "2026-08-18",
        ),
        (
            "Rural Housing Support Scheme",
            3,
            "UTILIZATION",
            3_900_000,
            "2026-09-02",
        ),
        (
            "Women Skill Development Program",
            5,
            "RELEASE",
            6_200_000,
            "2026-09-15",
        ),
        (
            "Food Security Scheme",
            8,
            "UTILIZATION",
            4_100_000,
            "2026-09-20",
        ),
    ]

    for scheme_name, scheme_id, tx_type, amount, date in unusual_examples:
        rows.append({
            "transaction_id": transaction_id,
            "scheme_id": scheme_id,
            "scheme_name": scheme_name,
            "transaction_type": tx_type,
            "amount": amount,
            "transaction_date": pd.Timestamp(date),
            "known_test_label": "UNUSUAL",
        })
        transaction_id += 1

    df = pd.DataFrame(rows)

    return df


if __name__ == "__main__":
    df = generate_test_data()

    output_file = "synthetic_transactions.csv"
    df.to_csv(output_file, index=False)

    print("Synthetic dataset created successfully.")
    print("Output file:", output_file)
    print("Total records:", len(df))
    print("Schemes:", df["scheme_name"].nunique())
    print("\nKnown test labels:")
    print(df["known_test_label"].value_counts())
    print("\nSample records:")
    print(df.head(5).to_string(index=False))
