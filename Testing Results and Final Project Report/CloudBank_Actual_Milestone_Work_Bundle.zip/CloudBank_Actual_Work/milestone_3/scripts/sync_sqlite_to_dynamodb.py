#!/usr/bin/env python3
"""One-time migration of existing local CloudBank users and ledger rows to DynamoDB.

Set DATABASE_PATH to the SQLite database created by Milestone 1. This script
copies records only; it never deletes or modifies the source database.
"""
from __future__ import annotations

import os
import sqlite3
import sys
from pathlib import Path

from services.aws_banking import AwsBankingIntegration


def main() -> int:
    region = os.getenv("AWS_REGION", "").strip()
    topic_arn = os.getenv("SNS_TOPIC_ARN", "").strip()
    db_path = os.getenv("DATABASE_PATH", "instance/cloudbank.sqlite3")
    if not region:
        print("Set AWS_REGION to your Troven Labs region.", file=sys.stderr)
        return 2
    # SNS is not used during a one-time sync, but the service is built with the
    # same configuration shape as the live application.
    service = AwsBankingIntegration(
        region_name=region,
        users_table_name=os.getenv("DYNAMODB_USERS_TABLE", "CloudBankUsers"),
        transactions_table_name=os.getenv("DYNAMODB_TRANSACTIONS_TABLE", "CloudBankTransactions"),
        sns_topic_arn=topic_arn or "arn:aws:sns:region:account:unused-during-sync",
        suspicious_threshold_paise=int(os.getenv("SUSPICIOUS_TRANSACTION_THRESHOLD_PAISE", "1000000")),
    )
    path = Path(db_path)
    if not path.is_file():
        print(f"SQLite database was not found: {path}", file=sys.stderr)
        return 2
    connection = sqlite3.connect(path)
    connection.row_factory = sqlite3.Row
    try:
        users = connection.execute(
            """SELECT u.id, u.full_name, u.email, u.created_at, a.account_number
               FROM users u JOIN accounts a ON a.user_id=u.id"""
        ).fetchall()
        for user in users:
            service.put_user(dict(user))
        transactions = connection.execute(
            """SELECT t.*, a.account_number,
                      cp.account_number AS counterparty_number
               FROM transactions t JOIN accounts a ON a.id=t.account_id
               LEFT JOIN accounts cp ON cp.id=t.counterparty_account_id
               ORDER BY t.id"""
        ).fetchall()
        new_count = 0
        for transaction in transactions:
            new_count += int(service.put_transaction(dict(transaction)))
        print(f"Synced {len(users)} user record(s) and {new_count} new transaction record(s).")
        print("SNS notifications were not replayed during migration.")
        return 0
    finally:
        connection.close()


if __name__ == "__main__":
    raise SystemExit(main())
