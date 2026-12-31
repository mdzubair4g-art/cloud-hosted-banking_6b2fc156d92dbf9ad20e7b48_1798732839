# Milestone 2 - AWS service and resource inventory

The SkillWallet brief describes a cloud-hosted Flask banking analytics application using AWS EC2, DynamoDB, IAM, and SNS. This inventory identifies the resources needed for the project without claiming they were provisioned during Milestone 2.

| AWS service | Project purpose stated in the brief | Milestone boundary | Milestone 2 activity |
|---|---|---|---|
| Amazon EC2 | Host the Flask banking application; the project overview names Amazon Linux. | Instance setup is Milestone 4; application deployment is Milestone 5. | Open the EC2 console, verify service visibility, and record the selected region. Do not launch an instance in Milestone 2. |
| Amazon DynamoDB | Store banking user/account information and transaction records. The Milestone 3 deliverable names `Users` and `Transactions` tables. | Table creation, primary keys, GSIs, and Flask/boto3 integration are Milestone 3. | Verify console/API visibility and record whether existing tables are visible. Do not create tables in Milestone 2. |
| AWS IAM | Provide controlled access to AWS resources. The project overview and later milestone describe IAM-controlled access and an EC2 instance role. | IAM permissions, instance role and related setup are Milestone 4. | Open IAM, identify whether the console/API permits read-only inspection, and note any restrictions. Do not create or edit roles or policies in Milestone 2. |
| Amazon SNS | Send notifications for important banking events and suspicious transaction alerts. | Topic configuration and notification integration are Milestone 3. | Verify console/API visibility and note whether existing topics are visible. Do not create topics or subscriptions in Milestone 2. |

## Values the PDF does not specify

The supplied project brief does not provide an AWS region, account ID, EC2 instance type, VPC/subnet, security-group rules, IAM role name/policy document, DynamoDB key attribute names, or SNS topic name. Do not invent these values. Record the region/account from Troven Labs and confirm implementation-specific values with the project mentor or later-milestone instructions.
