# CloudBank - Milestone 2: AWS Environment Setup

This folder contains the Milestone 2 documentation and a **read-only** AWS preflight helper. It follows the supplied SkillWallet PDF and is intentionally separate from Milestones 1 and 3.

## What the supplied PDF requires

Milestone 2 (Week 1) asks the project member to prepare the AWS environment using the temporary credentials and services made available through Troven Labs, verify AWS Console access, and identify the resources required for application deployment.

The Milestone 2 deliverable asks for documentation and evidence of the Troven Labs environment, including the AWS region, account access, and required service configuration for EC2, DynamoDB, IAM, and SNS.

## Important scope boundary

This milestone documents and verifies access; it does **not** provision later-milestone resources. The PDF assigns DynamoDB table creation and SNS integration to Milestone 3, and IAM permission configuration plus EC2 instance setup to Milestone 4. Do not claim those resources are created in this Milestone 2 submission.

## Steps to complete using your assigned Troven Labs account

1. Open the Troven Labs project/lab access provided by your institution or project mentor.
2. Start the assigned AWS environment using the exact temporary-access method shown in Troven Labs. This package does not assume a console URL, account number, region, credential type, or session duration because the PDF does not specify them.
3. Open AWS Console through Troven Labs. Confirm that the console opens and note the displayed AWS region.
4. Record the account identity in the evidence sheet. A masked account identifier is sufficient for the submission unless your mentor explicitly requests more.
5. Open the EC2, DynamoDB, IAM, and SNS console pages in the same lab account. Record whether each service is visible and whether access is restricted. Do not create or change resources for this milestone.
6. If Troven Labs supplies programmatic temporary credentials or a supported credential profile, configure the local AWS SDK credential chain using the lab's own instructions. Never paste credentials into this project, screenshots, chat, or GitHub.
7. In Windows PowerShell, set the region to the exact region shown in the console:

   ```powershell
   $env:AWS_DEFAULT_REGION = "<region-shown-in-Troven-Labs>"
   ```

8. Install the preflight dependency and run the read-only checker:

   ```powershell
   python -m pip install -r requirements.txt
   python scripts/check_troven_access.py
   ```

9. The script saves `milestone2_preflight_report.txt` in the current working directory. Review it and add it to your evidence bundle after checking that it contains no unintended identifying information. The local helper tests can be run with `python -m unittest discover -s tests -v`.
10. Save the console screenshots listed in `docs/EVIDENCE_CHECKLIST.md` in the `evidence/` folder. Do not include access keys, secret keys, session tokens, QR codes, or credential pages.

## What the checker tests

- AWS region is set.
- STS caller identity can be retrieved.
- EC2 read-only region discovery (`DescribeRegions`).
- DynamoDB read-only table listing (`ListTables`).
- IAM read-only account summary (`GetAccountSummary`).
- SNS read-only topic listing (`ListTopics`).

The script does not create, update, or delete AWS resources. An `AccessDenied` result is recorded as `RESTRICTED`; do not try to bypass it. Ask the lab administrator or mentor how the assigned environment should be accessed.

**Important:** The PDF does not provide your Troven Labs credentials, AWS account number, or assigned region. These must be obtained from the actual lab session. Therefore, this package is prepared, but account-specific evidence cannot be completed until you run it in your assigned environment.
