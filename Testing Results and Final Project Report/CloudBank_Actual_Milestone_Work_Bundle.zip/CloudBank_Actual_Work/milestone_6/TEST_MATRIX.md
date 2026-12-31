# Milestone 6 actual validation matrix

| Area | Included automated coverage | Additional live evidence required |
|---|---|---|
| Registration/authentication | user creation, password hashing flow, login/logout, CSRF, session-gated pages | browser run against deployed URL; verify no test/demo credentials remain |
| Banking transactions | deposit, withdrawal, insufficient funds, atomic transfer, history scoping | execute demo transactions in the deployed test environment and reconcile balances/ledger |
| DynamoDB | item mapping, GSI query, no password material in user items, provisioner create/update behavior | live table/index state and live put/query evidence from the assigned AWS account |
| SNS | message payload, one normal event, threshold alert | confirmed subscription and received email evidence |
| IAM | policy/template syntax and expected least-privilege resource scope | EC2 instance profile attachment and successful role-based AWS API access |
| EC2/application | deployment script syntax, Gunicorn/systemd/Nginx files, health endpoint | real instance ID, public URL, process status, security-group review, `/health` response |
| Final delivery | repository/source package and this validation runner | final report, repository URL, and actual demonstration video |

The validation runner records command output. It does not turn a skipped test or missing AWS credential into a pass. For live tests, use a dedicated demo environment with synthetic data only; never transact real money.
