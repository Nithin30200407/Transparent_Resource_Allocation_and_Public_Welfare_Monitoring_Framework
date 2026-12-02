
import mysql.connector
import pandas as pd
from config import (
    MYSQL_HOST,
    MYSQL_USER,
    MYSQL_PASSWORD,
    MYSQL_DATABASE,
    MYSQL_PORT,
)


def load_transactions():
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
            t.transaction_date,
            t.description
        FROM transactions AS t
        JOIN schemes AS s
            ON t.scheme_id = s.scheme_id
        ORDER BY t.transaction_date, t.transaction_id
    """

    try:
        df = pd.read_sql(query, connection)
    finally:
        connection.close()

    return df


def main():
    df = load_transactions()

    if df.empty:
        print("No transactions found in the database.")
        return

    df["amount"] = pd.to_numeric(df["amount"], errors="coerce")
    df["transaction_date"] = pd.to_datetime(
        df["transaction_date"], errors="coerce"
    )

    print("\n========== TRANSACTION DATA SUMMARY ==========")
    print(f"Total transactions: {len(df)}")
    print(f"Unique schemes: {df['scheme_id'].nunique()}")
    print(f"Missing amounts: {df['amount'].isna().sum()}")
    print(f"Missing dates: {df['transaction_date'].isna().sum()}")

    print("\n========== TRANSACTION TYPES ==========")
    print(df["transaction_type"].value_counts(dropna=False))

    print("\n========== AMOUNT STATISTICS ==========")
    print(df["amount"].describe())

    print("\n========== SCHEME-WISE SUMMARY ==========")
    summary = (
        df.groupby(["scheme_name", "transaction_type"])["amount"]
        .agg(["count", "sum", "mean", "max"])
        .round(2)
    )
    print(summary.to_string())

    print("\n========== SAMPLE TRANSACTIONS ==========")
    print(
        df[
            [
                "transaction_id",
                "scheme_name",
                "transaction_type",
                "amount",
                "transaction_date",
            ]
        ]
        .head(10)
        .to_string(index=False)
    )


if __name__ == "__main__":
    main()