"""Read-only AWS environment preflight for CloudBank Milestone 2.

Run this only after the assigned Troven Labs environment has supplied a valid
AWS credential method and the AWS region has been identified. The script does
not create, update, or delete AWS resources and never prints credential values.
"""
from __future__ import annotations

from datetime import datetime, timezone
from pathlib import Path
import os
import sys
from typing import Any

try:
    import boto3
    from botocore.exceptions import BotoCoreError, ClientError, NoCredentialsError, NoRegionError
except ImportError:  # Provide a clear setup error before touching AWS.
    print("boto3 is not installed. Run: python -m pip install -r requirements.txt")
    raise SystemExit(2)


def masked_account(account: str | None) -> str:
    if not account:
        return "Not returned"
    return f"********{account[-4:]}" if len(account) >= 4 else "Masked"


def safe_arn(arn: str | None) -> str:
    if not arn:
        return "Not returned"
    parts = arn.split(":")
    if len(parts) > 4 and parts[4]:
        parts[4] = masked_account(parts[4])
    return ":".join(parts)


def classify_exception(exc: Exception) -> tuple[str, str]:
    """Return a safe status/detail; never include credential material."""
    if isinstance(exc, NoCredentialsError):
        return "FAILED", "No AWS credentials found in the configured credential chain."
    if isinstance(exc, NoRegionError):
        return "FAILED", "No AWS region configured; use the region shown in Troven Labs."
    if isinstance(exc, ClientError):
        error = exc.response.get("Error", {})
        code = str(error.get("Code", "AWSClientError"))
        message = str(error.get("Message", "Request rejected by AWS"))
        if code in {"AccessDenied", "AccessDeniedException", "UnauthorizedOperation", "UnrecognizedClientException"}:
            return "RESTRICTED", f"AWS denied this read-only check ({code}). Confirm the lab permissions."
        return "ERROR", f"AWS returned {code}: {message[:180]}"
    if isinstance(exc, BotoCoreError):
        return "ERROR", f"AWS SDK/network error: {type(exc).__name__}. Check network and lab session."
    return "ERROR", f"Unexpected check error: {type(exc).__name__}."


def run_check(name: str, operation, results: list[dict[str, str]], success_detail: str | None = None) -> Any:
    try:
        value = operation()
        results.append({"service": name, "status": "PASS", "detail": success_detail or "Read-only request succeeded."})
        return value
    except Exception as exc:  # AWS SDK exceptions vary by service; record safely.
        status, detail = classify_exception(exc)
        results.append({"service": name, "status": status, "detail": detail})
        return None


def main() -> int:
    print("CloudBank - Milestone 2 AWS Environment Preflight")
    print("Read-only checks only. No AWS resources will be created or changed.\n")

    session = boto3.Session()
    region = session.region_name or os.getenv("AWS_DEFAULT_REGION") or os.getenv("AWS_REGION")
    results: list[dict[str, str]] = []
    account_label = "Not verified"
    arn_label = "Not verified"

    if not region:
        results.append({
            "service": "AWS region",
            "status": "FAILED",
            "detail": "AWS_DEFAULT_REGION/AWS_REGION is not set. Record the region displayed in Troven Labs and set it locally.",
        })
        print("[FAILED] AWS region: set AWS_DEFAULT_REGION to the region displayed in Troven Labs.")
    else:
        results.append({"service": "AWS region", "status": "PASS", "detail": region})
        print(f"[PASS] AWS region: {region}")

    if not region:
        print("\nAWS identity and service checks were skipped because the region is unknown.")
    else:
        sts = session.client("sts", region_name=region)
        identity = run_check("AWS account identity (STS)", sts.get_caller_identity, results)
        if identity:
            account_label = masked_account(identity.get("Account"))
            arn_label = safe_arn(identity.get("Arn"))
            results[-1]["detail"] = f"Caller identity verified. Account: {account_label}; ARN: {arn_label}"
            print(f"[PASS] AWS identity: account {account_label}; caller {arn_label}")
        else:
            print(f"[{results[-1]['status']}] AWS identity: {results[-1]['detail']}")

        # EC2: DescribeRegions is a read-only API and checks EC2 service visibility.
        ec2 = session.client("ec2", region_name=region)
        regions = run_check(
            "Amazon EC2 visibility",
            lambda: ec2.describe_regions(AllRegions=False),
            results,
            "EC2 read-only region discovery succeeded; no instance was created.",
        )
        print(f"[{results[-1]['status']}] Amazon EC2: {results[-1]['detail']}")

        # DynamoDB: ListTables is read-only; an empty list is still a successful access check.
        dynamodb = session.client("dynamodb", region_name=region)
        tables = run_check(
            "Amazon DynamoDB visibility",
            lambda: dynamodb.list_tables(Limit=100),
            results,
        )
        if tables is not None:
            names = tables.get("TableNames", [])
            detail = f"DynamoDB read-only access succeeded. Tables visible: {len(names)}."
            if names:
                detail += " Names: " + ", ".join(names[:20])
            else:
                detail += " No tables were listed; this check did not create any."
            results[-1]["detail"] = detail
        print(f"[{results[-1]['status']}] Amazon DynamoDB: {results[-1]['detail']}")

        # IAM is global. GetAccountSummary is read-only; a denied request is recorded, not worked around.
        iam = session.client("iam", region_name="us-east-1")
        summary = run_check(
            "AWS Identity and Access Management (IAM) visibility",
            iam.get_account_summary,
            results,
        )
        if summary is not None:
            results[-1]["detail"] = "IAM read-only account summary succeeded. No roles or policies were changed."
        print(f"[{results[-1]['status']}] IAM: {results[-1]['detail']}")

        # SNS: ListTopics is read-only; do not publish or create a topic in Milestone 2.
        sns = session.client("sns", region_name=region)
        topics = run_check(
            "Amazon SNS visibility",
            sns.list_topics,
            results,
        )
        if topics is not None:
            count = len(topics.get("Topics", []))
            results[-1]["detail"] = f"SNS read-only access succeeded. Topics visible on first page: {count}. No topic was created."
        print(f"[{results[-1]['status']}] Amazon SNS: {results[-1]['detail']}")

    generated = datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M:%S UTC")
    report_lines = [
        "CLOUDBANK - MILESTONE 2 AWS PREFLIGHT REPORT",
        f"Generated: {generated}",
        f"Region: {region or 'NOT SET - obtain from Troven Labs'}",
        f"Account: {account_label}",
        f"Caller ARN: {arn_label}",
        "",
        "CHECK RESULTS",
    ]
    for item in results:
        report_lines.append(f"[{item['status']}] {item['service']}: {item['detail']}")
    report_lines += [
        "",
        "SCOPE NOTE",
        "This report contains read-only checks only. It does not create DynamoDB tables or SNS topics,",
        "configure IAM permissions, launch EC2 instances, or deploy the application. Those tasks belong",
        "to later milestones in the supplied SkillWallet project brief.",
        "Credential values, secret keys, and session tokens are never written to this report.",
    ]
    report_path = Path("milestone2_preflight_report.txt")
    report_path.write_text("\n".join(report_lines) + "\n", encoding="utf-8")
    print(f"\nReport saved to: {report_path.resolve()}")

    required = {"AWS region", "AWS account identity (STS)"}
    by_name = {item["service"]: item for item in results}
    if any(name not in by_name or by_name[name]["status"] != "PASS" for name in required):
        return 2
    if any(item["status"] != "PASS" for item in results):
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
