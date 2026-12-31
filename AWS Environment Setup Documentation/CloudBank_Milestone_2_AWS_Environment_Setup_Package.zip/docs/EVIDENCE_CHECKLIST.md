# Milestone 2 - evidence checklist and execution record

Complete this sheet only after opening the assigned Troven Labs environment. Do not fill in guessed values.

## Account and region record

- Date/time of verification: ______________________________________
- Troven Labs project/lab name (if displayed): ______________________
- AWS region shown in AWS Console: _________________________________
- AWS account identifier (masked, e.g. last four digits only): _______
- AWS Console opened successfully: [ ] Yes  [ ] No
- Temporary access method supplied by Troven Labs: __________________
- Programmatic AWS credential access available: [ ] Yes  [ ] No  [ ] Not supplied

## Service visibility record

| Service | Console page opened? | Access/result | Notes / evidence filename |
|---|---|---|---|
| Amazon EC2 | [ ] Yes [ ] No | __________________ | __________________ |
| Amazon DynamoDB | [ ] Yes [ ] No | __________________ | __________________ |
| AWS IAM | [ ] Yes [ ] No | __________________ | __________________ |
| Amazon SNS | [ ] Yes [ ] No | __________________ | __________________ |

## Required screenshots

1. `01-aws-console-account-region.png` - AWS Console home or header showing signed-in account context and region. Mask the account ID except for the final four digits if needed.
2. `02-ec2-service-access.png` - EC2 console opened in the same region. Do not launch an instance.
3. `03-dynamodb-service-access.png` - DynamoDB console opened. Do not create tables.
4. `04-iam-service-access.png` - IAM console opened or a clear access restriction shown. Do not create or edit roles/policies.
5. `05-sns-service-access.png` - SNS console opened. Do not create a topic or subscription.
6. `06-milestone2-preflight-report.png` or `milestone2_preflight_report.txt` - output from the read-only script, if programmatic credentials are supplied by Troven Labs.

## Security checks before upload

- [ ] No access key ID or secret access key appears in screenshots or files.
- [ ] No AWS session token, password, MFA code, QR code, or credential download is included.
- [ ] No credentials have been added to `.env`, source code, GitHub, or this ZIP.
- [ ] Account ID is masked unless the mentor explicitly requires it.
- [ ] The preflight report has been reviewed for sensitive identifiers.

## Completion status

Milestone 2 documentation and the read-only checker are prepared in this package. The environment-specific evidence above remains **pending until it is captured from the assigned Troven Labs account**. Do not mark AWS account verification as passed without actual console evidence.
