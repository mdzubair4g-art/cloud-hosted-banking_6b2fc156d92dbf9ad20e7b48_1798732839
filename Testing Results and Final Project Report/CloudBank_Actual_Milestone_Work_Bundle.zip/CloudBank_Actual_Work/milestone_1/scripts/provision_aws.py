#!/usr/bin/env python3
"""Idempotently provision CloudBank Milestone 3 DynamoDB tables and SNS topic."""
from __future__ import annotations

import json
import os
import sys
import time
from typing import Any

import boto3
from botocore.exceptions import ClientError

REGION = os.getenv("AWS_REGION", "").strip()
USERS_TABLE = os.getenv("DYNAMODB_USERS_TABLE", "CloudBankUsers")
TRANSACTIONS_TABLE = os.getenv("DYNAMODB_TRANSACTIONS_TABLE", "CloudBankTransactions")
SNS_TOPIC_NAME = os.getenv("SNS_TOPIC_NAME", "CloudBankBankingAlerts")
SNS_EMAIL = os.getenv("SNS_EMAIL", "").strip()


def wait_for_table(client: Any, table_name: str) -> None:
    waiter = client.get_waiter("table_exists")
    waiter.wait(TableName=table_name)
    client.get_waiter("table_exists").wait(TableName=table_name)


def describe_or_none(client: Any, table_name: str) -> dict[str, Any] | None:
    try:
        return client.describe_table(TableName=table_name)["Table"]
    except ClientError as exc:
        if exc.response.get("Error", {}).get("Code") == "ResourceNotFoundException":
            return None
        raise


def ensure_table(client: Any, table_name: str, key_schema: list[dict[str, str]],
                 attribute_definitions: list[dict[str, str]], indexes: list[dict[str, Any]]) -> None:
    existing = describe_or_none(client, table_name)
    if existing is None:
        client.create_table(
            TableName=table_name,
            KeySchema=key_schema,
            AttributeDefinitions=attribute_definitions,
            BillingMode="PAY_PER_REQUEST",
            GlobalSecondaryIndexes=indexes,
            SSESpecification={"Enabled": True},
            Tags=[{"Key": "Project", "Value": "CloudBank"}, {"Key": "Milestone", "Value": "3"}],
        )
        wait_for_table(client, table_name)
        return

    actual_table_keys = [(x["AttributeName"], x["KeyType"]) for x in existing.get("KeySchema", [])]
    expected_table_keys = [(x["AttributeName"], x["KeyType"]) for x in key_schema]
    if actual_table_keys != expected_table_keys:
        raise RuntimeError(f"Existing table {table_name} has an incompatible primary key schema.")

    type_by_attribute = {x["AttributeName"]: x["AttributeType"] for x in attribute_definitions}
    requested_indexes = {index["IndexName"]: index for index in indexes}
    while True:
        current = client.describe_table(TableName=table_name)["Table"]
        existing_indexes = {index["IndexName"]: index for index in current.get("GlobalSecondaryIndexes", [])}
        pending = []
        index_in_progress = False
        for name, expected in requested_indexes.items():
            actual = existing_indexes.get(name)
            if actual is None:
                pending.append((name, expected))
                continue
            expected_keys = [(x["AttributeName"], x["KeyType"]) for x in expected["KeySchema"]]
            actual_keys = [(x["AttributeName"], x["KeyType"]) for x in actual["KeySchema"]]
            if expected_keys != actual_keys:
                raise RuntimeError(f"Existing index {name} on {table_name} has an incompatible key schema.")
            if actual.get("IndexStatus") != "ACTIVE":
                index_in_progress = True
                break

        if current.get("TableStatus") != "ACTIVE" or index_in_progress:
            time.sleep(2)
            continue
        if not pending:
            return

        # DynamoDB permits one GSI create/update at a time. Add a missing index,
        # wait until it becomes ACTIVE, then re-describe before adding another.
        name, expected = pending[0]
        missing_definitions = []
        for key in expected["KeySchema"]:
            attribute = key["AttributeName"]
            if attribute not in type_by_attribute:
                raise RuntimeError(f"No attribute type declared for index key {attribute}.")
            missing_definitions.append({"AttributeName": attribute, "AttributeType": type_by_attribute[attribute]})
        client.update_table(
            TableName=table_name,
            AttributeDefinitions=missing_definitions,
            GlobalSecondaryIndexUpdates=[{"Create": expected}],
        )
        while True:
            latest = client.describe_table(TableName=table_name)["Table"]
            created = next((g for g in latest.get("GlobalSecondaryIndexes", []) if g["IndexName"] == name), None)
            if created and created.get("IndexStatus") == "ACTIVE" and latest.get("TableStatus") == "ACTIVE":
                break
            time.sleep(2)


