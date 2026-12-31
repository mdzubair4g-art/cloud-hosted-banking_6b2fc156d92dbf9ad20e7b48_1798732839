import importlib.util
from pathlib import Path
import unittest
from botocore.exceptions import ClientError, NoCredentialsError

SCRIPT = Path(__file__).resolve().parents[1] / "scripts" / "check_troven_access.py"
SPEC = importlib.util.spec_from_file_location("check_troven_access", SCRIPT)
MODULE = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(MODULE)


class PreflightHelperTests(unittest.TestCase):
    def test_masks_account_number(self):
        self.assertEqual(MODULE.masked_account("123456789012"), "********9012")

    def test_safe_arn_masks_account_segment(self):
        arn = "arn:aws:sts::123456789012:assumed-role/LabRole/session"
        self.assertEqual(
            MODULE.safe_arn(arn),
            "arn:aws:sts::********9012:assumed-role/LabRole/session",
        )

    def test_no_credentials_is_reported_without_secrets(self):
        status, detail = MODULE.classify_exception(NoCredentialsError())
        self.assertEqual(status, "FAILED")
        self.assertIn("No AWS credentials found", detail)

    def test_access_denied_is_restricted(self):
        exc = ClientError(
            {"Error": {"Code": "AccessDenied", "Message": "Denied"}},
            "ListTables",
        )
        status, detail = MODULE.classify_exception(exc)
        self.assertEqual(status, "RESTRICTED")
        self.assertIn("AccessDenied", detail)


class PreflightMainTests(unittest.TestCase):
    def test_mocked_all_services_pass_and_report_masks_account(self):
        from unittest.mock import Mock, patch
        import os
        import tempfile

        session = Mock()
        session.region_name = "ap-south-1"
        sts = Mock(); sts.get_caller_identity.return_value = {
            "Account": "123456789012",
            "Arn": "arn:aws:sts::123456789012:assumed-role/StudentLab/session",
        }
        ec2 = Mock(); ec2.describe_regions.return_value = {"Regions": []}
        dynamodb = Mock(); dynamodb.list_tables.return_value = {"TableNames": ["Demo"]}
        iam = Mock(); iam.get_account_summary.return_value = {"SummaryMap": {}}
        sns = Mock(); sns.list_topics.return_value = {"Topics": []}
        session.client.side_effect = lambda name, **kwargs: {
            "sts": sts, "ec2": ec2, "dynamodb": dynamodb, "iam": iam, "sns": sns
        }[name]

        with tempfile.TemporaryDirectory() as tmp, patch.object(MODULE.boto3, "Session", return_value=session):
            old = os.getcwd()
            try:
                os.chdir(tmp)
                result = MODULE.main()
                self.assertEqual(result, 0)
                report = Path("milestone2_preflight_report.txt").read_text(encoding="utf-8")
                self.assertIn("ap-south-1", report)
                self.assertIn("********9012", report)
                self.assertNotIn("123456789012", report)
                self.assertIn("does not create DynamoDB tables", report)
            finally:
                os.chdir(old)


if __name__ == "__main__":
    unittest.main(verbosity=2)
