#!/usr/bin/env python3
"""Read-only preflight for the Skill Wallet CloudBank Milestone 2 AWS lab.

The script never creates, changes, or deletes AWS resources. It uses the
standard boto3 credential chain so temporary Troven Labs credentials are not
written into this project or printed to the terminal.
"""
from __future__ import annotations

import argparse
import json
import os
import sys
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Callable

import boto3
from botocore.exceptions import BotoCoreError, ClientError, NoCredentialsError, PartialCredentialsError


def mask_account_id(value: str | None) -> str | None:
    """Return only the last four digits of an AWS account identifier."""
    if not value:
        return None
    digits = str(value)
    return f"********{digits[-4:]}" if len(digits) >= 4 else "********"


def mask_arn_account(arn: str | None) -> str | None:
    """Mask the 12-digit account component in an ARN, if present."""
    if not arn:
        return None
    parts = str(arn).split(":")
    if len(parts) > 4 and parts[4].isdigit() and len(parts[4]) == 12:
        parts[4] = mask_account_id(parts[4]) or "********"
    return ":".join(parts)


def error_summary(exc: Exception) -> dict[str, str]:
    if isinstance(exc, ClientError):
        error = exc.response.get("Error", {})
        return {
            "status": "FAILED",
            "error_code": str(error.get("Code", "AWSClientError")),
            "message": str(error.get("Message", "AWS API request failed")),
        }
    if isinstance(exc, (NoCredentialsError, PartialCredentialsError)):
        return {
            "status": "FAILED",
            "error_code": type(exc).__name__,
            "message": "No usable AWS credentials found. Start the Troven Labs environment and use its assigned temporary credentials mechanism.",
        }
    if isinstance(exc, BotoCoreError):
        return {"status": "FAILED", "error_code": type(exc).__name__, "message": str(exc)}
    return {"status": "FAILED", "error_code": type(exc).__name__, "message": str(exc)}


def run_check(label: str, action: Callable[[], dict[str, Any]]) -> dict[str, Any]:
    try:
        return {"check": label, **action(), "status": "PASSED"}
    except Exception as exc:  # Report each service result without hiding other checks.
        return {"check": label, **error_summary(exc)}


def main() -> int:
    parser = argparse.ArgumentParser(description="Read-only AWS access checks for CloudBank Milestone 2.")
    parser.add_argument("--region", default=os.getenv("AWS_REGION") or os.getenv("AWS_DEFAULT_REGION"),
                        help="Exact region assigned by Troven Labs (or set AWS_REGION).")
    parser.add_argument("--output", help="Optional path to save the JSON report.")
    args = parser.parse_args()

    if not args.region or args.region.lower().startswith("replace"):
        print("ERROR: Set --region to the exact region shown in Troven Labs before running this check.", file=sys.stderr)
        return 2

    session = boto3.Session(region_name=args.region)
    results: list[dict[str, Any]] = []

    def identity() -> dict[str, Any]:
        data = session.client("sts", region_name=args.region).get_caller_identity()
        return {
            "account_id_masked": mask_account_id(data.get("Account")),
            "caller_arn_masked": mask_arn_account(data.get("Arn")),
            "user_id_present": bool(data.get("UserId")),
            "note": "Account identity verified by STS. The account number is masked. This does not by itself prove AWS Console sign-in works.",
        }

    def ec2_access() -> dict[str, Any]:
        data = session.client("ec2", region_name=args.region).describe_availability_zones(AllAvailabilityZones=False)
        zones = data.get("AvailabilityZones", [])
        return {"available_zone_count": len(zones), "zones": [z.get("ZoneName") for z in zones]}

    def dynamodb_access() -> dict[str, Any]:
        data = session.client("dynamodb", region_name=args.region).list_tables(Limit=100)
        return {"visible_table_names": data.get("TableNames", []), "note": "Read-only list operation."}

    def iam_access() -> dict[str, Any]:
        data = session.client("iam", region_name="us-east-1").get_account_summary()
        return {"account_summary_available": bool(data.get("SummaryMap")),
                "note": "IAM is global; the read-only account summary permission may be restricted in the lab."}

    def sns_access() -> dict[str, Any]:
        data = session.client("sns", region_name=args.region).list_topics()
        return {"visible_topic_count_first_page": len(data.get("Topics", [])),
                "note": "Read-only list operation; this check does not publish notifications or create topics."}

    results.append(run_check("AWS identity (STS)", identity))
    results.append(run_check("EC2 read access", ec2_access))
    results.append(run_check("DynamoDB read access", dynamodb_access))
    results.append(run_check("IAM read access", iam_access))
    results.append(run_check("SNS read access", sns_access))

    report = {
        "project": "CloudBank - Skill Wallet Milestone 2",
        "checked_at_utc": datetime.now(timezone.utc).isoformat(),
        "region": args.region,
        "operation_mode": "READ_ONLY - no AWS resources created, changed, or deleted",
        "checks": results,
        "summary": {
            "passed": sum(1 for r in results if r.get("status") == "PASSED"),
            "failed": sum(1 for r in results if r.get("status") != "PASSED"),
            "total": len(results),
        },
        "console_access": "MANUAL_CHECK_REQUIRED - sign in through the Troven Labs-provided AWS Console link and record evidence separately.",
    }
    rendered = json.dumps(report, indent=2)
    print(rendered)
    if args.output:
        output_path = Path(args.output)
        output_path.parent.mkdir(parents=True, exist_ok=True)
        output_path.write_text(rendered + "\n", encoding="utf-8")
        print(f"\nJSON report saved to: {output_path}")
    return 0 if report["summary"]["failed"] == 0 else 1


if __name__ == "__main__":
    raise SystemExit(main())
