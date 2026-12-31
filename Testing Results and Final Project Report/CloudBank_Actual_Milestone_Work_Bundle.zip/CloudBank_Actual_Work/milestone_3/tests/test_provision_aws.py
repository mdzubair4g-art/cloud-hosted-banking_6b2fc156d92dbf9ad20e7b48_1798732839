import unittest
from botocore.exceptions import ClientError

from scripts.provision_aws import ensure_table


class FakeWaiter:
    def wait(self, **kwargs):
        return None


class FakeDynamoClient:
    def __init__(self, existing=None):
        self.existing = existing
        self.created = None
        self.updated = []

    def describe_table(self, TableName):
        if self.existing is None:
            raise ClientError({"Error": {"Code": "ResourceNotFoundException", "Message": "missing"}}, "DescribeTable")
        return {"Table": self.existing}

    def create_table(self, **kwargs):
        self.created = kwargs
        self.existing = {
            "TableName": kwargs["TableName"],
            "KeySchema": kwargs["KeySchema"],
            "TableStatus": "ACTIVE",
            "GlobalSecondaryIndexes": [
                {"IndexName": x["IndexName"], "KeySchema": x["KeySchema"], "IndexStatus": "ACTIVE"}
                for x in kwargs["GlobalSecondaryIndexes"]
            ],
        }
        return {"TableDescription": self.existing}

    def update_table(self, **kwargs):
        self.updated.append(kwargs)
        creates = kwargs.get("GlobalSecondaryIndexUpdates", [])
        for request in creates:
            index = request.get("Create")
            if index:
                self.existing.setdefault("GlobalSecondaryIndexes", []).append({
                    "IndexName": index["IndexName"],
                    "KeySchema": index["KeySchema"],
                    "IndexStatus": "ACTIVE",
                })

    def get_waiter(self, name):
        return FakeWaiter()


class ProvisionTests(unittest.TestCase):
    def test_creates_table_with_on_demand_billing_and_encryption(self):
        client = FakeDynamoClient()
        ensure_table(
            client,
            "CloudBankUsers",
            [{"AttributeName": "UserID", "KeyType": "HASH"}],
            [{"AttributeName": "UserID", "AttributeType": "S"}, {"AttributeName": "Email", "AttributeType": "S"}],
            [{"IndexName": "EmailIndex", "KeySchema": [{"AttributeName": "Email", "KeyType": "HASH"}], "Projection": {"ProjectionType": "ALL"}}],
        )
        self.assertEqual(client.created["BillingMode"], "PAY_PER_REQUEST")
        self.assertTrue(client.created["SSESpecification"]["Enabled"])
        self.assertEqual(client.created["GlobalSecondaryIndexes"][0]["IndexName"], "EmailIndex")

    def test_adds_missing_gsi_to_existing_active_table(self):
        client = FakeDynamoClient(existing={
            "TableName": "CloudBankUsers",
            "KeySchema": [{"AttributeName": "UserID", "KeyType": "HASH"}],
            "TableStatus": "ACTIVE",
            "GlobalSecondaryIndexes": [],
        })
        ensure_table(
            client,
            "CloudBankUsers",
            [{"AttributeName": "UserID", "KeyType": "HASH"}],
            [{"AttributeName": "UserID", "AttributeType": "S"}, {"AttributeName": "Email", "AttributeType": "S"}],
            [{"IndexName": "EmailIndex", "KeySchema": [{"AttributeName": "Email", "KeyType": "HASH"}], "Projection": {"ProjectionType": "ALL"}}],
        )
        self.assertEqual(len(client.updated), 1)
        self.assertEqual(client.updated[0]["AttributeDefinitions"], [{"AttributeName": "Email", "AttributeType": "S"}])
        self.assertEqual(client.existing["GlobalSecondaryIndexes"][0]["IndexName"], "EmailIndex")

    def test_rejects_existing_table_with_wrong_primary_key(self):
        client = FakeDynamoClient(existing={
            "TableName": "CloudBankUsers",
            "KeySchema": [{"AttributeName": "Email", "KeyType": "HASH"}],
            "TableStatus": "ACTIVE",
            "GlobalSecondaryIndexes": [],
        })
        with self.assertRaisesRegex(RuntimeError, "incompatible primary key"):
            ensure_table(
                client,
                "CloudBankUsers",
                [{"AttributeName": "UserID", "KeyType": "HASH"}],
                [{"AttributeName": "UserID", "AttributeType": "S"}, {"AttributeName": "Email", "AttributeType": "S"}],
                [],
            )


if __name__ == "__main__":
    unittest.main(verbosity=2)
