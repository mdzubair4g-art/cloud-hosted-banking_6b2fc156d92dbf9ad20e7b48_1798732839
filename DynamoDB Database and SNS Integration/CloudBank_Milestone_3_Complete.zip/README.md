# CloudBank - Banking Data Analytics and Reporting System

This is the integrated Flask demonstration application for the Skill Wallet CloudBank project. It contains the Milestone 1 banking interface and Milestone 3 AWS data/notification integration. It is an educational project, not a production banking system.

## Milestone 1 application

The Flask interface includes registration, login, session-based access, account management, deposits, withdrawals, transfers, transaction history, and a basic analytics dashboard. The local SQLite ledger maintains the prototype account balance and transaction workflow.

## Milestone 3 AWS integration

- `services/aws_banking.py` writes user profiles and transaction ledger rows to DynamoDB, reads transaction history through a GSI, and publishes SNS events.
- `scripts/provision_aws.py` provisions `CloudBankUsers` and `CloudBankTransactions`, the `EmailIndex`, `AccountHistoryIndex`, and `ReferenceIndex` GSIs, and the `CloudBankBankingAlerts` SNS topic.
- `scripts/sync_sqlite_to_dynamodb.py` copies existing local demo records into DynamoDB without replaying SNS messages.
- `scripts/verify_aws_resources.py` checks table/index state, SNS topic state, and confirms that the configured email subscription is active.
- `policies/cloudbank-runtime-policy.example.json` shows the minimum runtime permissions. Replace the region/account placeholders before using it.
- `docs/MILESTONE_3.md` contains the data model, notification behavior, setup sequence, permissions, and verification boundaries.

## Local run

1. Create a virtual environment and install: `pip install -r requirements.txt`.
2. Copy `.env.example` to `.env` and set a strong `SECRET_KEY`.
3. Run `python app.py` and open `http://127.0.0.1:5000`.

AWS integration is disabled by default. The local application runs without AWS. The banking operations are simulated and do not move real money.

## Enable Milestone 3 in Troven Labs

Use only the temporary AWS credentials and exact region assigned in Troven Labs. Configure the credentials through the lab-provided mechanism or boto3's standard credential chain; do not place access keys in source code.

1. Set `AWS_REGION`, table names, `SNS_TOPIC_NAME`, and `SNS_EMAIL` in `.env`.
2. Run `python scripts/provision_aws.py`.
3. Copy the printed `TopicArn` into `SNS_TOPIC_ARN` in `.env`.
4. Confirm the SNS email subscription from the confirmation message.
5. Set `AWS_INTEGRATION_ENABLED=1` and run the app.
6. Run `python scripts/verify_aws_resources.py` to verify active tables, GSIs, SNS topic, and confirmed email subscription.

If using a pre-existing local SQLite database, set `DATABASE_PATH` and run `python scripts/sync_sqlite_to_dynamodb.py` once after provisioning.

## Tests

Run the AWS integration/provisioning tests with:

```bash
python -m unittest discover -s tests -p 'test_aws_banking.py' -v
python -m unittest discover -s tests -p 'test_provision_aws.py' -v
```

These tests use fake AWS clients. They do not create cloud resources or prove that an AWS account has the necessary permissions. Live provisioning and SNS delivery must be tested in the assigned Troven Labs account.

## Security notes

Never commit `.env`, AWS access keys, secret keys, session tokens, database files, or real user credentials. User password hashes are not copied to DynamoDB. SNS alerts mask account numbers to the last four digits. The sample suspicious-transaction rule is a configurable threshold demonstration, not a certified fraud-detection system.
