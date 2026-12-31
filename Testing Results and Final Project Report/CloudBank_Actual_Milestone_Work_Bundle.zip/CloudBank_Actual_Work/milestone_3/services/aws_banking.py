"""Amazon DynamoDB and SNS integration for CloudBank Milestone 3.

This module uses the standard boto3 credential chain. It never stores AWS
access keys in source code or logs. DynamoDB writes are idempotent by using a
stable transaction identifier derived from the ledger reference and account.
"""
from __future__ import annotations

import hashlib
import json
import logging
from datetime import datetime, timezone
from decimal import Decimal
from typing import Any, Mapping

import boto3
from boto3.dynamodb.conditions import Key
from botocore.exceptions import ClientError


class AwsBankingIntegration:
    def __init__(
        self,
        *,
        region_name: str,
        users_table_name: str,
        transactions_table_name: str,
        sns_topic_arn: str,
        suspicious_threshold_paise: int = 1_000_000,
        session: boto3.Session | None = None,
        logger: logging.Logger | None = None,
    ) -> None:
        self.session = session or boto3.Session(region_name=region_name)
        self.region_name = region_name
        self.users_table_name = users_table_name
        self.transactions_table_name = transactions_table_name
        self.sns_topic_arn = sns_topic_arn
        self.suspicious_threshold_paise = int(suspicious_threshold_paise)
        self.logger = logger or logging.getLogger(__name__)
        self.dynamodb = self.session.resource("dynamodb", region_name=region_name)
        self.sns = self.session.client("sns", region_name=region_name)
        self.users_table = self.dynamodb.Table(users_table_name)
        self.transactions_table = self.dynamodb.Table(transactions_table_name)

    @staticmethod
    def _transaction_id(item: Mapping[str, Any]) -> str:
        identity = "|".join(
            str(item.get(key, ""))
            for key in ("reference", "account_id", "txn_type")
        )
        return hashlib.sha256(identity.encode("utf-8")).hexdigest()

    def put_user(self, user: Mapping[str, Any]) -> None:
        """Upsert a user profile without password or password-hash fields."""
        item = {
            "UserID": str(user["id"]),
            "Email": str(user["email"]).lower(),
            "FullName": str(user["full_name"]),
            "AccountNumber": str(user["account_number"]),
            "CreatedAt": str(user["created_at"]),
        }
        self.users_table.put_item(Item=item)

    def put_transaction(self, transaction: Mapping[str, Any]) -> bool:
        """Store one ledger entry; return False if the same entry already exists."""
        created_at = str(transaction["created_at"])
        transaction_id = self._transaction_id(transaction)
        item: dict[str, Any] = {
            "TransactionID": transaction_id,
            "AccountID": str(transaction["account_id"]),
            "SortCreatedAt": f"{created_at}#{transaction_id}",
            "Reference": str(transaction["reference"]),
            "TransactionType": str(transaction["txn_type"]),
            "AmountPaise": int(transaction["amount_paise"]),
            "Description": str(transaction.get("description", "")),
            "InitiatedBy": str(transaction.get("initiated_by", "")),
            "CreatedAt": created_at,
            "AccountNumber": str(transaction.get("account_number", "")),
            "CounterpartyAccountID": str(transaction.get("counterparty_account_id") or ""),
            "CounterpartyAccountNumber": str(transaction.get("counterparty_number") or ""),
        }
        try:
            self.transactions_table.put_item(
                Item=item,
                ConditionExpression="attribute_not_exists(TransactionID)",
            )
            return True
        except ClientError as exc:
            code = exc.response.get("Error", {}).get("Code")
            if code == "ConditionalCheckFailedException":
                return False
            raise

    def query_account_transactions(self, account_id: str | int, limit: int = 100) -> list[dict[str, Any]]:
        """Read a user's account ledger from the AccountHistoryIndex GSI."""
        response = self.transactions_table.query(
            IndexName="AccountHistoryIndex",
            KeyConditionExpression=Key("AccountID").eq(str(account_id)),
            ScanIndexForward=False,
            Limit=max(1, min(int(limit), 500)),
        )
        output = []
        for item in response.get("Items", []):
            output.append({
                "txn_type": item.get("TransactionType", ""),
                "amount_paise": int(item.get("AmountPaise", 0)),
                "reference": item.get("Reference", ""),
                "description": item.get("Description", ""),
                "created_at": item.get("CreatedAt", ""),
                "counterparty_number": item.get("CounterpartyAccountNumber", "") or None,
                "counterparty_account_id": item.get("CounterpartyAccountID", "") or None,
                "account_id": item.get("AccountID", ""),
            })
        return output

    def query_reference(self, reference: str) -> list[dict[str, Any]]:
        response = self.transactions_table.query(
            IndexName="ReferenceIndex",
            KeyConditionExpression=Key("Reference").eq(reference),
        )
        return response.get("Items", [])

    @staticmethod
    def _inr(amount_paise: int) -> str:
        return f"{Decimal(int(amount_paise)) / Decimal(100):,.2f}"

    def publish_transaction_event(
        self,
        *,
        event_type: str,
        reference: str,
        amount_paise: int,
        account_number: str,
        counterparty_account_number: str | None = None,
    ) -> dict[str, Any]:
        """Publish a normal event and, above the configured threshold, a risk alert."""
        amount_paise = int(amount_paise)
        suspicious = amount_paise >= self.suspicious_threshold_paise
        event = {
            "event_type": event_type,
            "reference": reference,
            "amount_inr": self._inr(amount_paise),
            "account_number_last4": str(account_number)[-4:],
            "counterparty_account_number_last4": (
                str(counterparty_account_number)[-4:] if counterparty_account_number else None
            ),
            "suspicious": suspicious,
            "alert_reason": (
                f"Amount meets configured review threshold of Rs. {self._inr(self.suspicious_threshold_paise)}."
                if suspicious else None
            ),
            "created_at": datetime.now(timezone.utc).isoformat(),
        }
        normal_response = self.sns.publish(
            TopicArn=self.sns_topic_arn,
            Subject=f"CloudBank {event_type.title()} notification"[:100],
            Message=json.dumps(event, separators=(",", ":")),
        )
        suspicious_response = None
        if suspicious:
            risk_event = dict(event)
            risk_event["event_type"] = "SUSPICIOUS_TRANSACTION_REVIEW"
            risk_event["message"] = "Review this transaction according to the bank's fraud-monitoring process."
            suspicious_response = self.sns.publish(
                TopicArn=self.sns_topic_arn,
                Subject="CloudBank suspicious transaction alert",
                Message=json.dumps(risk_event, separators=(",", ":")),
            )
        return {"normal": normal_response, "suspicious": suspicious_response, "event": event}
