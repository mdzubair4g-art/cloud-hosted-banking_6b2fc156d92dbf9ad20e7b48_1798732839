import contextlib
import io
import json
import sys
import unittest
from unittest.mock import patch

sys.path.insert(0, "scripts")
import check_troven_access as check


class FakeClient:
    def __init__(self, service):
        self.service = service

    def get_caller_identity(self):
        return {"Account": "123456789012", "Arn": "arn:aws:sts::123456789012:assumed-role/lab/session", "UserId": "AIDATEST"}

    def describe_availability_zones(self, **kwargs):
        return {"AvailabilityZones": [{"ZoneName": "us-east-1a"}, {"ZoneName": "us-east-1b"}]}

    def list_tables(self, **kwargs):
        return {"TableNames": ["CloudBankUsers"]}

    def get_account_summary(self):
        return {"SummaryMap": {"Users": 1}}

    def list_topics(self):
        return {"Topics": [{"TopicArn": "arn:aws:sns:us-east-1:123456789012:CloudBankBankingAlerts"}]}


class FakeSession:
    def __init__(self, region_name):
        self.region_name = region_name

    def client(self, service, region_name=None):
        return FakeClient(service)


class AccessCheckTests(unittest.TestCase):
    def test_all_read_only_checks_pass_with_mocked_clients(self):
        output = io.StringIO()
        with patch.object(check.boto3, "Session", FakeSession), \
             patch.object(sys, "argv", ["check_troven_access.py", "--region", "us-east-1"]), \
             contextlib.redirect_stdout(output):
            status = check.main()
        report = json.loads(output.getvalue())
        self.assertEqual(status, 0)
        self.assertEqual(report["summary"], {"passed": 5, "failed": 0, "total": 5})
        self.assertIn("READ_ONLY", report["operation_mode"])
        identity = report["checks"][0]
        self.assertEqual(identity["account_id_masked"], "********9012")
        self.assertIn("********9012", identity["caller_arn_masked"])
        self.assertNotIn("123456789012", json.dumps(identity))

    def test_account_id_masking_handles_short_and_missing_values(self):
        self.assertEqual(check.mask_account_id("123456789012"), "********9012")
        self.assertEqual(check.mask_account_id("123"), "********")
        self.assertIsNone(check.mask_account_id(None))

    def test_region_is_required(self):
        output = io.StringIO()
        with patch.dict("os.environ", {"AWS_REGION": "", "AWS_DEFAULT_REGION": ""}), \
             patch.object(sys, "argv", ["check_troven_access.py"]), \
             contextlib.redirect_stderr(output):
            status = check.main()
        self.assertEqual(status, 2)
        self.assertIn("Set --region", output.getvalue())


if __name__ == "__main__":
    unittest.main()
