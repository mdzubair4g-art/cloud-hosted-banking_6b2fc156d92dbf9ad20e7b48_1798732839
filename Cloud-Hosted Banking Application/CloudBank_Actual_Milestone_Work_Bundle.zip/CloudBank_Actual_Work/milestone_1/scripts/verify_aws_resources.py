#!/usr/bin/env python3
"""Verify provisioned CloudBank DynamoDB tables, GSIs, SNS topic and subscriptions."""
from __future__ import annotations

import json
import os
import sys

import boto3
from botocore.exceptions import ClientError


def main() -> int:
    region = os.getenv("AWS_REGION", "").strip()
    if not region:
        print("Set AWS_REGION to the region assigned in Troven Labs.", file=sys.stderr)
        return 2
    users = os.getenv("DYNAMODB_USERS_TABLE", "CloudBankUsers")
    transactions = os.getenv("DYNAMODB_TRANSACTIONS_TABLE", "CloudBankTransactions")
    topic_arn = os.getenv("SNS_TOPIC_ARN", "").strip()
    session = boto3.Session(region_name=region)
    ddb = session.client("dynamodb")
    sns = session.client("sns")
    expected = {
        users: ["EmailIndex"],
        transactions: ["AccountHistoryIndex", "ReferenceIndex"],
    }
    result = {"region": region, "tables": {}, "sns_topic": None, "errors": []}
    for table_name, required_indexes in expected.items():
        try:
            table = ddb.describe_table(TableName=table_name)["Table"]
            active_indexes = {
                item["IndexName"]: item.get("IndexStatus")
                for item in table.get("GlobalSecondaryIndexes", [])
            }
            missing = [name for name in required_indexes if active_indexes.get(name) != "ACTIVE"]
            result["tables"][table_name] = {
                "table_status": table.get("TableStatus"),
                "primary_key": table.get("KeySchema"),
                "global_secondary_indexes": active_indexes,
                "required_indexes_active": not missing,
            }
            if table.get("TableStatus") != "ACTIVE" or missing:
                result["errors"].append(f"{table_name} is not fully ACTIVE; missing/inactive indexes: {missing}")
        except ClientError as exc:
            result["errors"].append(f"{table_name}: {exc.response.get('Error', {}).get('Code', 'AWS error')}")
    if topic_arn:
        try:
            topic = sns.get_topic_attributes(TopicArn=topic_arn)
            subscriptions = sns.list_subscriptions_by_topic(TopicArn=topic_arn).get("Subscriptions", [])
            confirmed = [s.get("Endpoint") for s in subscriptions if s.get("SubscriptionArn") != "PendingConfirmation"]
            pending = [s.get("Endpoint") for s in subscriptions if s.get("SubscriptionArn") == "PendingConfirmation"]
            expected_email = os.getenv("SNS_EMAIL", "").strip().lower()
            confirmed_expected = any(str(endpoint).lower() == expected_email for endpoint in confirmed) if expected_email else False
            pending_expected = any(str(endpoint).lower() == expected_email for endpoint in pending) if expected_email else False
            result["sns_topic"] = {
                "topic_arn": topic_arn,
                "confirmed_subscriptions": confirmed,
                "pending_email_confirmations": pending,
                "expected_email_confirmed": confirmed_expected,
                "exists": bool(topic.get("Attributes", {}).get("TopicArn")),
            }
            if not expected_email:
                result["errors"].append("SNS_EMAIL is not set; no recipient email subscription can be verified.")
            elif not confirmed_expected:
                result["errors"].append("SNS email subscription is not confirmed for SNS_EMAIL." + (" Check the inbox for the confirmation link." if pending_expected else " Verify the address and provision the subscription."))
        except ClientError as exc:
            result["errors"].append(f"SNS topic: {exc.response.get('Error', {}).get('Code', 'AWS error')}")
    else:
        result["errors"].append("SNS_TOPIC_ARN is not set; SNS topic could not be verified.")
    print(json.dumps(result, indent=2))
    return 1 if result["errors"] else 0


if __name__ == "__main__":
    raise SystemExit(main())