def subscribe_email(sns: Any, topic_arn: str, email: str) -> str | None:
    if not email:
        return None
    response = sns.list_subscriptions_by_topic(TopicArn=topic_arn)
    for subscription in response.get("Subscriptions", []):
        if subscription.get("Protocol") == "email" and subscription.get("Endpoint", "").lower() == email.lower():
            return subscription.get("SubscriptionArn")
    return sns.subscribe(TopicArn=topic_arn, Protocol="email", Endpoint=email).get("SubscriptionArn")


def main() -> int:
    if not REGION or REGION.lower().startswith("replace"):
        print("Set AWS_REGION to the region assigned in Troven Labs before running this script.", file=sys.stderr)
        return 2
    session = boto3.Session(region_name=REGION)
    dynamodb = session.client("dynamodb")
    sns = session.client("sns")

    ensure_table(
        dynamodb, USERS_TABLE,
        key_schema=[{"AttributeName": "UserID", "KeyType": "HASH"}],
        attribute_definitions=[{"AttributeName": "UserID", "AttributeType": "S"}, {"AttributeName": "Email", "AttributeType": "S"}],
        indexes=[{
            "IndexName": "EmailIndex",
            "KeySchema": [{"AttributeName": "Email", "KeyType": "HASH"}],
            "Projection": {"ProjectionType": "ALL"},
        }],
    )
    ensure_table(
        dynamodb, TRANSACTIONS_TABLE,
        key_schema=[{"AttributeName": "TransactionID", "KeyType": "HASH"}],
        attribute_definitions=[
            {"AttributeName": "TransactionID", "AttributeType": "S"},
            {"AttributeName": "AccountID", "AttributeType": "S"},
            {"AttributeName": "SortCreatedAt", "AttributeType": "S"},
            {"AttributeName": "Reference", "AttributeType": "S"},
        ],
        indexes=[
            {
                "IndexName": "AccountHistoryIndex",
                "KeySchema": [
                    {"AttributeName": "AccountID", "KeyType": "HASH"},
                    {"AttributeName": "SortCreatedAt", "KeyType": "RANGE"},
                ],
                "Projection": {"ProjectionType": "ALL"},
            },
            {
                "IndexName": "ReferenceIndex",
                "KeySchema": [{"AttributeName": "Reference", "KeyType": "HASH"}],
                "Projection": {"ProjectionType": "ALL"},
            },
        ],
    )
    topic = sns.create_topic(Name=SNS_TOPIC_NAME, Tags=[{"Key": "Project", "Value": "CloudBank"}, {"Key": "Milestone", "Value": "3"}])
    topic_arn = topic["TopicArn"]
    subscription_arn = subscribe_email(sns, topic_arn, SNS_EMAIL)
    print(json.dumps({
        "region": REGION,
        "users_table": USERS_TABLE,
        "transactions_table": TRANSACTIONS_TABLE,
        "users_gsi": ["EmailIndex"],
        "transactions_gsi": ["AccountHistoryIndex", "ReferenceIndex"],
        "sns_topic_arn": topic_arn,
        "email_subscription_arn": subscription_arn,
        "email_confirmation_required": bool(SNS_EMAIL),
    }, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
