# CloudBank Milestone 3 - DynamoDB and SNS

This package extends the Milestone 1 Flask banking application with the Milestone 3 AWS integration.

## Included

- `services/aws_banking.py`: `boto3` DynamoDB/SNS service adapter.
- `scripts/provision_aws.py`: idempotent DynamoDB table/GSI and SNS topic provisioning.
- `scripts/sync_sqlite_to_dynamodb.py`: optional one-time local-ledger synchronization.
- `tests/test_aws_banking.py`: isolated unit tests with fake AWS clients.
- `docs/MILESTONE_3.md`: implementation, data model, setup, IAM, and verification report.
- `.env.example`: configuration names; no AWS credentials are included.

## Quick setup

1. Read `docs/MILESTONE_3.md` completely.
2. Use the AWS region and temporary access assigned in Troven Labs. Do not use personal/root AWS credentials for this lab task.
3. Install: `pip install -r requirements.txt`
4. Set `AWS_REGION`, optional `SNS_EMAIL`, and the table/topic names in a local `.env` (never commit `.env`).
5. Provision: `python scripts/provision_aws.py`
6. Add the printed topic ARN to `SNS_TOPIC_ARN` and set `AWS_INTEGRATION_ENABLED=1`.
7. Run the app: `python app.py`
8. Confirm SNS email subscription and verify all table/index states in the AWS console.

For a pre-existing SQLite demo database, run `python scripts/sync_sqlite_to_dynamodb.py` after setting `DATABASE_PATH`.

## Local unit tests

Run `python -m unittest tests.test_aws_banking -v`. These use fake clients and do not access AWS. Live resource creation and notification delivery still require the assigned Troven Labs account.

Do not publish access keys, secret keys, session tokens, passwords, or `.env` files.
