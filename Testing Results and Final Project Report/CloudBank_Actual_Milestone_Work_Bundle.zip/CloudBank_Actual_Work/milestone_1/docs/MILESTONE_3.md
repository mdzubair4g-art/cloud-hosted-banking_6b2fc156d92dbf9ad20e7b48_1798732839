# Milestone 3 - DynamoDB Database Creation and SNS Integration

## Scope taken from the Skill Wallet project brief

Milestone 3 asks the project to create the banking database with Amazon DynamoDB, connect it to the Flask application through `boto3`, and configure Amazon SNS notifications for important banking events and suspicious transaction alerts.

The listed deliverable is two configured DynamoDB tables named **Users** and **Transactions**, their required primary keys and Global Secondary Indexes (GSIs), `boto3` database integration, and an SNS topic for banking alerts and email notifications. This implementation addresses those requirements in code and setup automation.

## Architecture

- Flask remains the application interface and business workflow.
- `services/aws_banking.py` is the `boto3` adapter for DynamoDB and SNS.
- `Users` stores non-secret user profile and account lookup data. Passwords and password hashes are deliberately excluded.
- `Transactions` stores one item per account-side ledger entry. A transfer creates separate outgoing and incoming entries sharing one reference.
- The `AccountHistoryIndex` GSI supports descending transaction history for an account.
- The `ReferenceIndex` GSI supports retrieving all ledger entries for a transaction reference.
- The `EmailIndex` GSI supports user lookup by normalized email.
- SNS publishes ordinary event notifications. Amounts at or above the configurable review threshold also generate a separate suspicious-transaction review alert.

## DynamoDB data model

### Users table

| Attribute | Purpose |
|---|---|
| `UserID` (String, partition key) | Stable user ID from the application |
| `Email` (String) | Normalized email address; `EmailIndex` partition key |
| `FullName` | Display name |
| `AccountNumber` | Account lookup field |
| `CreatedAt` | UTC creation timestamp |

`EmailIndex` uses `Email` as its partition key and projects all attributes.

### Transactions table

| Attribute | Purpose |
|---|---|
| `TransactionID` (String, partition key) | Deterministic ID for an account-side ledger record |
| `AccountID` (String) | Account identifier; `AccountHistoryIndex` partition key |
| `SortCreatedAt` (String) | UTC timestamp plus transaction ID; GSI sort key |
| `Reference` (String) | Shared business transaction reference; `ReferenceIndex` partition key |
| `TransactionType` | `DEPOSIT`, `WITHDRAWAL`, `TRANSFER_IN`, or `TRANSFER_OUT` |
| `AmountPaise` (Number) | Amount stored as integer paise |
| `Description`, `InitiatedBy`, `CreatedAt` | Audit/display fields |
| `AccountNumber`, `CounterpartyAccountID`, `CounterpartyAccountNumber` | Non-secret account references; email alerts mask account numbers |

`AccountHistoryIndex` uses `AccountID` (partition key) and `SortCreatedAt` (sort key). `ReferenceIndex` uses `Reference` as its partition key. Both project all attributes.

## SNS event behavior

The application attempts a DynamoDB write for each committed ledger item, then publishes one SNS notification for the business event. A transfer writes both account-side ledger entries but publishes one transfer event. If the amount is equal to or greater than `SUSPICIOUS_TRANSACTION_THRESHOLD_PAISE`, a second message is published with event type `SUSPICIOUS_TRANSACTION_REVIEW`.

The default threshold is 1,000,000 paise (Rs. 10,000). This is a configurable demonstration rule, not a certified fraud-detection model. The SNS message includes a transaction reference, amount, event type, and only the last four digits of account numbers.

For email notifications, the provisioning script can subscribe an address supplied in `SNS_EMAIL`. Amazon SNS sends a confirmation email; the recipient must confirm the subscription before email delivery begins.

## Setup in the assigned Troven Labs environment

1. Open the AWS console through the Troven Labs environment and use only the temporary credentials and assigned region supplied there.
2. In the project folder, copy `.env.example` to `.env` and set `AWS_REGION`, table names, SNS topic name, and `SNS_EMAIL` if email alerts are required.
3. Configure the temporary credentials through the lab-provided method or the normal AWS profile/environment credential chain. Do not put credentials in source files or commit a `.env` file.
4. Install dependencies with `pip install -r requirements.txt`.
5. Run `python scripts/provision_aws.py`. The script creates the tables and GSIs (or checks/adds missing GSIs to compatible existing tables), enables server-side encryption, creates the SNS topic, and optionally starts email subscription.
6. Copy the printed topic ARN to `SNS_TOPIC_ARN` in `.env`.
7. Set `AWS_INTEGRATION_ENABLED=1` and run the Flask app. New users are synchronized to `Users`; committed deposit, withdrawal, and transfer ledger records are mirrored to `Transactions`; event notifications are published to SNS.
8. For existing local records, set `DATABASE_PATH` and run `python scripts/sync_sqlite_to_dynamodb.py`. This copies users and transaction rows without replaying notifications.
9. Confirm the SNS email subscription from the confirmation message. Verify the table status and all three GSIs in the AWS console.

## Required IAM permissions

Use a least-privilege role/user scoped to the two project tables, their indexes, and the project SNS topic. The workload needs DynamoDB `PutItem` on both tables, `Query` on `Transactions` and its indexes, plus SNS `Publish` to the topic. The provisioning identity additionally needs table description/creation/update and SNS topic creation/subscription/list permissions. Avoid administrator-wide permissions for the application runtime.

## Testing and verification boundaries

The automated unit tests use fake AWS service clients to verify item mapping, account-history query parameters, SNS message content, amount-threshold alerts, and exclusion of password hashes. They do not create billable AWS resources and do not prove that the assigned Troven Labs account has permissions or that an email recipient confirmed a subscription.

Actual AWS provisioning, live DynamoDB writes/queries, SNS delivery, and email confirmation must be run and captured in the assigned Troven Labs account. The local build is therefore marked **implementation prepared; live AWS verification pending** until those steps have been performed.

## Known system boundary

The Milestone 1 prototype maintains the operational account balance and transactional update in its SQLite ledger. Milestone 3 mirrors committed user and ledger records to DynamoDB and reads transaction history from DynamoDB when AWS integration is enabled. The code logs synchronization failures and falls back to the local history page; it is an educational milestone integration, not a production-grade banking ledger with distributed transactions or guaranteed outbox replay.
