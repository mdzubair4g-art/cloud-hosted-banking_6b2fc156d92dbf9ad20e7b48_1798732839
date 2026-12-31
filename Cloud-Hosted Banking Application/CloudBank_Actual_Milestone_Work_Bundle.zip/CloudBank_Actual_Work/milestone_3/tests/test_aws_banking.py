import json
import unittest

from services.aws_banking import AwsBankingIntegration


class FakeTable:
    def __init__(self):
        self.items = []
        self.last_query = None

    def put_item(self, **kwargs):
        self.items.append(kwargs)
        return {"ResponseMetadata": {"HTTPStatusCode": 200}}

    def query(self, **kwargs):
        self.last_query = kwargs
        return {"Items": [{
            "TransactionType": "DEPOSIT",
            "AmountPaise": 12500,
            "Reference": "CB-REF",
            "Description": "Deposit",
            "CreatedAt": "2026-12-31T10:00:00Z",
            "AccountID": "17",
            "CounterpartyAccountNumber": "",
        }]}


class FakeDynamoDB:
    def __init__(self):
        self.tables = {"Users": FakeTable(), "Transactions": FakeTable()}

    def Table(self, name):
        return self.tables[name]


class FakeSNS:
    def __init__(self):
        self.messages = []

    def publish(self, **kwargs):
        self.messages.append(kwargs)
        return {"MessageId": f"msg-{len(self.messages)}"}


class FakeSession:
    def __init__(self):
        self.ddb = FakeDynamoDB()
        self.sns = FakeSNS()

    def resource(self, name, **kwargs):
        assert name == "dynamodb"
        return self.ddb

    def client(self, name, **kwargs):
        assert name == "sns"
        return self.sns


class AwsBankingTests(unittest.TestCase):
    def setUp(self):
        self.session = FakeSession()
        self.aws = AwsBankingIntegration(
            region_name="ap-south-1",
            users_table_name="Users",
            transactions_table_name="Transactions",
            sns_topic_arn="arn:aws:sns:ap-south-1:000000000000:CloudBankAlerts",
            suspicious_threshold_paise=1_000_000,
            session=self.session,
        )

    def test_user_item_excludes_password_material(self):
        self.aws.put_user({
            "id": 7,
            "full_name": "Example User",
            "email": "USER@example.com",
            "account_number": "411234567890",
            "created_at": "2026-12-31T10:00:00Z",
            "password_hash": "must-not-be-stored",
        })
        item = self.session.ddb.tables["Users"].items[0]["Item"]
        self.assertEqual(item["UserID"], "7")
        self.assertEqual(item["Email"], "user@example.com")
        self.assertNotIn("password_hash", item)
        self.assertNotIn("PasswordHash", item)

    def test_transaction_item_has_account_history_index_keys(self):
        inserted = self.aws.put_transaction({
            "reference": "CB-123",
            "account_id": 17,
            "counterparty_account_id": None,
            "txn_type": "DEPOSIT",
            "amount_paise": 25000,
            "created_at": "2026-12-31T10:00:00Z",
            "description": "Demo deposit",
            "initiated_by": 7,
            "account_number": "411234567890",
        })
        self.assertTrue(inserted)
        call = self.session.ddb.tables["Transactions"].items[0]
        item = call["Item"]
        self.assertEqual(item["AccountID"], "17")
        self.assertTrue(item["SortCreatedAt"].startswith("2026-12-31T10:00:00Z#"))
        self.assertEqual(call["ConditionExpression"], "attribute_not_exists(TransactionID)")

    def test_account_history_uses_gsi_and_maps_template_fields(self):
        rows = self.aws.query_account_transactions(17, limit=100)
        query = self.session.ddb.tables["Transactions"].last_query
        self.assertEqual(query["IndexName"], "AccountHistoryIndex")
        self.assertFalse(query["ScanIndexForward"])
        self.assertEqual(rows[0]["txn_type"], "DEPOSIT")
        self.assertEqual(rows[0]["amount_paise"], 12500)

    def test_normal_transaction_sends_one_sns_message(self):
        result = self.aws.publish_transaction_event(
            event_type="DEPOSIT", reference="CB-1", amount_paise=25000,
            account_number="411234567890",
        )
        self.assertFalse(result["event"]["suspicious"])
        self.assertEqual(len(self.session.sns.messages), 1)
        payload = json.loads(self.session.sns.messages[0]["Message"])
        self.assertEqual(payload["account_number_last4"], "7890")
        self.assertNotIn("411234567890", self.session.sns.messages[0]["Message"])

    def test_threshold_transaction_sends_additional_risk_alert(self):
        result = self.aws.publish_transaction_event(
            event_type="WITHDRAWAL", reference="CB-2", amount_paise=1_000_000,
            account_number="411234567890",
        )
        self.assertTrue(result["event"]["suspicious"])
        self.assertEqual(len(self.session.sns.messages), 2)
        self.assertEqual(self.session.sns.messages[1]["Subject"], "CloudBank suspicious transaction alert")
        risk = json.loads(self.session.sns.messages[1]["Message"])
        self.assertEqual(risk["event_type"], "SUSPICIOUS_TRANSACTION_REVIEW")


if __name__ == "__main__":
    unittest.main(verbosity=2)
